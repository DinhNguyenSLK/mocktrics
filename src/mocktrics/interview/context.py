"""Build a bounded interviewer view without changing the grading transcript."""

import json

from pydantic import Field

from mocktrics.knowledge.schemas import Record, Text

from .models import InterviewState, Turn

HISTORY_LIMIT = 12_000
RECENT_LIMIT = 6


class Probe(Record):
    turn: int
    span: Text


class Coverage(Record):
    asked: int = 0
    evidence_turns: list[int] = Field(default_factory=list)
    unresolved_turns: list[int] = Field(default_factory=list)
    last_probe: Probe | None = None


class Constraints(Record):
    language: Text
    remaining_seconds: float
    section_remaining_seconds: float
    follow_ups_used: int


class Summary(Record):
    objective: Text
    competencies: dict[str, Coverage]
    pending_question_id: Text
    asked_prompts_for_current_question: list[Text] = Field(default_factory=list)
    constraints: Constraints
    next_step: Text


def asked_prompts_for_current_question(state: InterviewState) -> list[str]:
    """Preserve every prompt asked for the active question even after history compaction."""
    qid = state.question.question_id
    seen: list[str] = []

    def add(text: str) -> None:
        cleaned = text.strip()
        if cleaned and cleaned not in seen:
            seen.append(cleaned)

    add(state.question.text)
    for turn in state.transcript:
        if turn.question_id == qid:
            add(turn.prompt)
            if turn.decision.action in {"follow_up", "clarify"} and not turn.decision.blocked:
                add(turn.decision.utterance)
    if not state.decision.blocked and state.decision.action in {"start", "follow_up", "clarify"}:
        add(state.decision.utterance)
    return seen


def _summary(state: InterviewState, now: float) -> Summary:
    coverage = {}
    for turn in state.transcript:
        if turn.competency_id.startswith("__"):
            continue
        item = coverage.setdefault(turn.competency_id, Coverage())
        item.asked += 1
        if turn.guard == "clean" and turn.answer:
            item.evidence_turns.append(turn.turn)
        else:
            item.unresolved_turns.append(turn.turn)
    return Summary(
        objective=f"{state.plan.role} / {state.plan.level}",
        competencies=coverage,
        pending_question_id=state.question.question_id,
        asked_prompts_for_current_question=asked_prompts_for_current_question(state),
        constraints=Constraints(
            language=state.question.language,
            remaining_seconds=max(0, state.deadline - now),
            section_remaining_seconds=max(0, state.section_deadline - now),
            follow_ups_used=state.follow_ups,
        ),
        next_step="Assess the latest answer to the pending question without grading.",
    )


def _recent(turn: Turn) -> dict:
    return {
        "turn": turn.turn,
        "question_id": turn.question_id,
        "prompt": turn.prompt,
        "answer": turn.answer if turn.guard in {"clean", "short"} else None,
        "guard": turn.guard,
    }


def history(state: InterviewState, now: float) -> dict:
    """Keep whole recent turns. Never truncate an answer to make it fit."""
    result = {"summary": _summary(state, now).model_dump(), "recent": []}
    if len(json.dumps(result, ensure_ascii=False)) > HISTORY_LIMIT:
        # Oversized history stays local. The current question and answer are separate.
        return {}
    for turn in reversed(state.transcript[-RECENT_LIMIT:]):
        result["recent"].insert(0, _recent(turn))
        if len(json.dumps(result, ensure_ascii=False)) > HISTORY_LIMIT:
            result["recent"].pop(0)
            break
    # Reuse verbatim evidence from older follow-ups only when it fits intact.
    cutoff = len(state.transcript) - len(result["recent"])
    for turn in reversed(state.transcript[:cutoff]):
        item = result["summary"]["competencies"][turn.competency_id]
        span = turn.decision.referenced_answer_span
        if item["last_probe"] or not span or not turn.answer or span not in turn.answer:
            continue
        item["last_probe"] = Probe(turn=turn.turn, span=span).model_dump()
        if len(json.dumps(result, ensure_ascii=False)) > HISTORY_LIMIT:
            item["last_probe"] = None
    return result
