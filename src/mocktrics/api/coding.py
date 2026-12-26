"""Owner-only UC-04 routes. No hidden case details cross this boundary."""

from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import Field, field_validator

from mocktrics.coding.assessment import (
    InvalidExercise,
    assign,
    eligible,
    explain,
    require_active,
    submit,
)
from mocktrics.coding.grading import hidden_cases
from mocktrics.coding.sandbox import Results, SandboxUnavailable, run_code_in_sandbox
from mocktrics.coding.settings import apply_settings
from mocktrics.config import Runtime
from mocktrics.core.trace import Run
from mocktrics.interview.engine import expire
from mocktrics.interview.lifecycle import TurnConflict
from mocktrics.interview.models import InterviewState
from mocktrics.knowledge.schemas import PublicTask, Record, Task, Text

from . import interviews
from .accounts import User

router = APIRouter(prefix="/interviews/{key}/coding")
execution = Lock()
MAX_CODE_BYTES = 64 * 1024


class Selection(Record):
    task_id: Text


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


def _tasks() -> dict[str, PublicTask]:
    return apply_settings(
        Runtime().mocktrics_runtime_dir, interviews.knowledge().coding_tasks
    )


def _view(state: InterviewState) -> View:
    tasks = _tasks()
    assessment = state.coding
    if not assessment:
        return View(
            version=state.version, available=[t.meta for t in eligible(state, tasks)]
        )
    view = View(version=state.version, task=tasks[assessment.task_id])
    if assessment.submission:
        view.public = assessment.submission.public
        view.hidden_passed = assessment.submission.hidden.passed
        view.completed = not assessment.active
        if assessment.pending:
            view.question_index = (
                assessment.submission.questions.index(assessment.pending) + 1
            )
            view.question = assessment.pending.prompt
    return view


@contextmanager
def _session(key: UUID, user: User, *, write: bool = True):
    with interviews.interview_store() as store:
        state = store.read(key, user.id, interviews.time())
        if expire(state, interviews.time()):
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
def select(key: UUID, user: User, body: Selection) -> View:
    with _session(key, user) as (store, state):
        assign(state, _tasks(), body.task_id, interviews.time())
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
        result = run_code_in_sandbox(
            task.meta,
            body.code,
            task.tests,
            before_case=lambda: _check_current(store, key, user.id, state),
            trace=run,
        )
        _check_current(store, key, user.id, state)
        return result


@router.post("/submit")
def grade(key: UUID, user: User, body: Source) -> View:
    with _sandbox(), _session(key, user) as (store, state):
        task = _task(state)
        run = Run(store.path.parent, session_id=key)
        try:
            cases = hidden_cases(Path("data/knowledge"), task, run)
        except ValueError:
            raise SandboxUnavailable from None

        def check():
            _check_current(store, key, user.id, state)

        public = run_code_in_sandbox(
            task.meta, body.code, task.tests, before_case=check, trace=run
        )
        hidden = run_code_in_sandbox(
            task.meta, body.code, cases, before_case=check, trace=run
        )
        submit(state, body.code, public, hidden, interviews.time())
        store.update(key, user.id, state, interviews.time())
        return _view(state)


@router.post("/explain")
def explanation(key: UUID, user: User, body: Reply) -> View:
    with _session(key, user) as (store, state):
        explain(state, body.index, body.answer, interviews.time())
        if interviews.time() >= state.deadline:
            raise TurnConflict
        store.update(key, user.id, state, interviews.time())
        return _view(state)
