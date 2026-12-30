"""Owner-only UC-04 routes. Public tests run live; hidden tests and SKILL grading run at evaluation."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from threading import Lock
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import Field, ValidationError, field_validator

from mocktrics.coding.assessment import (
    InvalidExercise,
    assign,
    eligible,
    explain,
    require_active,
    submit,
)
from mocktrics.coding.evaluator import evaluate_coding_submission
from mocktrics.coding.grading import hidden_cases
from mocktrics.coding.models import CodingEvaluation
from mocktrics.coding.sandbox import Results, SandboxUnavailable, run_code_in_sandbox
from mocktrics.coding.settings import apply_settings
from mocktrics.config import Runtime
from mocktrics.core.permissions import Role, Tool
from mocktrics.core.tools import ToolRunner
from mocktrics.core.trace import Run
from mocktrics.integrations.router import Router
from mocktrics.interview.engine import expire, finish_coding_phase
from mocktrics.interview.lifecycle import TurnConflict
from mocktrics.interview.models import InterviewState
from mocktrics.knowledge.schemas import PublicTask, Record, Task, Text

from . import interviews
from .accounts import User

router = APIRouter(prefix="/interviews/{key}/coding")
execution = Lock()
MAX_CODE_BYTES = 64 * 1024


class Selection(Record):
    task_id: Text | None = None


class Source(Record):
    code: str = Field(min_length=1, max_length=MAX_CODE_BYTES, repr=False)

    @field_validator("code")
    @classmethod
    def check_code(cls, value: str) -> str:
        if not value.strip() or len(value.encode("utf-8")) > MAX_CODE_BYTES:
            raise ValueError("Invalid submission size")
        return value


class Reply(Record):
    index: int = Field(ge=1, le=3)
    answer: str = Field(min_length=1, max_length=4000, repr=False)


class View(Record):
    version: int
    available: list[Task] = Field(default_factory=list)
    task: PublicTask | None = None
    public: Results | None = None
    hidden_passed: int | None = None
    question_index: int | None = None
    question: str | None = None
    completed: bool = False
    refusal: str | None = None
    evaluation: CodingEvaluation | None = None


def _tasks(*, include_unpublished: bool = False) -> dict[str, PublicTask]:
    return apply_settings(
        Runtime().mocktrics_runtime_dir,
        interviews.knowledge().coding_tasks,
        include_unpublished=include_unpublished,
    )


def _view(state: InterviewState, *, refusal: str | None = None) -> View:
    tasks = _tasks(include_unpublished=True)
    assessment = state.coding
    if not assessment:
        live_tasks = _tasks()
        return View(
            version=state.version, available=[t.meta for t in eligible(state, live_tasks)]
        )
    view = View(
        version=state.version,
        task=tasks.get(assessment.task_id),
        refusal=refusal,
    )
    if assessment.submission:
        view.public = assessment.submission.public
        view.hidden_passed = (
            assessment.submission.hidden.passed
            if assessment.submission.hidden is not None
            else None
        )
        view.completed = not assessment.active
        view.evaluation = assessment.submission.evaluation
        if assessment.pending:
            view.question_index = (
                assessment.submission.questions.index(assessment.pending) + 1
            )
            view.question = assessment.pending.prompt
    return view


@contextmanager
def _coding_generate(directory: Path, key: UUID) -> Iterator[Callable | None]:
    try:
        settings = interviews.ModelSettings()
    except ValidationError:
        yield None
        return
    run = Run(directory, session_id=key)
    with httpx.Client(trust_env=False) as client:
        yield partial(Router(settings, client).generate, run)


@contextmanager
def _session(key: UUID, user: User, *, write: bool = True):
    with interviews.interview_store() as store:
        state = store.read(key, user.id, interviews.time())
        if expire(
            state,
            interviews.time(),
            recovery_bank=lambda: interviews.recovery_bank(state),
        ):
            store.update(key, user.id, state, interviews.time())
        if write and state.status(interviews.time()) != "active":
            raise TurnConflict
        try:
            yield store, state
        except InvalidExercise:
            raise HTTPException(422, "Bài tập hoặc câu trả lời không hợp lệ.") from None
        except SandboxUnavailable:
            raise HTTPException(
                503, "Không thể chạy bài lúc này. Lượt nộp chưa bị tính."
            ) from None


@router.get("")
def current(key: UUID, user: User) -> View:
    with _session(key, user, write=False) as (_, state):
        return _view(state)


@router.post("")
def select(key: UUID, user: User, body: Selection | None = None) -> View:
    with _session(key, user) as (store, state):
        if state.phase != "coding" and not state.all_oral_completed:
            raise TurnConflict
        tasks = _tasks()
        chosen_id = body.task_id if body and body.task_id else None
        if chosen_id is None:
            pool = eligible(state, tasks)
            if not pool:
                raise InvalidExercise
            chosen_id = pool[0].meta.task_id
        assign(state, tasks, chosen_id, interviews.time())
        assigned = tasks[chosen_id]
        state.set_coding_card_status(
            "active",
            task_title=assigned.meta.title,
            language=assigned.meta.language,
        )
        store.update(key, user.id, state, interviews.time())
        return _view(state)


@contextmanager
def _sandbox():
    if not execution.acquire(blocking=False):
        raise HTTPException(503, "Môi trường chạy bài đang bận.")
    try:
        yield
    finally:
        execution.release()


def _task(state: InterviewState) -> PublicTask:
    assessment = require_active(state, interviews.time())
    if assessment.submission:
        raise TurnConflict
    return _tasks()[assessment.task_id]


def _check_current(store, key, owner, state):
    current = store.read(key, owner, interviews.time())
    if current.version != state.version:
        raise TurnConflict
    require_active(current, interviews.time())


@router.post("/run")
def run_public(key: UUID, user: User, body: Source) -> Results:
    with _session(key, user) as (store, state), _sandbox():
        task = _task(state)
        run = Run(store.path.parent, session_id=key)
        runner = ToolRunner(
            run,
            Role.CODING,
            {
                Tool.SANDBOX: lambda: run_code_in_sandbox(
                    task.meta,
                    body.code,
                    task.tests,
                    before_case=lambda: _check_current(store, key, user.id, state),
                    trace=run,
                )
            },
        )
        result = runner.invoke(Tool.SANDBOX)
        _check_current(store, key, user.id, state)
        return result


@router.post("/submit")
def grade(key: UUID, user: User, body: Source) -> View:
    """Run public tests only during live interview and generate adaptive Question 1/3."""
    with _sandbox(), _session(key, user) as (store, state):
        task = _task(state)
        run = Run(store.path.parent, session_id=key)

        def check():
            _check_current(store, key, user.id, state)

        runner = ToolRunner(
            run,
            Role.CODING,
            {
                Tool.SANDBOX: lambda: run_code_in_sandbox(
                    task.meta, body.code, task.tests, before_case=check, trace=run
                )
            },
        )
        public = runner.invoke(Tool.SANDBOX)
        now = interviews.time()
        with _coding_generate(store.path.parent, key) as generate:
            submit(state, body.code, public, None, now, task=task, generate=generate)
        state.set_coding_card_status(
            "submitted",
            task_title=task.meta.title,
            language=task.meta.language,
        )
        state.append_chat(
            "assistant",
            "coding_result",
            (
                f"Đã nộp **{task.meta.title}** ({task.meta.language}). "
                f"Kiểm thử công khai: {public.passed} đạt, {public.failed} sai, "
                f"{public.errors} lỗi, {public.timeout} quá giờ ({public.runtime_ms} ms). "
                "Bộ kiểm thử ẩn sẽ được chấm khi tổng kết đánh giá cuối buổi."
            ),
            now,
        )
        assert state.coding and state.coding.pending
        state.append_chat(
            "assistant",
            "coding_explain_prompt",
            f"Giải thích mã nguồn (1/3):\n{state.coding.pending.prompt}",
            now,
        )
        store.update(key, user.id, state, now)
        return _view(state)


@router.post("/explain")
def explanation(key: UUID, user: User, body: Reply) -> View:
    """Record an explanation answer (or politely refuse hidden-test probes) and adaptively generate Q2/Q3."""
    with _session(key, user) as (store, state):
        now = interviews.time()
        task = (
            _tasks(include_unpublished=True).get(state.coding.task_id)
            if state.coding
            else None
        )
        with _coding_generate(store.path.parent, key) as generate:
            outcome = explain(
                state,
                body.index,
                body.answer,
                now,
                task=task,
                generate=generate,
                auto_end=False,
            )
        if now >= state.deadline:
            raise TurnConflict
        assert state.coding and state.coding.submission

        if outcome.status == "refused":
            state.append_chat(
                "user",
                "blocked" if outcome.blocked else "coding_explain_answer",
                outcome.user_text,
                now,
            )
            state.append_chat(
                "assistant",
                "blocked" if outcome.blocked else "clarify",
                outcome.assistant_text or "",
                now,
            )
            store.update(key, user.id, state, now)
            return _view(state, refusal=outcome.assistant_text)

        state.append_chat(
            "user",
            "blocked" if outcome.blocked else "coding_explain_answer",
            outcome.user_text,
            now,
        )
        if outcome.status == "skipped_blocked" and outcome.assistant_text:
            state.append_chat(
                "assistant",
                "blocked" if outcome.blocked else "clarify",
                outcome.assistant_text,
                now,
            )
        if state.coding.pending is not None:
            next_index = (
                state.coding.submission.questions.index(state.coding.pending) + 1
            )
            state.append_chat(
                "assistant",
                "coding_explain_prompt",
                f"Giải thích mã nguồn ({next_index}/3):\n{state.coding.pending.prompt}",
                now,
            )
        elif state.all_oral_completed:
            finish_coding_phase(
                state, now, recovery_bank=lambda: interviews.recovery_bank(state)
            )
        else:
            state.set_coding_card_status("completed")
        store.update(key, user.id, state, now)
        return _view(state)


def evaluate_session_coding(
    key: UUID, state: InterviewState, directory: Path
) -> CodingEvaluation | None:
    """Run hidden tests and SKILL-guided coding review at end-of-session evaluation."""
    if not state.coding or not state.coding.submission:
        return None
    submission = state.coding.submission
    if (
        submission.evaluation is not None
        and submission.evaluation.status == "graded"
    ):
        return submission.evaluation

    tasks = _tasks(include_unpublished=True)
    task = tasks.get(state.coding.task_id)
    if task is None:
        return None

    run = Run(directory, session_id=key)
    now = interviews.time()

    if not execution.acquire(blocking=False):
        evaluation = CodingEvaluation(
            status="sandbox_unavailable",
            task_id=task.meta.task_id,
            task_title=task.meta.title,
            language=task.meta.language,
            public=submission.public,
            hidden=None,
            hidden_total=None,
            runtime_ms=submission.public.runtime_ms,
            code_quality_summary=(
                "Môi trường chạy bài đang bận nên chưa thể chạy kiểm thử ẩn. "
                "Đây là lỗi hệ thống tạm thời và không tính là ứng viên làm sai."
            ),
            complexity_note="Chưa hoàn tất đánh giá bài code do sandbox đang bận.",
            system_error_message=(
                "Môi trường sandbox đang bận (lỗi hệ thống — không tính là ứng viên làm sai). "
                "Bạn có thể bấm thử chấm lại bài code sau."
            ),
            graded_at=now,
        )
        submission.evaluation = evaluation
        return evaluation

    try:
        with _coding_generate(directory, key) as generate:
            return evaluate_coding_submission(
                task,
                submission,
                knowledge_root=Path("data/knowledge"),
                run=run,
                now=now,
                sandbox_runner=run_code_in_sandbox,
                hidden_loader=hidden_cases,
                generate=generate,
            )
    finally:
        execution.release()


@router.post("/evaluate")
def evaluate_coding(key: UUID, user: User) -> CodingEvaluation:
    """Run or retry end-of-session hidden test grading and SKILL evaluation without re-running oral grading."""
    with interviews.interview_store() as store:
        state = store.read(key, user.id, interviews.time())
        if expire(
            state,
            interviews.time(),
            recovery_bank=lambda: interviews.recovery_bank(state),
        ):
            store.update(key, user.id, state, interviews.time())
        if not state.ended:
            raise HTTPException(409, "Chỉ chấm bài lập trình khi phiên đã kết thúc.")
        if not state.coding or not state.coding.submission:
            raise HTTPException(404, "Phiên không có bài lập trình đã nộp.")
        result = evaluate_session_coding(key, state, store.path.parent)
        if result is None:
            raise HTTPException(404, "Không tìm thấy đề bài lập trình để chấm.")
        store.update(key, user.id, state, interviews.time())
        return result
