"""One bounded LangGraph invocation per answer. Only the server moves the cursor."""

from collections.abc import Callable
from functools import cache
from math import isfinite
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from mocktrics.knowledge.schemas import Question
from mocktrics.planning import InterviewPlan

from .guard import BLOCKED, inspect_answer
from .models import Guard, InterviewState, SectionProgress, Turn, TurnDecision
from .probes import classify, fallback, propose

MAX_FOLLOW_UPS = 2


class InvalidPlan(ValueError):
    pass


def validate_plan(plan: InterviewPlan, bank: dict[str, Question]) -> None:
    try:
        if not isfinite(plan.duration_min * 60):
            raise InvalidPlan
    except OverflowError:
        raise InvalidPlan from None
    if (
        not plan.sections
        or plan.coding_budget_min < 0
        or sum(s.time_budget_min for s in plan.sections) + plan.coding_budget_min
        != plan.duration_min
    ):
        raise InvalidPlan
    seen = set()
    competencies = set()
    for section in plan.sections:
        if section.competency_id in competencies:
            raise InvalidPlan
        competencies.add(section.competency_id)
        if sum(q.est_minutes for q in section.questions) > section.time_budget_min:
            raise InvalidPlan
        for q in section.questions:
            approved = bank.get(q.source)
            if not approved or approved.model_dump() != q.model_dump(
                exclude={"source"}
            ):
                raise InvalidPlan
            if (q.role, q.competency_id) != (
                plan.role,
                section.competency_id,
            ):
                raise InvalidPlan
            if q.source in seen:
                raise InvalidPlan
            seen.add(q.source)


def start(plan: InterviewPlan, bank: dict[str, Question], now: float) -> InterviewState:
    validate_plan(plan, bank)
    # Keep only verified competency IDs. Free-form client warnings are not evidence.
    covered = {section.competency_id for section in plan.sections}
    known = {q.competency_id for q in bank.values() if q.role == plan.role}
    uncovered = list(
        dict.fromkeys(
            key
            for key in plan.uncovered_competencies
            if key in known and key not in covered
        )
    )
    return InterviewState(
        plan=plan.model_copy(
            update={"warnings": [], "uncovered_competencies": uncovered}
        ),
        coding_difficulty=plan.coding_difficulty,
        consent_at=now,
        section_started_at=now,
        section_progress=[SectionProgress() for _ in plan.sections],
        decision=TurnDecision(
            action="start",
            reason="consent",
            utterance=plan.sections[0].questions[0].text,
        ),
    )


def _end(reason: str) -> TurnDecision:
    return TurnDecision(
        action="end",
        reason=reason,
        utterance="Cảm ơn bạn đã tham gia. Buổi phỏng vấn đã kết thúc.",
    )


def _next_incomplete(state: InterviewState) -> int | None:
    progress = state.ensure_progress()
    total = len(progress)
    for offset in range(1, total):
        candidate = (state.section_index + offset) % total
        if not progress[candidate].completed:
            return candidate
    return None


def _advance(state: InterviewState, now: float, reason: str) -> TurnDecision:
    progress = state.ensure_progress()
    current = progress[state.section_index]
    section_deadline = state.section_deadline
    state.follow_ups = 0
    current.follow_ups = 0
    current.pending_decision = None
    section = state.plan.sections[state.section_index]
    if now >= state.deadline:
        return _end("session_timeout")
    if (
        reason != "section_timeout"
        and now < section_deadline
        and state.question_index + 1 < len(section.questions)
    ):
        state.question_index += 1
        current.question_index = state.question_index
        return TurnDecision(
            action="next_question", reason=reason, utterance=state.question.text
        )
    current.completed = True
    current.timed_out = reason == "section_timeout"
    current.elapsed_seconds = min(
        float(section.time_budget_min * 60),
        current.elapsed_seconds
        + max(0.0, min(now, section_deadline) - state.section_started_at),
    )
    nxt = _next_incomplete(state)
    if nxt is None:
        if (
            state.plan.coding_budget_min > 0
            and state.coding_enabled
            and not state.coding_completed
        ):
            return TurnDecision(
                action="next_section",
                reason="coding_pending",
                utterance=(
                    "Bạn đã hoàn thành các năng lực hỏi đáp. "
                    "Hãy chuyển sang phần bài lập trình hoặc kết thúc sớm để chấm điểm."
                ),
            )
        return _end(reason)
    state.section_started_at = min(now, section_deadline)
    state.section_index = nxt
    state.question_index = progress[nxt].question_index
    state.follow_ups = progress[nxt].follow_ups
    pending = progress[nxt].pending_decision
    if pending and pending.action in {"follow_up", "clarify"}:
        return pending
    return TurnDecision(
        action="next_section", reason=reason, utterance=state.question.text
    )


