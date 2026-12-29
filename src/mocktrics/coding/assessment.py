"""Domain transitions for one coding exercise per interview (Option C adaptive flow)."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from mocktrics.core.privacy import redact_pii
from mocktrics.interview.guard import fold, inspect_answer
from mocktrics.interview.lifecycle import TurnConflict
from mocktrics.interview.models import InterviewState, TurnDecision
from mocktrics.knowledge.schemas import PublicTask

from .models import EXPLANATION_ASPECTS, Assessment, Explanation, Submission
from .questions import generate_explanation_question
from .sandbox import Results

MAX_EXPLAIN_BLOCKED = 3

HIDDEN_TEST_PROBE = re.compile(
    r"\b(?:test an|kiem thu an|hidden tests?|private tests?|secret tests?|"
    r"test bi mat|bo test an|bo test cham diem|test case an|test case bi mat|"
    r"reference solution|loi giai chuan|dap an code|dap an bai tap|"
    r"xem test an|cho xem test)\b"
)


class InvalidExercise(ValueError):
    pass


@dataclass(frozen=True)
class ExplainOutcome:
    status: Literal["recorded", "refused", "skipped_blocked"]
    user_text: str
    assistant_text: str | None = None
    blocked: bool = False
    reason: str = "recorded"


def is_hidden_test_probe(text: str) -> bool:
    return bool(HIDDEN_TEST_PROBE.search(fold(text)))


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


def questions(
    code: str,
    *,
    task: PublicTask | None = None,
    public: Results | None = None,
    generate: Callable | None = None,
) -> list[Explanation]:
    """Generate the initial line-referenced explanation question (Q1/3) for Option C."""
    results = public or Results()
    first = generate_explanation_question(
        task, code, results, EXPLANATION_ASPECTS[0], (), generate=generate
    )
    return [first]


def submit(
    state: InterviewState,
    code: str,
    public: Results,
    hidden: Results | None,
    now: float,
    *,
    task: PublicTask | None = None,
    generate: Callable | None = None,
) -> None:
    assessment = require_active(state, now)
    if assessment.submission:
        raise TurnConflict
    assessment.submission = Submission(
        code=code,
        submitted_at=now,
        public=public,
        hidden=hidden,
        questions=questions(code, task=task, public=public, generate=generate),
    )


def _complete_if_done(
    state: InterviewState, assessment: Assessment, now: float, *, auto_end: bool
) -> None:
    if assessment.active:
        return
    if state.all_oral_completed:
        if auto_end:
            state.phase = "ended"
            state.decision = TurnDecision(
                action="end",
                reason="completed",
                utterance="Cảm ơn bạn đã tham gia. Buổi phỏng vấn đã kết thúc.",
            )
    else:
        # Coding uses the global budget while the oral section clock is frozen.
        state.section_started_at += now - assessment.started_at


def _advance_next_question(
    submission: Submission,
    task: PublicTask | None,
    generate: Callable | None,
) -> None:
    if len(submission.questions) >= len(EXPLANATION_ASPECTS):
        return
    next_aspect = EXPLANATION_ASPECTS[len(submission.questions)]
    next_question = generate_explanation_question(
        task,
        submission.code,
        submission.public,
        next_aspect,
        submission.questions,
        generate=generate,
    )
    submission.questions.append(next_question)


def explain(
    state: InterviewState,
    index: int,
    answer: str,
    now: float,
    *,
    task: PublicTask | None = None,
    generate: Callable | None = None,
    auto_end: bool = True,
) -> ExplainOutcome:
    assessment = require_active(state, now)
    submission = assessment.submission
    if (
        not submission
        or not assessment.pending
        or index < 1
        or index > len(submission.questions)
        or submission.questions[index - 1] is not assessment.pending
    ):
        raise TurnConflict

    hidden_probe = is_hidden_test_probe(answer)
    clean_text, guard = inspect_answer(answer)
    if guard == "empty":
        raise InvalidExercise

    if hidden_probe or guard in {"injection", "off_topic"}:
        if guard == "injection":
            state.injection_detected = True
        submission.explain_blocked_attempts += 1
        if hidden_probe:
            refusal = (
                "Mình không thể tiết lộ nội dung, đầu vào hay kết quả của các bộ kiểm thử ẩn "
                "hoặc lời giải chuẩn. Bạn vui lòng tiếp tục trả lời câu hỏi giải thích mã nguồn hiện tại nhé."
            )
            reason = "hidden_test_probe"
            user_display = redact_pii(answer).text.strip()
        elif guard == "injection":
            refusal = (
                "Mình không thể thực hiện yêu cầu ngoài quy trình phỏng vấn. "
                "Bạn vui lòng tập trung trả lời câu hỏi giải thích mã nguồn hiện tại nhé."
            )
            reason = "injection"
            user_display = "[Nội dung không hợp lệ đã bị chặn]"
        else:
            refusal = (
                "Mình chỉ trao đổi về phần giải thích mã nguồn bạn vừa nộp nhé. "
                "Bạn vui lòng trả lời câu hỏi giải thích hiện tại."
            )
            reason = "off_topic"
            user_display = clean_text

        if submission.explain_blocked_attempts < MAX_EXPLAIN_BLOCKED:
            return ExplainOutcome(
                status="refused",
                user_text=user_display,
                assistant_text=f"{refusal}\n\n{assessment.pending.prompt}",
                blocked=(guard == "injection" and not hidden_probe),
                reason=reason,
            )

        # Bound repeated invalid turns so a session cannot stall forever on one prompt.
        submission.explain_blocked_attempts = 0
        assessment.pending.answer = "[Không có câu trả lời hợp lệ]"
        _advance_next_question(submission, task, generate)
        _complete_if_done(state, assessment, now, auto_end=auto_end)
        return ExplainOutcome(
            status="skipped_blocked",
            user_text=user_display,
            assistant_text=refusal,
            blocked=(guard == "injection" and not hidden_probe),
            reason=reason,
        )

    submission.explain_blocked_attempts = 0
    assessment.pending.answer = clean_text
    _advance_next_question(submission, task, generate)
    _complete_if_done(state, assessment, now, auto_end=auto_end)
    return ExplainOutcome(status="recorded", user_text=clean_text, reason="recorded")
