"""Freeze both interview clocks while preserving the original consent time."""

from .models import InterviewState, TurnDecision

PAUSE_WINDOW_SECONDS = 24 * 60 * 60


class TurnConflict(ValueError):
    pass


class ResumeExpired(ValueError):
    pass


class InvalidSection(ValueError):
    pass


def pause(state: InterviewState, now: float) -> None:
    if state.status(now) != "active" or now >= state.section_deadline:
        raise TurnConflict
    state.paused_at = now
    state.resume_until = now + PAUSE_WINDOW_SECONDS
    if state.retention_until is not None:
        state.resume_until = min(state.resume_until, state.retention_until)


def resume(state: InterviewState, now: float) -> None:
    if state.status(now) == "expired":
        raise ResumeExpired
    if state.paused_at is None or now < state.paused_at or state.ended:
        raise TurnConflict
    elapsed = now - state.paused_at
    state.section_started_at += elapsed
    if state.coding_active:
        state.coding.started_at += elapsed
    state.paused_seconds += elapsed
    state.paused_at = state.resume_until = None


def switch_section(state: InterviewState, target_index: int, now: float) -> None:
    if (
        state.status(now) != "active"
        or state.coding_active
        or state.all_oral_completed
        or now >= state.section_deadline
    ):
        raise TurnConflict
    progress = state.ensure_progress()
    if target_index < 0 or target_index >= len(progress):
        raise InvalidSection
    if target_index == state.section_index:
        return
    target = progress[target_index]
    if target.completed:
        raise TurnConflict
    current = progress[state.section_index]
    budget = float(state.plan.sections[state.section_index].time_budget_min * 60)
    current.elapsed_seconds = min(
        budget, current.elapsed_seconds + max(0.0, now - state.section_started_at)
    )
    current.question_index = state.question_index
    current.follow_ups = state.follow_ups
    current.pending_decision = state.decision
    state.section_index = target_index
    state.question_index = target.question_index
    state.follow_ups = target.follow_ups
    state.section_started_at = now
    if target.pending_decision and target.pending_decision.action in {
        "follow_up",
        "clarify",
    }:
        state.decision = target.pending_decision
    else:
        state.decision = TurnDecision(
            action="next_section",
            reason="section_switch",
            utterance=state.question.text,
        )


def end(state: InterviewState, now: float) -> None:
    if state.status(now) not in {"active", "paused"}:
        raise TurnConflict
    state.paused_at = state.resume_until = None
    state.follow_ups = 0
    state.phase = "ended"
    state.decision = TurnDecision(
        action="end",
        reason="candidate_ended",
        utterance="Cảm ơn bạn đã tham gia. Buổi phỏng vấn đã kết thúc.",
    )
    state.append_chat("assistant", "end", state.decision.utterance, now)
