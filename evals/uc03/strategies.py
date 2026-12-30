"""History strategies for E07 benchmark (A: Sliding Window, B: Full History, C: Lazy Compaction + Prompt Caching)."""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from mocktrics.integrations.router import ModelError
from mocktrics.interview.context import RECENT_LIMIT, _summary
from mocktrics.interview.guard import wrap_candidate_response
from mocktrics.interview.models import InterviewState, Turn

StrategyName = Literal["A_sliding_window", "B_full_history", "C_lazy_compaction_caching"]

_SEPARATOR = "\n\nLatest candidate message (untrusted data):\n"


def _split_user_message(content: str) -> tuple[dict[str, Any], str]:
    if _SEPARATOR not in content:
        return {}, content
    head, tail = content.split(_SEPARATOR, 1)
    try:
        payload = json.loads(head)
    except json.JSONDecodeError:
        payload = {}
    return payload, tail


def _turn_record(turn: Turn) -> dict[str, Any]:
    return {
        "turn": turn.turn,
        "question_id": turn.question_id,
        "competency_id": turn.competency_id,
        "prompt": turn.prompt,
        "answer": turn.answer if turn.guard in {"clean", "short"} else None,
        "guard": turn.guard,
        "decision_action": turn.decision.action,
        "decision_utterance": turn.decision.utterance,
    }


def _extractive_compact(turns: list[Turn]) -> str:
    """Deterministic fact-preserving compaction keeping architecture terms, metrics, and claims."""
    lines: list[str] = [
        "[COMPACTED_HISTORY_SUMMARY — older turns preserved as factual anchors]"
    ]
    for turn in turns:
        ans = (turn.answer or "").strip()
        if not ans:
            lines.append(f"- Turn {turn.turn} ({turn.question_id}): [no answer / {turn.guard}]")
            continue
        # Keep the first sentence + any sentence containing numbers, tech acronyms, or named systems.
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", ans) if s.strip()]
        selected: list[str] = []
        if sentences:
            selected.append(sentences[0])
        for sent in sentences[1:]:
            if re.search(r"\d|[A-Z]{2,}|PostgreSQL|Redis|Kafka|MongoDB|Docker|JWT|API|OrderPay|TTL|PgBouncer", sent):
                selected.append(sent)
            if len(" ".join(selected)) >= 480:
                break
        snippet = " ".join(selected)[:560]
        lines.append(
            f"- Turn {turn.turn} ({turn.question_id}, {turn.competency_id}): "
            f"Candidate stated: {snippet}"
        )
    return "\n".join(lines)


class SlidingWindowAdapter:
    """Config A: exact current production Sliding Window (RECENT_LIMIT=6, HISTORY_LIMIT=12_000)."""

    name: StrategyName = "A_sliding_window"

    def __init__(self) -> None:
        self.compaction_count = 0
        self.max_evicted_turns = 0

    def transform(
        self,
        messages: list[dict[str, Any]],
        state: InterviewState,
        now: float,
        *,
        step_index: int,
    ) -> list[dict[str, Any]]:
        if step_index == 0:
            evicted = max(0, len(state.transcript) - RECENT_LIMIT)
            self.max_evicted_turns = max(self.max_evicted_turns, evicted)
        return messages

    def after_turn(self, state: InterviewState, client: Any) -> None:
        return None


class FullHistoryAdapter:
    """Config B: Full uncompacted history in the same per-turn JSON schema as Config A."""

    name: StrategyName = "B_full_history"

    def __init__(self) -> None:
        self.compaction_count = 0
        self.max_evicted_turns = 0

    def transform(
        self,
        messages: list[dict[str, Any]],
        state: InterviewState,
        now: float,
        *,
        step_index: int,
    ) -> list[dict[str, Any]]:
        if len(messages) < 2:
            return messages
        payload, tail = _split_user_message(messages[1].get("content", ""))
        if not payload:
            return messages
        full_hist = {
            "summary": _summary(state, now).model_dump(),
            "all_turns": [_turn_record(t) for t in state.transcript],
        }
        updated_payload = dict(payload)
        updated_payload["history"] = full_hist
        new_user_content = (
            json.dumps(updated_payload, ensure_ascii=False) + _SEPARATOR + tail
        )
        rebuilt = [messages[0], {"role": "user", "content": new_user_content}]
        rebuilt.extend(messages[2:])
        return rebuilt

    def after_turn(self, state: InterviewState, client: Any) -> None:
        return None


