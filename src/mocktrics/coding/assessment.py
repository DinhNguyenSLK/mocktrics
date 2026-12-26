"""Domain transitions for one coding exercise per interview."""

import re

from mocktrics.interview.guard import fold, inspect_answer
from mocktrics.interview.lifecycle import TurnConflict
from mocktrics.interview.models import InterviewState, TurnDecision
from mocktrics.knowledge.schemas import PublicTask

from .models import Assessment, Explanation, Submission
from .sandbox import Results


class InvalidExercise(ValueError):
    pass


def eligible(state: InterviewState, tasks: dict[str, PublicTask]) -> list[PublicTask]:
    if not state.coding_enabled:
        return []
    if state.coding_difficulty is not None:
        return [
            task
            for task in tasks.values()
            if task.meta.difficulty == state.coding_difficulty
        ]
    return list(tasks.values())


def assign(
    state: InterviewState, tasks: dict[str, PublicTask], task_id: str, now: float
) -> None:
    if (
        state.coding
        or state.status(now) != "active"
        or now >= state.deadline
        or (not state.all_oral_completed and now >= state.section_deadline)
    ):
        raise TurnConflict
    if task_id not in {task.meta.task_id for task in eligible(state, tasks)}:
        raise InvalidExercise
    state.coding = Assessment(task_id=task_id, started_at=now)


def require_active(state: InterviewState, now: float) -> Assessment:
    if (
        state.status(now) != "active"
        or now >= state.deadline
        or not state.coding_active
    ):
        raise TurnConflict
    return state.coding


def questions(code: str) -> list[Explanation]:
    lines = [
        (n, line.strip())
        for n, line in enumerate(code.splitlines(), 1)
        if line.strip() and not line.strip().startswith(("#", "//"))
    ]
    if not lines:
        lines = [
            (n, line.strip())
            for n, line in enumerate(code.splitlines(), 1)
            if line.strip()
        ]
    prompts = [
        "Thao tác này ảnh hưởng thế nào đến độ phức tạp thời gian và bộ nhớ của lời giải?",
        "Trường hợp biên nào có thể ảnh hưởng đến đoạn này và bạn sẽ kiểm thử ra sao?",
        "Bạn sẽ cải tiến đoạn này như thế nào và đánh đổi điều gì?",
    ]
    anchors = [lines[len(lines) // 2], lines[-1], lines[0]]
    return [
        Explanation(line=n, prompt=f"Dòng {n} — `{line}`. {prompt}")
        for (n, line), prompt in zip(anchors, prompts, strict=True)
    ]


def submit(
    state: InterviewState, code: str, public: Results, hidden: Results, now: float
) -> None:
    assessment = require_active(state, now)
    if assessment.submission:
        raise TurnConflict
    assessment.submission = Submission(
        code=code,
        submitted_at=now,
        public=public,
        hidden=hidden,
        questions=questions(code),
    )


def explain(state: InterviewState, index: int, answer: str, now: float) -> None:
    assessment = require_active(state, now)
    submission = assessment.submission
    if (
        not submission
        or not assessment.pending
        or submission.questions[index - 1] is not assessment.pending
    ):
        raise TurnConflict
    text, guard = inspect_answer(answer)
    if guard in {"injection", "empty", "off_topic"} or re.search(
        r"\b(?:test an|hidden tests?|reference solution)\b", fold(text)
    ):
        raise InvalidExercise
    assessment.pending.answer = text
    if not assessment.active:
        if state.all_oral_completed:
            state.decision = TurnDecision(
                action="end",
                reason="completed",
                utterance="Cảm ơn bạn đã tham gia. Buổi phỏng vấn đã kết thúc.",
            )
        else:
            # Coding uses the global budget while the oral section clock is frozen.
            state.section_started_at += now - assessment.started_at
