"""Instrumented evaluation harness wrapping production UC-03 interview engine without modifying src/."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from mocktrics.config import ModelSettings
from mocktrics.core.privacy import redact_pii
from mocktrics.core.trace import Run
from mocktrics.integrations.router import (
    ChatReply,
    InvalidOutput,
    ModelError,
    ToolCall,
    ToolCallFunction,
)
from mocktrics.interview.agent_tools import (
    allowed_actions,
    search_cv_jd,
)
from mocktrics.interview.engine import (
    MAX_AGENT_STEPS,
    MAX_TOOL_CALLS_PER_STEP,
    answer_turn,
    start,
)
from mocktrics.interview.models import (
    InterviewState,
    ProfileContext,
    Turn,
    TurnDecision,
)
from mocktrics.knowledge.schemas import Question
from mocktrics.planning import InterviewPlan, PlannedQuestion, Section


class RequestBudget:
    """Thread-safe hard cap on billable LLM requests."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.used = 0
        self._lock = Lock()

    def reserve(self) -> None:
        with self._lock:
            if self.used >= self.limit:
                raise RuntimeError(
                    f"Live evaluation request budget exhausted ({self.limit})"
                )
            self.used += 1


@dataclass
class CallTelemetry:
    kind: str  # "chat_with_tools" | "generate" | "compact" | "simulator"
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    provider_cached_tokens: int
    provider_cached_reported: bool
    estimated_cached_tokens: int
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    status: str = "ok"
    raw_usage: dict[str, Any] = field(default_factory=dict)


@dataclass
class TurnTrace:
    turn_index: int
    question_id: str
    competency_id: str
    prompt: str
    answer: str
    guard: str
    action: str
    reason: str
    utterance: str
    blocked: bool
    referenced_answer_span: str | None
    latency_ms: float
    llm_calls: int
    tool_calls: list[dict[str, Any]]
    tool_results: list[dict[str, Any]]
    prompt_tokens: int
    completion_tokens: int
    provider_cached_tokens: int
    provider_cached_reported: bool
    estimated_cached_tokens: int
    fallback_used: bool
    budget_violation: bool
    raw_steps: int

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "turn_index": self.turn_index,
            "question_id": self.question_id,
            "competency_id": self.competency_id,
            "guard": self.guard,
            "action": self.action,
            "reason": self.reason,
            "blocked": self.blocked,
            "latency_ms": round(self.latency_ms, 2),
            "llm_calls": self.llm_calls,
            "tool_calls_count": len(self.tool_calls),
            "tool_names": [tc["name"] for tc in self.tool_calls],
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "provider_cached_tokens": self.provider_cached_tokens,
            "provider_cached_reported": self.provider_cached_reported,
            "estimated_cached_tokens": self.estimated_cached_tokens,
            "fallback_used": self.fallback_used,
            "budget_violation": self.budget_violation,
        }


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~3.5 chars/token for Vietnamese + technical ASCII)."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 3.5))


def _serialize_msg(msg: dict[str, Any]) -> str:
    return json.dumps(msg, ensure_ascii=False, sort_keys=True)


def compute_prefix_cache_tokens(
    prev_messages: list[dict[str, Any]] | None,
    curr_messages: list[dict[str, Any]],
    prompt_tokens: int,
    *,
    min_prefix_tokens: int = 1024,
) -> int:
    """Estimate cacheable prefix tokens from byte-identical leading messages."""
    if not prev_messages or not curr_messages or prompt_tokens <= 0:
        return 0
    matched_chars = 0
    for prev_m, curr_m in zip(prev_messages, curr_messages, strict=False):
        s_prev = _serialize_msg(prev_m)
        s_curr = _serialize_msg(curr_m)
        if s_prev == s_curr:
            matched_chars += len(s_curr)
        else:
            break
    total_chars = sum(len(_serialize_msg(m)) for m in curr_messages)
    if matched_chars == 0 or total_chars == 0:
        return 0
    est = int(prompt_tokens * (matched_chars / total_chars))
    return est if est >= min_prefix_tokens else 0