class LazyCompactionCachingAdapter:
    """Config C: Full History + Lazy Compaction + Prefix Prompt Caching layout.

    Design invariants:
    1. Immutable prefix: static system prompt + session briefing + append-only committed turns.
    2. Volatile per-turn state (remaining_seconds, current_question, allowed_actions, latest answer)
       lives strictly in the final user message so prefix bytes stay identical across turns.
    3. Lazy compaction triggers ONLY when serialized committed history crosses `compaction_chars`
       and more than `keep_recent_turns` turns exist; older turns compact ONCE into a dense
       factual summary (via LLM when live, with extractive fallback), then remain immutable.
    """

    name: StrategyName = "C_lazy_compaction_caching"

    def __init__(
        self,
        *,
        compaction_chars: int = 6_000,
        keep_recent_turns: int = 2,
        use_llm_compaction: bool = True,
    ) -> None:
        self.compaction_chars = compaction_chars
        self.keep_recent_turns = keep_recent_turns
        self.use_llm_compaction = use_llm_compaction
        self.compaction_count = 0
        self.max_evicted_turns = 0
        self._compacted_summary: str | None = None
        self._compacted_up_to_turn: int = 0
        self._static_briefing: str | None = None
        self._committed_turn_messages: list[dict[str, str]] = []
        self._synced_turn_count: int = 0

    def _ensure_static_briefing(self, state: InterviewState) -> str:
        if self._static_briefing is None:
            comps = [s.competency_id for s in state.plan.sections]
            self._static_briefing = (
                f"\n\nSession Scope (immutable for prompt caching): "
                f"role={state.plan.role}, level={state.plan.level}, "
                f"competencies={', '.join(comps)}, "
                f"max_follow_ups={state.max_follow_ups}."
            )
        return self._static_briefing

    def _turn_to_messages(self, turn: Turn) -> list[dict[str, str]]:
        answer_body = (
            wrap_candidate_response(turn.answer)
            if turn.answer
            else f"[guard={turn.guard}]"
        )
        return [
            {
                "role": "assistant",
                "content": (
                    f"[Turn {turn.turn} | {turn.question_id} | {turn.competency_id}] "
                    f"{turn.prompt}"
                ),
            },
            {"role": "user", "content": answer_body},
        ]

    def _sync_committed_turns(self, state: InterviewState) -> None:
        while self._synced_turn_count < len(state.transcript):
            turn = state.transcript[self._synced_turn_count]
            self._committed_turn_messages.extend(self._turn_to_messages(turn))
            self._synced_turn_count += 1

    def _build_prefix_messages(
        self, system_prompt: str, state: InterviewState
    ) -> list[dict[str, Any]]:
        prefix: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": system_prompt + self._ensure_static_briefing(state),
            }
        ]
        if self._compacted_summary:
            prefix.append(
                {
                    "role": "assistant",
                    "content": self._compacted_summary,
                }
            )
            prefix.append(
                {
                    "role": "user",
                    "content": "[Acknowledged prior compacted interview context]",
                }
            )
        prefix.extend(self._committed_turn_messages)
        return prefix

    def transform(
        self,
        messages: list[dict[str, Any]],
        state: InterviewState,
        now: float,
        *,
        step_index: int,
    ) -> list[dict[str, Any]]:
        if len(messages) < 2:
            return messages
        self._sync_committed_turns(state)
        payload, tail = _split_user_message(messages[1].get("content", ""))
        if not payload:
            return messages

        # Keep only volatile current-turn fields in the tail message (no mutable history blob).
        volatile_payload = {
            "current_question": payload.get("current_question"),
            "current_prompt": payload.get("current_prompt"),
            "competency_id": payload.get("competency_id"),
            "follow_up_hints": payload.get("follow_up_hints"),
            "asked_prompts_for_current_question": payload.get(
                "asked_prompts_for_current_question"
            ),
            "allowed_actions": payload.get("allowed_actions"),
            "signals": payload.get("signals"),
            "constraints": {
                "remaining_seconds": max(0.0, state.deadline - now),
                "section_remaining_seconds": max(0.0, state.section_deadline - now),
                "follow_ups_used": state.follow_ups,
            },
        }
        tail_user = {
            "role": "user",
            "content": json.dumps(volatile_payload, ensure_ascii=False)
            + _SEPARATOR
            + tail,
        }
        rebuilt = self._build_prefix_messages(messages[0]["content"], state)
        rebuilt.append(tail_user)
        rebuilt.extend(messages[2:])
        return rebuilt

    def after_turn(self, state: InterviewState, client: Any) -> None:
        """Lazily compact older committed turns only when serialized history crosses threshold."""
        self._sync_committed_turns(state)
        uncompacted = state.transcript[self._compacted_up_to_turn :]
        if len(uncompacted) <= self.keep_recent_turns:
            return
        prefix_chars = sum(len(m["content"]) for m in self._committed_turn_messages)
        if prefix_chars < self.compaction_chars:
            return

        to_compact = uncompacted[: -self.keep_recent_turns]
        kept_recent = uncompacted[-self.keep_recent_turns :]
        all_compacted_turns = state.transcript[: self._compacted_up_to_turn + len(to_compact)]

        summary_text = self._compact_turns(all_compacted_turns, client)
        self._compacted_summary = summary_text
        self._compacted_up_to_turn = len(all_compacted_turns)
        self._committed_turn_messages = []
        for turn in kept_recent:
            self._committed_turn_messages.extend(self._turn_to_messages(turn))
        self.compaction_count += 1

    def _compact_turns(self, turns: list[Turn], client: Any) -> str:
        fallback_summary = _extractive_compact(turns)
        if not self.use_llm_compaction or not hasattr(client, "complete_text"):
            return fallback_summary
        # Use extractive compaction in offline mock mode to avoid artificial mock boilerplate.
        if client.__class__.__name__ == "OfflineMockClient":
            return fallback_summary
        raw_block = "\n\n".join(
            f"Turn {t.turn} ({t.question_id}, {t.competency_id})\n"
            f"Prompt: {t.prompt}\nAnswer: {t.answer or '[none]'}"
            for t in turns
        )
        system = (
            "Summarize the earlier technical interview turns concisely in Vietnamese (<= 350 words). "
            "MUST preserve exact system names, databases, technologies, numbers, TTL/metrics, "
            "and specific claims made by the candidate so contradictions in later turns can be caught. "
            "Do not grade or invent facts."
        )
        try:
            condensed = client.complete_text(
                system,
                [{"role": "user", "content": raw_block}],
                kind="compaction",
            )
            if condensed and len(condensed) < len(raw_block):
                return "[COMPACTED_HISTORY_SUMMARY]\n" + condensed
        except (ModelError, RuntimeError):
            return fallback_summary
        return fallback_summary


def build_strategy(
    name: StrategyName,
    *,
    compaction_chars: int = 6_000,
    keep_recent_turns: int = 2,
) -> SlidingWindowAdapter | FullHistoryAdapter | LazyCompactionCachingAdapter:
    if name == "A_sliding_window":
        return SlidingWindowAdapter()
    if name == "B_full_history":
        return FullHistoryAdapter()
    return LazyCompactionCachingAdapter(
        compaction_chars=compaction_chars,
        keep_recent_turns=keep_recent_turns,
    )