def _record(state, prompt, question, at, answer, guard, decision):
    state.transcript.append(
        Turn(
            turn=len(state.transcript) + 1,
            at=at,
            competency_id=question.competency_id,
            question_id=question.question_id,
            prompt=prompt,
            answer=answer,
            guard=guard,
            decision=decision,
        )
    )
    state.decision = decision


def expire(state: InterviewState, now: float) -> bool:
    if state.status(now) != "active":
        return False
    changed = False
    while not state.ended and now >= state.section_deadline:
        if state.all_oral_completed or state.coding_active:
            state.decision = _end("session_timeout")
            return True
        at = state.deadline if now >= state.deadline else state.section_deadline
        question = state.question
        decision = _advance(state, at, "section_timeout")
        _record(
            state, state.decision.utterance, question, at, None, "timeout", decision
        )
        changed = True
    return changed


class Step(TypedDict, total=False):
    session: InterviewState
    answer: str
    guard: Guard
    generate: Callable | None
    offline: bool
    clock: Callable[[], float]
    proposal: TurnDecision | None


def _guard(step: Step) -> dict:
    answer, kind = inspect_answer(step["answer"])
    state = step["session"]
    if (
        kind == "clean"
        and step["generate"]
        and state.follow_ups < state.max_follow_ups
        and step["clock"]() < state.section_deadline
    ):
        result = classify(step["generate"], state, answer)
        if result == "unavailable":
            return {"answer": answer, "guard": kind, "offline": True}
        kind = result
        if kind == "injection":
            answer = BLOCKED
    return {"answer": answer, "guard": kind}


def _route(step: Step) -> str:
    state = step["session"]
    if (
        step["clock"]() >= state.section_deadline
        or state.follow_ups >= state.max_follow_ups
    ):
        return "apply"
    if step["guard"] == "clean":
        return "probe"
    return "apply"


def _probe(step: Step) -> dict:
    state, answer = step["session"], step["answer"]
    if not step["generate"] or step.get("offline"):
        return {"proposal": fallback(state, answer)}
    return {"proposal": propose(step["generate"], state, answer, step["clock"])}


def _apply(step: Step) -> dict:
    state = step["session"]
    now = step["clock"]()
    if expire(state, now):
        return {"session": state}
    question = state.question
    kind = step["guard"]
    decision = step.get("proposal")
    if (
        kind in {"injection", "empty", "off_topic", "short"}
        and state.follow_ups < state.max_follow_ups
    ):
        if kind == "short":
            if state.follow_ups + 1 >= state.hint_threshold and question.follow_up_hints:
                request = (
                    "Bạn có thể nêu một ví dụ cụ thể để làm rõ câu trả lời không? "
                    f"Gợi ý hướng mở rộng: {question.follow_up_hints[0]}"
                )
            else:
                request = (
                    "Bạn có thể nêu một ví dụ cụ thể để làm rõ câu trả lời không?"
                )
        else:
            request = (
                "Bạn vui lòng trả lời đúng trọng tâm câu hỏi sau. " + question.text
            )
        decision = TurnDecision(
            action="clarify",
            reason=kind,
            utterance=request,
        )
    if decision:
        state.follow_ups += 1
        current = state.ensure_progress()[state.section_index]
        current.follow_ups = state.follow_ups
        current.pending_decision = decision
    else:
        decision = _advance(
            state,
            now,
            "turn_limit" if state.follow_ups >= state.max_follow_ups else kind,
        )
    _record(
        state, state.decision.utterance, question, now, step["answer"], kind, decision
    )
    return {"session": state}


@cache
def _workflow():
    graph = StateGraph(Step)
    graph.add_node("guard", _guard)
    graph.add_node("probe", _probe)
    graph.add_node("apply", _apply)
    graph.add_edge(START, "guard")
    graph.add_conditional_edges("guard", _route, ["probe", "apply"])
    graph.add_edge("probe", "apply")
    graph.add_edge("apply", END)
    return graph.compile()


def answer_turn(
    state: InterviewState,
    answer: str,
    generate: Callable | None,
    clock: Callable[[], float],
) -> InterviewState:
    if (
        state.status(clock()) != "active"
        or expire(state, clock())
        or state.coding_active
        or state.all_oral_completed
    ):
        return state
    with tracing_context(enabled=False):
        result = _workflow().invoke(
            {"session": state, "answer": answer, "generate": generate, "clock": clock},
            config={"callbacks": []},
        )
    return result["session"]