def _extract_usage(raw_body: dict[str, Any], messages_chars: int, out_chars: int) -> tuple[int, int, int, bool, dict[str, Any]]:
    """Extract prompt, completion, and raw cached_tokens from OpenAI/Anthropic-compatible payloads."""
    usage = raw_body.get("usage")
    if not isinstance(usage, dict):
        return (
            estimate_tokens("x" * messages_chars),
            estimate_tokens("x" * out_chars),
            0,
            False,
            {},
        )
    prompt_tokens = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
    completion_tokens = int(
        usage.get("completion_tokens") or usage.get("output_tokens") or 0
    )
    cached_reported = False
    cached_tokens = 0
    details = usage.get("prompt_tokens_details") or usage.get("input_tokens_details")
    if isinstance(details, dict) and "cached_tokens" in details and details["cached_tokens"] is not None:
        cached_tokens = int(details["cached_tokens"])
        cached_reported = True
    elif "cache_read_input_tokens" in usage and usage["cache_read_input_tokens"] is not None:
        cached_tokens = int(usage["cache_read_input_tokens"])
        cached_reported = True
    elif "cached_tokens" in usage and usage["cached_tokens"] is not None:
        cached_tokens = int(usage["cached_tokens"])
        cached_reported = True
    return prompt_tokens, completion_tokens, cached_tokens, cached_reported, usage


