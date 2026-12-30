"""Bounded interviewer tools: CV/JD lookup, recovery question search, and decision validation."""

import math
import re
from collections import Counter
from typing import Literal

from pydantic import Field, field_validator

from mocktrics.knowledge.schemas import Question, Record
from mocktrics.profiling.documents import Document
from mocktrics.profiling.privacy import sanitize

from .context import asked_prompts_for_current_question
from .guard import fold, unsafe
from .models import AnswerKind, InterviewState, ProfileContext, TurnDecision
from .probes import VERDICT

MAX_CV_JD_MATCHES = 4
CHUNK_MAX_CHARS = 420
CHUNK_OVERLAP_CHARS = 80
MAX_TRANSITION_CHARS = 240
MAX_REASON_CHARS = 240
# Accept moderate internal Vietnamese rationales without wasting a retry turn, then clip to MAX_REASON_CHARS.
MAX_REASON_INPUT_CHARS = 600


class DecisionArgs(Record):
    action: Literal[
        "follow_up", "clarify", "next_question", "next_section", "end"
    ]
    answer_kind: AnswerKind = "answer"
    reason: str = Field(min_length=1, max_length=MAX_REASON_INPUT_CHARS)
    utterance: str = ""
    referenced_answer_span: str | None = None
    transition: str | None = None

    @field_validator("reason", mode="before")
    @classmethod
    def _strip_reason(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


def _split_chunks(text: str) -> list[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", cleaned) if p.strip()]
    chunks: list[str] = []
    for para in paragraphs:
        if len(para) <= CHUNK_MAX_CHARS:
            chunks.append(para)
            continue
        lines = [line.strip() for line in para.splitlines() if line.strip()]
        buf = ""
        for line in lines:
            if not buf:
                buf = line
            elif len(buf) + 1 + len(line) <= CHUNK_MAX_CHARS:
                buf = f"{buf}\n{line}"
            else:
                chunks.append(buf)
                buf = line
        if buf:
            if len(buf) <= CHUNK_MAX_CHARS:
                chunks.append(buf)
            else:
                step = max(1, CHUNK_MAX_CHARS - CHUNK_OVERLAP_CHARS)
                for idx in range(0, len(buf), step):
                    piece = buf[idx : idx + CHUNK_MAX_CHARS].strip()
                    if piece:
                        chunks.append(piece)
    return chunks


def _build_corpus(
    ctx: ProfileContext, source: Literal["all", "cv", "jd"]
) -> list[dict[str, str]]:
    docs: list[dict[str, str]] = []
    if source in {"all", "cv"}:
        for chunk in _split_chunks(ctx.cv_text):
            docs.append({"source": "cv", "competency_id": "", "excerpt": chunk})
        for item in ctx.cv_evidence:
            docs.append(
                {
                    "source": "cv",
                    "competency_id": item.competency_id,
                    "excerpt": f"[{item.strength}] {item.quote}",
                }
            )
        for flag in ctx.red_flags:
            docs.append({"source": "cv", "competency_id": "", "excerpt": f"Lưu ý hồ sơ: {flag}"})
    if source in {"all", "jd"}:
        for chunk in _split_chunks(ctx.jd_text):
            docs.append({"source": "jd", "competency_id": "", "excerpt": chunk})
        for comp_id, quote in ctx.jd_quotes.items():
            docs.append({"source": "jd", "competency_id": comp_id, "excerpt": quote})
        for gap in ctx.gaps_to_probe:
            docs.append(
                {
                    "source": "jd",
                    "competency_id": gap,
                    "excerpt": f"Năng lực cần đào sâu thêm: {gap}",
                }
            )
    return docs


def search_cv_jd(
    profile_context: ProfileContext | None,
    *,
    query: str,
    competency_id: str | None = None,
    source: Literal["all", "cv", "jd"] = "all",
    limit: int = MAX_CV_JD_MATCHES,
) -> dict:
    """Search the session's redacted CV and cleaned JD using lightweight local BM25."""
    if profile_context is None:
        return {"matches": [], "note": "no_profile_context"}
    docs = _build_corpus(profile_context, source)
    if not docs:
        return {"matches": [], "note": "empty_profile_context"}

    q_tokens = fold(query).split()
    comp_tokens = fold(competency_id or "").split()
    query_terms = list(dict.fromkeys([*q_tokens, *comp_tokens]))

    tokenized = [fold(doc["excerpt"]).split() for doc in docs]
    avg_len = sum(len(toks) for toks in tokenized) / max(1, len(tokenized))
    doc_freq: Counter[str] = Counter()
    for toks in tokenized:
        doc_freq.update(set(toks))

    n_docs = len(docs)
    k1 = 1.2
    b = 0.75
    scored: list[tuple[float, dict[str, str]]] = []
    for doc, toks in zip(docs, tokenized, strict=True):
        tf = Counter(toks)
        dl = len(toks)
        score = 0.0
        for term in query_terms:
            freq = tf.get(term, 0)
            if not freq:
                continue
            df = doc_freq.get(term, 0)
            idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
            denom = freq + k1 * (1.0 - b + b * dl / max(1.0, avg_len))
            score += idf * (freq * (k1 + 1.0)) / denom
        if competency_id and doc["competency_id"] == competency_id:
            score += 1.5
        if score > 0:
            scored.append((score, doc))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    seen: set[str] = set()
    matches: list[dict] = []
    cap = max(1, min(limit, MAX_CV_JD_MATCHES))
    for score, doc in scored:
        key = fold(doc["excerpt"])[:120]
        if key in seen:
            continue
        seen.add(key)
        matches.append(
            {
                "source": doc["source"],
                "competency_id": doc["competency_id"] or None,
                "excerpt": doc["excerpt"][:CHUNK_MAX_CHARS],
                "score": round(score, 3),
            }
        )
        if len(matches) >= cap:
            break

    if not matches and competency_id:
        for doc in docs:
            if doc["competency_id"] == competency_id:
                matches.append(
                    {
                        "source": doc["source"],
                        "competency_id": doc["competency_id"],
                        "excerpt": doc["excerpt"][:CHUNK_MAX_CHARS],
                        "score": 0.5,
                    }
                )
                if len(matches) >= cap:
                    break
    return {"matches": matches}


def skipped_competencies(state: InterviewState) -> list[str]:
    """Return competencies where the candidate skipped at least one question."""
    order: list[str] = []
    for turn in state.transcript:
        if turn.guard == "unknown" and turn.competency_id not in order:
            order.append(turn.competency_id)
    return order


def search_recovery_questions(
    bank: dict[str, Question] | None,
    state: InterviewState,
    now: float,
    *,
    max_questions: int = 2,
) -> list[Question]:
    """Find unused approved easy questions for skipped competencies within remaining time."""
    if not bank:
        return []
    skipped = skipped_competencies(state)
    if not skipped:
        return []
    remaining_min = int(max(0.0, state.deadline - now) // 60)
    if remaining_min < 2:
        return []

    used_qids = {
        q.question_id for sec in state.plan.sections for q in sec.questions
    }
    used_prompts = {
        fold(q.text) for sec in state.plan.sections for q in sec.questions
    }
    section_comps = {sec.competency_id for sec in state.plan.sections}

    by_comp: dict[str, list[Question]] = {}
    for q in bank.values():
        if (
            q.role == state.plan.role
            and q.difficulty == "easy"
            and q.competency_id in skipped
            and q.competency_id in section_comps
            and q.question_id not in used_qids
            and fold(q.text) not in used_prompts
            and q.est_minutes <= remaining_min
        ):
            by_comp.setdefault(q.competency_id, []).append(q)
    for items in by_comp.values():
        items.sort(key=lambda item: (item.est_minutes, item.question_id))

    picked: list[Question] = []
    spent = 0
    for comp in skipped:
        for q in by_comp.get(comp, ()):
            if spent + q.est_minutes <= remaining_min:
                picked.append(q)
                spent += q.est_minutes
                used_qids.add(q.question_id)
                break
        if len(picked) >= max_questions:
            return picked

    if len(picked) < max_questions:
        for comp in skipped:
            for q in by_comp.get(comp, ()):
                if q.question_id in used_qids:
                    continue
                if spent + q.est_minutes <= remaining_min:
                    picked.append(q)
                    spent += q.est_minutes
                    used_qids.add(q.question_id)
                    if len(picked) >= max_questions:
                        return picked
    return picked


def allowed_actions(state: InterviewState) -> list[str]:
    """Server-authoritative action set for the current interview turn."""
    actions: list[str] = []
    if state.follow_ups < state.max_follow_ups:
        actions.extend(["follow_up", "clarify"])

    section = state.plan.sections[state.section_index]
    if state.question_index + 1 < len(section.questions):
        actions.append("next_question")
        return actions

    progress = state.ensure_progress()
    has_other_incomplete = any(
        idx != state.section_index and not item.completed
        for idx, item in enumerate(progress)
    )
    if has_other_incomplete:
        actions.append("next_section")
    else:
        actions.append("end")
    return actions


def _safe_text(text: str) -> bool:
    if unsafe(text) or VERDICT.search(fold(text)):
        return False
    if re.search(r"\d+\s*/\s*10", text):
        return False
    masked, flagged = sanitize(Document(text))
    return not (flagged or masked.fields)


def is_exact_repeated_question(state: InterviewState, candidate_text: str) -> bool:
    folded = fold(candidate_text)
    if not folded:
        return True
    asked = {fold(p) for p in asked_prompts_for_current_question(state)}
    reserved = {
        fold(q.text) for section in state.plan.sections for q in section.questions
    }
    return folded in asked | reserved


def validate_decision(
    state: InterviewState,
    answer: str,
    args: DecisionArgs,
    allowed: list[str],
) -> tuple[TurnDecision | None, str | None, str | None]:
    """Validate an agent-proposed TurnDecision; return structured feedback for self-correction."""
    if args.action not in allowed:
        return (
            None,
            "INVALID_ACTION",
            f"Action '{args.action}' is not allowed. Choose strictly from {allowed}.",
        )

    if args.action == "follow_up":
        span = (args.referenced_answer_span or "").strip()
        text = args.utterance.strip()
        if not span or span not in answer or not fold(span) or "[" in span:
            return (
                None,
                "INVALID_DECISION_SPAN",
                "referenced_answer_span must be a verbatim non-empty substring copied from the latest candidate answer.",
            )
        if not text or not text.endswith("?") or text.count("?") != 1 or re.search(r"[!\n]", text):
            return (
                None,
                "INVALID_FORMAT",
                "follow_up utterance must be one neutral Vietnamese question ending with a single '?'.",
            )
        if not _safe_text(text):
            return (
                None,
                "UNSAFE_UTTERANCE",
                "Remove any grading, verdict, praise/criticism, answer reveal, or personal data.",
            )
        if is_exact_repeated_question(state, text):
            return (
                None,
                "INVALID_DECISION_REPEAT",
                "You already asked this question. Ask a new focused aspect or advance.",
            )
        return (
            TurnDecision(
                action="follow_up",
                reason=args.reason.strip()[:MAX_REASON_CHARS] or "grounded_probe",
                utterance=text,
                referenced_answer_span=span,
                answer_kind=args.answer_kind,
            ),
            None,
            None,
        )

    if args.action == "clarify":
        text = args.utterance.strip()
        if not text or len(text) > 500:
            return (
                None,
                "INVALID_FORMAT",
                "clarify utterance must be a concise non-empty Vietnamese response (<= 500 chars).",
            )
        if not _safe_text(text):
            return (
                None,
                "UNSAFE_UTTERANCE",
                "Clarify neutrally without grading, hinting the exact solution, or exposing rubric criteria.",
            )
        if is_exact_repeated_question(state, text):
            return (
                None,
                "INVALID_DECISION_REPEAT",
                "Avoid repeating the exact previous prompt verbatim; rephrase neutrally or advance.",
            )
        return (
            TurnDecision(
                action="clarify",
                reason=args.reason.strip()[:MAX_REASON_CHARS] or args.answer_kind,
                utterance=text,
                answer_kind=args.answer_kind,
            ),
            None,
            None,
        )

    # Advance actions: server owns the next planned question; agent may provide a short neutral transition.
    transition = (args.transition or args.utterance or "").strip()
    if transition and (
        len(transition) > MAX_TRANSITION_CHARS
        or "\n" in transition
        or not _safe_text(transition)
    ):
        return (
            None,
            "UNSAFE_UTTERANCE",
            "Keep transition under 240 chars, single-line, strictly neutral (no scoring or feedback).",
        )
    return (
        TurnDecision(
            action=args.action,
            reason=args.reason.strip()[:MAX_REASON_CHARS] or args.answer_kind,
            utterance=transition or "Cảm ơn phần chia sẻ của bạn.",
            answer_kind=args.answer_kind,
        ),
        None,
        None,
    )


def tool_schemas(*, has_profile: bool) -> list[dict]:
    """OpenAI-compatible tool definitions exposed to the interviewer agent."""
    submit_schema = {
        "type": "function",
        "function": {
            "name": "submit_decision",
            "description": (
                "Finalize this interview turn. Must always be called to end your reasoning. "
                "Choose action strictly from allowed_actions."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": [
                            "follow_up",
                            "clarify",
                            "next_question",
                            "next_section",
                            "end",
                        ],
                    },
                    "answer_kind": {
                        "type": "string",
                        "enum": [
                            "answer",
                            "clarification_request",
                            "off_topic",
                            "too_short",
                        ],
                    },
                    "reason": {
                        "type": "string",
                        "maxLength": MAX_REASON_CHARS,
                        "description": (
                            f"Brief internal rationale for this decision (<= {MAX_REASON_CHARS} chars, "
                            "not shown to the candidate)."
                        ),
                    },
                    "utterance": {
                        "type": "string",
                        "description": (
                            "Vietnamese question for follow_up, neutral clarification for clarify, "
                            "or short neutral transition phrase when advancing."
                        ),
                    },
                    "referenced_answer_span": {
                        "type": ["string", "null"],
                        "description": (
                            "Required for follow_up: exact verbatim substring copied from the candidate's latest answer."
                        ),
                    },
                    "transition": {
                        "type": ["string", "null"],
                        "description": (
                            "Optional brief neutral transition phrase (<= 200 chars, no grading) before the server appends the next question."
                        ),
                    },
                },
                "required": ["action", "answer_kind", "reason", "utterance"],
            },
        },
    }
    if not has_profile:
        return [submit_schema]

    search_schema = {
        "type": "function",
        "function": {
            "name": "search_cv_jd",
            "description": (
                "Search the candidate's redacted CV and job description (JD) for projects, "
                "experience, technical requirements, or skill gaps to ask personalized follow-up "
                "questions or neutrally check a claim without accusing the candidate."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Keywords, technology, project, or claim to look up in CV/JD.",
                    },
                    "competency_id": {
                        "type": ["string", "null"],
                        "description": "Optional competency ID to prioritize matching evidence.",
                    },
                    "source": {
                        "type": "string",
                        "enum": ["all", "cv", "jd"],
                    },
                },
                "required": ["query"],
            },
        },
    }
    return [search_schema, submit_schema]