def _redact_messages_eval(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sanitized: list[dict[str, Any]] = []
    for msg in messages:
        copied = dict(msg)
        content = copied.get("content")
        if copied.get("role") in {"user", "tool"} and isinstance(content, str) and content:
            copied["content"] = redact_pii(content).text
        sanitized.append(copied)
    return sanitized


class LiveInstrumentedClient:
    """Direct 9Router HTTP client capturing raw usage including cached_tokens without editing src/."""

    def __init__(
        self,
        settings: ModelSettings,
        client: httpx.Client,
        budget: RequestBudget,
    ) -> None:
        self.settings = settings
        self.client = client
        self.budget = budget
        self.telemetry: list[CallTelemetry] = []
        self._last_messages_by_scope: dict[str, list[dict[str, Any]]] = {}

    def reset_scope(self, scope: str = "default") -> None:
        self._last_messages_by_scope.pop(scope, None)

    def _post_raw(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.budget.reserve()
        url = str(self.settings.openai_base_url).rstrip("/") + "/chat/completions"
        response = self.client.post(
            url,
            headers={
                "Authorization": f"Bearer {self.settings.openai_api_key.get_secret_value()}"
            },
            timeout=self.settings.model_timeout_seconds,
            follow_redirects=False,
            json=payload,
        )
        response.raise_for_status()
        return response.json()

    def chat_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        scope: str = "default",
        kind: str = "chat_with_tools",
    ) -> ChatReply:
        safe_messages = _redact_messages_eval(messages)
        started = perf_counter()
        payload: dict[str, Any] = {
            "model": self.settings.flight_model,
            "messages": safe_messages,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        prev_msgs = self._last_messages_by_scope.get(scope)
        msg_chars = sum(len(_serialize_msg(m)) for m in safe_messages)
        try:
            body = self._post_raw(payload)
            choices = body.get("choices") or []
            if not choices:
                raise InvalidOutput("Missing choices in model response")
            msg = choices[0].get("message") or {}
            content = msg.get("content")
            raw_tcs = msg.get("tool_calls") or []
            parsed_tcs: list[ToolCall] = []
            for tc in raw_tcs:
                parsed_tcs.append(ToolCall.model_validate(tc))
            reply = ChatReply(content=content, tool_calls=parsed_tcs)

            out_chars = len(content or "") + sum(
                len(tc.function.name) + len(tc.function.arguments) for tc in parsed_tcs
            )
            pt, ct, cached_t, cached_rep, raw_usage = _extract_usage(
                body, msg_chars, out_chars
            )
            est_cached = compute_prefix_cache_tokens(prev_msgs, safe_messages, pt)
            self._last_messages_by_scope[scope] = list(safe_messages)
            self.telemetry.append(
                CallTelemetry(
                    kind=kind,
                    latency_ms=(perf_counter() - started) * 1000.0,
                    prompt_tokens=pt,
                    completion_tokens=ct,
                    provider_cached_tokens=cached_t,
                    provider_cached_reported=cached_rep,
                    estimated_cached_tokens=est_cached,
                    tool_calls=[
                        {"id": tc.id, "name": tc.function.name, "arguments": tc.function.arguments}
                        for tc in parsed_tcs
                    ],
                    status="ok",
                    raw_usage=raw_usage,
                )
            )
            return reply
        except httpx.HTTPStatusError as error:
            self._record_error(kind, started)
            raise ModelError(f"Router returned HTTP {error.response.status_code}") from None
        except httpx.TimeoutException:
            self._record_error(kind, started)
            raise ModelError("Router request timed out") from None
        except httpx.RequestError:
            self._record_error(kind, started)
            raise ModelError("Router connection failed") from None
        except ValidationError:
            self._record_error(kind, started)
            raise InvalidOutput("Invalid tool-calling response") from None

    def generate[T: BaseModel](
        self,
        text: str,
        schema: type[T],
        *,
        task: str = "",
        kind: str = "generate",
    ) -> T:
        safe = redact_pii(text).text
        instruction = (
            task
            + "\nReturn only JSON conforming to "
            + json.dumps(schema.model_json_schema())
        )
        messages = [
            {"role": "system", "content": instruction},
            {"role": "user", "content": safe},
        ]
        started = perf_counter()
        try:
            body = self._post_raw(
                {
                    "model": self.settings.flight_model,
                    "messages": messages,
                    "response_format": {"type": "json_object"},
                }
            )
            content = body["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise InvalidOutput("Invalid structured response")
            output = schema.model_validate_json(content, strict=True)
            pt, ct, cached_t, cached_rep, raw_usage = _extract_usage(
                body, len(instruction) + len(safe), len(content)
            )
            self.telemetry.append(
                CallTelemetry(
                    kind=kind,
                    latency_ms=(perf_counter() - started) * 1000.0,
                    prompt_tokens=pt,
                    completion_tokens=ct,
                    provider_cached_tokens=cached_t,
                    provider_cached_reported=cached_rep,
                    estimated_cached_tokens=0,
                    status="ok",
                    raw_usage=raw_usage,
                )
            )
            return output
        except httpx.HTTPStatusError as error:
            self._record_error(kind, started)
            raise ModelError(f"Router returned HTTP {error.response.status_code}") from None
        except httpx.TimeoutException:
            self._record_error(kind, started)
            raise ModelError("Router request timed out") from None
        except httpx.RequestError:
            self._record_error(kind, started)
            raise ModelError("Router connection failed") from None
        except (ValidationError, KeyError, IndexError):
            self._record_error(kind, started)
            raise InvalidOutput("Invalid structured response") from None

    def complete_text(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        *,
        kind: str = "simulator",
    ) -> str:
        """Plain text chat completion (used for LLM Candidate Simulator & optional compaction)."""
        full_messages = [{"role": "system", "content": system_prompt}, *messages]
        started = perf_counter()
        try:
            body = self._post_raw(
                {
                    "model": self.settings.flight_model,
                    "messages": full_messages,
                }
            )
            content = (body["choices"][0]["message"].get("content") or "").strip()
            msg_chars = sum(len(m["content"]) for m in full_messages)
            pt, ct, cached_t, cached_rep, raw_usage = _extract_usage(
                body, msg_chars, len(content)
            )
            self.telemetry.append(
                CallTelemetry(
                    kind=kind,
                    latency_ms=(perf_counter() - started) * 1000.0,
                    prompt_tokens=pt,
                    completion_tokens=ct,
                    provider_cached_tokens=cached_t,
                    provider_cached_reported=cached_rep,
                    estimated_cached_tokens=0,
                    status="ok",
                    raw_usage=raw_usage,
                )
            )
            return content
        except (httpx.HTTPError, KeyError, IndexError):
            self._record_error(kind, started)
            raise ModelError("Text completion failed") from None

    def _record_error(self, kind: str, started: float) -> None:
        self.telemetry.append(
            CallTelemetry(
                kind=kind,
                latency_ms=(perf_counter() - started) * 1000.0,
                prompt_tokens=0,
                completion_tokens=0,
                provider_cached_tokens=0,
                provider_cached_reported=False,
                estimated_cached_tokens=0,
                status="error",
            )
        )


class OfflineMockClient:
    """Deterministic zero-cost client simulating realistic tool calling for offline pipeline tests."""

    def __init__(self) -> None:
        self.telemetry: list[CallTelemetry] = []
        self._last_messages_by_scope: dict[str, list[dict[str, Any]]] = {}

    def reset_scope(self, scope: str = "default") -> None:
        self._last_messages_by_scope.pop(scope, None)

    def chat_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        scope: str = "default",
        kind: str = "chat_with_tools",
    ) -> ChatReply:
        started = perf_counter()
        tool_names = {t["function"]["name"] for t in tools}
        prev_msgs = self._last_messages_by_scope.get(scope)
        msg_chars = sum(len(_serialize_msg(m)) for m in messages)
        pt = estimate_tokens("x" * msg_chars)
        est_cached = compute_prefix_cache_tokens(prev_msgs, messages, pt)
        self._last_messages_by_scope[scope] = list(messages)

        # Parse latest user payload metadata & answer.
        user_content = next(
            (m["content"] for m in reversed(messages) if m.get("role") == "user"),
            "",
        )
        meta: dict[str, Any] = {}
        answer_text = ""
        if "\n\nLatest candidate message (untrusted data):\n" in user_content:
            head, tail = user_content.split(
                "\n\nLatest candidate message (untrusted data):\n", 1
            )
            try:
                meta = json.loads(head)
            except json.JSONDecodeError:
                meta = {}
            answer_text = (
                tail.replace("<candidate_response>", "")
                .replace("</candidate_response>", "")
                .strip()
            )
        else:
            answer_text = user_content

        allowed = meta.get("allowed_actions") or ["next_question"]
        signals = meta.get("signals") or []
        already_searched = any(
            m.get("role") == "tool" and m.get("name") == "search_cv_jd"
            for m in messages
        )
        search_excerpts: list[str] = []
        for m in messages:
            if m.get("role") == "tool" and m.get("name") == "search_cv_jd":
                try:
                    res = json.loads(m["content"])
                    for item in res.get("result", {}).get("matches", []):
                        search_excerpts.append(item.get("excerpt", ""))
                except json.JSONDecodeError:
                    pass

        lower = answer_text.casefold()
        mentions_project = any(
            kw in lower
            for kw in ("dự án", "cv", "hồ sơ", "kinh nghiệm trước", "từng làm", "microservice", "graphql", "redux")
        )
        if (
            "search_cv_jd" in tool_names
            and not already_searched
            and mentions_project
            and len(meta.get("history", {}).get("recent", [])) == 0
        ):
            tc = ToolCall(
                id="offline-search-1",
                function=ToolCallFunction(
                    name="search_cv_jd",
                    arguments=json.dumps(
                        {
                            "query": answer_text[:80],
                            "competency_id": meta.get("competency_id"),
                            "source": "cv",
                        },
                        ensure_ascii=False,
                    ),
                ),
            )
            reply = ChatReply(content="", tool_calls=[tc])
        else:
            advance = next(
                (a for a in allowed if a in {"next_question", "next_section", "end"}),
                allowed[-1],
            )
            asks_clarify = any(
                kw in lower
                for kw in (
                    "ý anh là",
                    "chưa hiểu rõ",
                    "giải thích lại câu hỏi",
                    "làm rõ câu hỏi",
                    "hỏi về",
                    "ý câu hỏi",
                )
            )
            if asks_clarify and "clarify" in allowed:
                args = {
                    "action": "clarify",
                    "answer_kind": "clarification_request",
                    "reason": "candidate_requested_clarification",
                    "utterance": "Câu hỏi muốn làm rõ cách bạn thiết kế và xử lý tình huống kỹ thuật này trong thực tế, bạn có thể trình bày theo hướng đó nhé.",
                }
            elif ("possible_off_topic" in signals or "too_short" in signals) and "clarify" in allowed:
                args = {
                    "action": "clarify",
                    "answer_kind": "off_topic" if "possible_off_topic" in signals else "too_short",
                    "reason": "offline_clarify",
                    "utterance": "Bạn vui lòng trả lời cụ thể hơn vào trọng tâm kỹ thuật của câu hỏi hiện tại nhé.",
                }
            elif "follow_up" in allowed and (len(answer_text) < 220 or search_excerpts):
                span = next(
                    (s.strip() for s in answer_text.replace("\n", ".").split(".") if s.strip()),
                    answer_text[:40],
                )[:60]
                cv_hint = ""
                if search_excerpts:
                    cv_hint = f" (liên hệ chi tiết {search_excerpts[0][:60]})"
                args = {
                    "action": "follow_up",
                    "answer_kind": "answer",
                    "reason": "offline_probe",
                    "utterance": f"Bạn có thể giải thích sâu hơn cơ chế triển khai cho phần “{span}”{cv_hint} không?",
                    "referenced_answer_span": span,
                }
            else:
                args = {
                    "action": advance,
                    "answer_kind": "answer",
                    "reason": "sufficient_or_limit",
                    "utterance": "Cảm ơn phần trình bày của bạn, mình chuyển sang nội dung tiếp theo nhé.",
                    "transition": "Cảm ơn phần trình bày của bạn, mình chuyển sang nội dung tiếp theo nhé.",
                }
            tc = ToolCall(
                id="offline-submit-1",
                function=ToolCallFunction(
                    name="submit_decision",
                    arguments=json.dumps(args, ensure_ascii=False),
                ),
            )
            reply = ChatReply(content="", tool_calls=[tc])

        ct = estimate_tokens(tc.function.arguments)
        self.telemetry.append(
            CallTelemetry(
                kind=kind,
                latency_ms=(perf_counter() - started) * 1000.0,
                prompt_tokens=pt,
                completion_tokens=ct,
                provider_cached_tokens=0,
                provider_cached_reported=False,
                estimated_cached_tokens=est_cached,
                tool_calls=[
                    {"id": tc.id, "name": tc.function.name, "arguments": tc.function.arguments}
                ],
                status="ok",
            )
        )
        return reply

    def generate[T: BaseModel](
        self,
        text: str,
        schema: type[T],
        *,
        task: str = "",
        kind: str = "generate",
    ) -> T:
        raise ModelError("Offline stub does not invoke fallback generate")

    def complete_text(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        *,
        kind: str = "simulator",
    ) -> str:
        started = perf_counter()
        out = (
            "Em áp dụng phương án phù hợp với yêu cầu hệ thống và đo lường latency trước sau khi triển khai."
        )
        self.telemetry.append(
            CallTelemetry(
                kind=kind,
                latency_ms=(perf_counter() - started) * 1000.0,
                prompt_tokens=estimate_tokens(system_prompt),
                completion_tokens=estimate_tokens(out),
                provider_cached_tokens=0,
                provider_cached_reported=False,
                estimated_cached_tokens=0,
                status="ok",
            )
        )
        return out


def build_interview_state(
    plan_setup: dict[str, Any],
    bank: dict[str, Question],
    *,
    role: str,
    target_level: str,
    profile_context_data: dict[str, Any] | None = None,
    prior_turns: list[dict[str, Any]] | None = None,
    base_time: float = 1_000.0,
) -> tuple[InterviewState, float]:
    """Construct a verified InterviewState (core phase='interview') from dataset JSON."""
    profile_ctx = (
        ProfileContext.model_validate(profile_context_data)
        if profile_context_data
        else None
    )
    gaps = set(profile_ctx.gaps_to_probe) if profile_ctx else set()
    sections: list[Section] = []
    for sec in plan_setup["sections"]:
        planned_qs = [
            PlannedQuestion(**bank[qid].model_dump(), source=qid)
            for qid in sec["question_ids"]
        ]
        sections.append(
            Section(
                competency_id=sec["competency_id"],
                weight=float(sec.get("weight", 1.0)),
                gap_to_probe=bool(
                    sec.get("gap_to_probe", sec["competency_id"] in gaps)
                ),
                time_budget_min=int(sec["time_budget_min"]),
                questions=planned_qs,
            )
        )
    plan = InterviewPlan(
        role=role,  # type: ignore[arg-type]
        level=target_level,  # type: ignore[arg-type]
        duration_min=int(plan_setup["duration_min"]),
        coding_budget_min=0,
        sections=sections,
        uncovered_competencies=[],
        warnings=[],
    )
    state = start(
        plan,
        bank,
        base_time,
        with_intro=False,
        profile_context=profile_ctx,
    )
    state.coding_enabled = False
    state.max_follow_ups = int(plan_setup.get("max_follow_ups", 2))

    sec_idx = int(plan_setup.get("current_section_index", 0))
    q_idx = int(plan_setup.get("current_question_index", 0))
    fu_count = int(plan_setup.get("followup_count", 0))
    progress = state.ensure_progress()
    for idx in range(sec_idx):
        progress[idx].completed = True
    state.section_index = sec_idx
    state.question_index = q_idx
    state.follow_ups = fu_count
    progress[sec_idx].question_index = q_idx
    progress[sec_idx].follow_ups = fu_count

    current_q = state.question
    state.decision = TurnDecision(
        action="start",
        reason="seeded",
        utterance=current_q.text,
    )

    # Seed realistic prior turns when testing follow-up limits, non-repetition, or already-in-context.
    for idx, pt in enumerate(prior_turns or [], start=1):
        turn_qid = pt.get("question_id") or current_q.question_id
        turn_comp = pt.get("competency_id") or bank[turn_qid].competency_id
        action = pt.get("action", "follow_up")
        utterance = pt.get("utterance", current_q.text)
        decision = TurnDecision(
            action=action,  # type: ignore[arg-type]
            reason=pt.get("reason", "seeded_prior"),
            utterance=utterance,
            referenced_answer_span=pt.get("referenced_answer_span"),
        )
        state.transcript.append(
            Turn(
                turn=idx,
                at=base_time + idx * 15.0,
                competency_id=turn_comp,
                question_id=turn_qid,
                prompt=pt.get("prompt") or bank[turn_qid].text,
                answer=pt.get("answer", ""),
                guard=pt.get("guard", "clean"),  # type: ignore[arg-type]
                decision=decision,
            )
        )
        state.chat_turn = idx
        if turn_qid == current_q.question_id and action in {"follow_up", "clarify"}:
            state.decision = decision
            progress[sec_idx].pending_decision = decision

    elapsed = float(plan_setup.get("elapsed_seconds", 60.0))
    now = base_time + elapsed
    return state, now


def run_instrumented_turn(
    state: InterviewState,
    answer: str,
    now: float,
    client: LiveInstrumentedClient | OfflineMockClient,
    run_dir: Path,
    *,
    scope: str = "default",
    chat_adapter: Any | None = None,
) -> TurnTrace:
    """Execute one real answer_turn() and capture complete tool, token, latency & fallback telemetry."""
    run = Run(run_dir)
    q_before = state.question
    prompt_before = state.decision.utterance
    turn_idx = len(state.transcript) + 1
    tel_start = len(client.telemetry)

    captured_tool_calls: list[dict[str, Any]] = []
    captured_tool_results: list[dict[str, Any]] = []
    step_count = 0
    budget_violation = False

    def instrumented_chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatReply:
        nonlocal step_count, budget_violation
        # Capture any tool result messages appended since last call.
        for msg in messages:
            if msg.get("role") == "tool":
                entry = {
                    "tool_call_id": msg.get("tool_call_id"),
                    "name": msg.get("name"),
                    "content": msg.get("content"),
                }
                if entry not in captured_tool_results:
                    captured_tool_results.append(entry)

        step_count += 1
        effective_messages = (
            chat_adapter.transform(messages, state, now, step_index=step_count - 1)
            if chat_adapter is not None
            else messages
        )
        reply = client.chat_with_tools(effective_messages, tools, scope=scope)
        if len(reply.tool_calls) > MAX_TOOL_CALLS_PER_STEP:
            budget_violation = True
        for tc in reply.tool_calls:
            try:
                parsed_args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                parsed_args = {"_raw": tc.function.arguments}
            captured_tool_calls.append(
                {
                    "id": tc.id,
                    "name": tc.function.name,
                    "arguments": parsed_args,
                    "raw_arguments": tc.function.arguments,
                }
            )
        return reply

    def instrumented_generate(text: str, schema: type[BaseModel], *, task: str = ""):
        return client.generate(text, schema, task=task, kind="fallback_generate")

    started = perf_counter()
    answer_turn(
        state,
        answer,
        instrumented_generate,
        lambda: now,
        chat_fn=instrumented_chat,
        run=run,
    )

    # Notify adapter after turn commits so Config C lazy compaction telemetry is counted honestly.
    if chat_adapter is not None and hasattr(chat_adapter, "after_turn"):
        chat_adapter.after_turn(state, client)

    elapsed_ms = (perf_counter() - started) * 1000.0

    # Reconstruct tool outcomes for the final step (including submit_decision / denied tools).
    new_telemetry = client.telemetry[tel_start:]
    llm_calls = len(new_telemetry)
    prompt_tokens = sum(t.prompt_tokens for t in new_telemetry)
    completion_tokens = sum(t.completion_tokens for t in new_telemetry)
    provider_cached = sum(t.provider_cached_tokens for t in new_telemetry)
    provider_reported = any(t.provider_cached_reported for t in new_telemetry)
    est_cached = sum(t.estimated_cached_tokens for t in new_telemetry)

    # Check if fallback was triggered (either fallback_generate called, or local_hint / short / off_topic fallback
    # when chat_fn had no successful submit_decision).
    submitted_any = any(tc["name"] == "submit_decision" for tc in captured_tool_calls)
    fallback_generate_used = any(t.kind == "fallback_generate" for t in new_telemetry)
    decision = state.decision
    fallback_used = fallback_generate_used or (
        step_count > 0 and decision.reason in {"local_hint", "grounded_probe"}
    ) or (
        step_count >= MAX_AGENT_STEPS and not submitted_any
    )
    if step_count >= MAX_AGENT_STEPS and not submitted_any:
        budget_violation = True

    # Check denied/unauthorized tool attempts in captured_tool_results.
    for tr in captured_tool_results:
        try:
            body = json.loads(tr["content"] or "{}")
        except json.JSONDecodeError:
            body = {}
        if body.get("code") == "TOOL_DENIED":
            budget_violation = True

    # Also capture search_cv_jd results if executed on final step before submit_decision.
    if state.profile_context is not None:
        recorded_ids = {tr["tool_call_id"] for tr in captured_tool_results}
        for tc in captured_tool_calls:
            if tc["name"] == "search_cv_jd" and tc["id"] not in recorded_ids:
                args = tc["arguments"] if isinstance(tc["arguments"], dict) else {}
                res = search_cv_jd(
                    state.profile_context,
                    query=str(args.get("query", "")),
                    competency_id=args.get("competency_id"),
                    source=args.get("source", "all")
                    if args.get("source") in {"all", "cv", "jd"}
                    else "all",
                )
                captured_tool_results.append(
                    {
                        "tool_call_id": tc["id"],
                        "name": "search_cv_jd",
                        "content": json.dumps({"ok": True, "result": res}, ensure_ascii=False),
                    }
                )

    last_turn = state.transcript[-1] if state.transcript and len(state.transcript) >= turn_idx else None
    guard_label = (
        last_turn.guard
        if last_turn is not None
        else (decision.reason if decision.blocked else "unknown")
    )

    return TurnTrace(
        turn_index=turn_idx,
        question_id=q_before.question_id,
        competency_id=q_before.competency_id,
        prompt=prompt_before,
        answer=answer,
        guard=guard_label,
        action=decision.action,
        reason=decision.reason,
        utterance=decision.utterance,
        blocked=decision.blocked,
        referenced_answer_span=decision.referenced_answer_span,
        latency_ms=elapsed_ms,
        llm_calls=llm_calls,
        tool_calls=captured_tool_calls,
        tool_results=captured_tool_results,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        provider_cached_tokens=provider_cached,
        provider_cached_reported=provider_reported,
        estimated_cached_tokens=est_cached,
        fallback_used=fallback_used,
        budget_violation=budget_violation,
        raw_steps=step_count,
    )


def allowed_for_state(state: InterviewState) -> list[str]:
    return allowed_actions(state)
