"""Administrator-only publishing with optimistic concurrency, soft deletion and coding verification."""

from time import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field, PositiveInt, StrictBool, ValidationError

from mocktrics.coding.sandbox import (
    CaseOutcome,
    Results,
    SandboxUnavailable,
    run_code_in_sandbox_detailed,
)
from mocktrics.coding.settings import (
    CodingSettingsStore,
    StoredCodingTask,
    default_driver_code,
    merged_admin_tasks,
)
from mocktrics.config import Runtime
from mocktrics.core.trace import Run
from mocktrics.grading.validation import InvalidRubric
from mocktrics.knowledge import editions
from mocktrics.knowledge.schemas import (
    Case,
    Difficulty,
    HiddenCase,
    Limits,
    Question,
    QuestionKey,
    Rubric,
    Task,
)

from . import coding, interviews
from .accounts import Input, User, require_admin
from .questions import catalog

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])


class Bank(editions.Edition):
    competencies: dict[str, str]


class EditQuestion(Input):
    revision: PositiveInt
    question: Question
    key: QuestionKey


class CreateQuestion(Input):
    revision: PositiveInt
    question: Question
    key: QuestionKey


class EditRubric(Input):
    revision: PositiveInt
    rubric: Rubric


class CodingTaskConfig(BaseModel):
    task_id: str
    title: str
    language: Literal["python", "javascript"]
    entrypoint: str
    difficulty: Difficulty
    est_minutes: int
    statement: str = ""
    starter_code: str = ""
    driver_code: str = ""
    public_tests: list[Case] = Field(default_factory=list)
    hidden_tests: list[HiddenCase] = Field(default_factory=list)
    reference_solution: str = ""
    discussion_prompts: list[str] = Field(default_factory=list)
    published: bool = True
    verified_at: float | None = None
    is_custom: bool = False


class EditCodingTask(Input):
    difficulty: Difficulty
    est_minutes: int = Field(ge=1, le=60, strict=True)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    language: Literal["python", "javascript"] | None = None
    entrypoint: str | None = Field(default=None, min_length=1, max_length=80)
    statement: str | None = Field(default=None, min_length=1, max_length=20000)
    starter_code: str | None = Field(default=None, min_length=1, max_length=32000)
    driver_code: str | None = Field(default=None, max_length=64000)
    public_tests: list[Case] | None = Field(default=None, min_length=1)
    hidden_tests: list[HiddenCase] | None = None
    reference_solution: str | None = Field(default=None, max_length=64000)
    discussion_prompts: list[str] | None = None
    published: StrictBool | None = None


class CreateCodingTask(Input):
    task_id: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    title: str = Field(min_length=1, max_length=200)
    language: Literal["python", "javascript"]
    entrypoint: str = Field(min_length=1, max_length=80)
    difficulty: Difficulty
    est_minutes: int = Field(ge=1, le=60, strict=True)
    statement: str = Field(min_length=1, max_length=20000)
    starter_code: str = Field(min_length=1, max_length=32000)
    driver_code: str = Field(default="", max_length=64000)
    public_tests: list[Case] = Field(min_length=1)
    hidden_tests: list[HiddenCase] = Field(default_factory=list)
    reference_solution: str = Field(default="", max_length=64000)
    discussion_prompts: list[str] = Field(default_factory=list)
    published: StrictBool = False


class VerifyCodingTaskRequest(Input):
    reference_solution: str | None = Field(default=None, max_length=64000)
    public_tests: list[Case] | None = None
    hidden_tests: list[HiddenCase] | None = None


class VerifyCodingTaskResult(BaseModel):
    task_id: str
    verified: bool
    public: Results
    hidden: Results
    public_cases: list[CaseOutcome]
    hidden_cases: list[CaseOutcome]
    runtime_ms: int
    verified_at: float | None = None


def stale() -> HTTPException:
    return HTTPException(409, "Kho câu hỏi đã thay đổi. Vui lòng tải lại.")


def load(revision: int | None = None) -> editions.Edition:
    try:
        bank = editions.current()
    except (ValueError, LookupError):
        raise HTTPException(503, "Không đọc được kho chấm điểm.") from None
    if revision is not None and bank.revision != revision:
        raise stale()
    return bank


def publish(bank: editions.Edition, user: User) -> None:
    try:
        editor = editions.Editor()
    except ValidationError:
        raise HTTPException(503, "Chưa cấu hình quyền xuất bản.") from None
    try:
        with editor.writer() as db:
            editions.append(db, bank, user.id)
    except UniqueViolation:
        raise stale() from None
    except (ValueError, KeyError, InvalidRubric):
        raise HTTPException(
            422, "Kiểm tra liên kết câu hỏi, tín hiệu và thang điểm."
        ) from None


@router.get("/bank")
def read() -> Bank:
    return Bank(**load().model_dump(), competencies=catalog().competencies)


def index(bank: editions.Edition, key: str) -> int:
    for i, item in enumerate(bank.questions):
        if item.question_id == key:
            return i
    raise HTTPException(404, "Không tìm thấy câu hỏi.")


@router.post("/questions", status_code=201)
def create_question(body: CreateQuestion, user: User) -> Question:
    bank = load(body.revision)
    question = body.question
    if question.question_id != body.key.question_id:
        raise HTTPException(422, "Mã câu hỏi và mã đáp án không khớp.")
    if any(item.question_id == question.question_id for item in bank.questions):
        raise HTTPException(409, "Mã câu hỏi đã tồn tại.")
    if question.competency_id not in catalog().competencies:
        raise HTTPException(422, "Năng lực không hợp lệ.")
    if not question.competency_id.startswith(f"{question.role}."):
        raise HTTPException(422, "Năng lực phải thuộc vị trí đã chọn.")
    bank.questions.append(question.model_copy(update={"version": 1}))
    bank.keys[question.question_id] = body.key
    publish(bank, user)
    return question.model_copy(update={"version": 1})


@router.put("/questions/{key}", status_code=204)
def edit(key: str, body: EditQuestion, user: User) -> None:
    bank = load(body.revision)
    position = index(bank, key)
    previous = bank.questions[position]
    question = body.question
    if (
        question.question_id != key
        or body.key.question_id != key
        or question.version != previous.version
    ):
        raise HTTPException(422, "Không thể đổi mã hoặc phiên bản câu hỏi.")
    if question.competency_id not in catalog().competencies:
        raise HTTPException(422, "Năng lực không hợp lệ.")
    bank.questions[position] = question.model_copy(
        update={"version": previous.version + 1}
    )
    bank.keys[key] = body.key
    publish(bank, user)


@router.delete("/questions/{key}", status_code=204)
def remove(key: str, revision: PositiveInt, user: User) -> None:
    bank = load(revision)
    bank.questions.pop(index(bank, key))
    del bank.keys[key]
    publish(bank, user)


@router.put("/rubrics/{key}", status_code=204)
def edit_rubric(key: str, body: EditRubric, user: User) -> None:
    bank = load(body.revision)
    old = bank.rubrics.get(key)
    if not old:
        raise HTTPException(404, "Không tìm thấy rubric.")
    if any(
        getattr(old, k) != getattr(body.rubric, k)
        for k in ("rubric_id", "rubric_version", "competency_id", "role")
    ):
        raise HTTPException(422, "Không thể thay đổi định danh rubric.")
    bank.rubrics[key] = body.rubric
    publish(bank, user)


def _as_config(record: StoredCodingTask) -> CodingTaskConfig:
    return CodingTaskConfig(**record.model_dump())


@router.get("/coding-tasks")
def coding_tasks() -> list[CodingTaskConfig]:
    merged = merged_admin_tasks(
        Runtime().mocktrics_runtime_dir, interviews.knowledge().coding_tasks
    )
    return [_as_config(item) for item in merged.values()]


@router.post("/coding-tasks", status_code=201)
def create_coding_task(body: CreateCodingTask) -> CodingTaskConfig:
    runtime_dir = Runtime().mocktrics_runtime_dir
    merged = merged_admin_tasks(runtime_dir, interviews.knowledge().coding_tasks)
    if body.task_id in merged:
        raise HTTPException(409, "Mã bài lập trình đã tồn tại.")
    pub_ids = {c.id for c in body.public_tests}
    hid_ids = {c.id for c in body.hidden_tests}
    if pub_ids & hid_ids:
        raise HTTPException(422, "Mã test case Sample và Hidden không được trùng nhau.")
    record = StoredCodingTask(
        task_id=body.task_id,
        title=body.title.strip(),
        language=body.language,
        entrypoint=body.entrypoint.strip(),
        difficulty=body.difficulty,
        est_minutes=body.est_minutes,
        statement=body.statement.strip(),
        starter_code=body.starter_code,
        driver_code=body.driver_code or default_driver_code(body.language),
        public_tests=body.public_tests,
        hidden_tests=body.hidden_tests,
        reference_solution=body.reference_solution,
        discussion_prompts=body.discussion_prompts
        or ["Giải thích độ phức tạp thời gian và bộ nhớ của lời giải."],
        published=body.published,
        verified_at=None,
        is_custom=True,
    )
    saved = CodingSettingsStore(runtime_dir).save_record(record)
    return _as_config(saved)


@router.put("/coding-tasks/{task_id}")
def edit_coding_task(task_id: str, body: EditCodingTask) -> CodingTaskConfig:
    runtime_dir = Runtime().mocktrics_runtime_dir
    merged = merged_admin_tasks(runtime_dir, interviews.knowledge().coding_tasks)
    existing = merged.get(task_id)
    if existing is None:
        raise HTTPException(404, "Không tìm thấy bài lập trình.")
    store = CodingSettingsStore(runtime_dir)

    has_rich_fields = any(
        getattr(body, field) is not None
        for field in (
            "title",
            "language",
            "entrypoint",
            "statement",
            "starter_code",
            "driver_code",
            "public_tests",
            "hidden_tests",
            "reference_solution",
            "discussion_prompts",
            "published",
        )
    )
    if not has_rich_fields:
        store.save(task_id, body.difficulty, body.est_minutes)
        updated = merged_admin_tasks(runtime_dir, interviews.knowledge().coding_tasks)[
            task_id
        ]
        return _as_config(updated)

    pub_tests = body.public_tests if body.public_tests is not None else existing.public_tests
    hid_tests = body.hidden_tests if body.hidden_tests is not None else existing.hidden_tests
    if {c.id for c in pub_tests} & {c.id for c in hid_tests}:
        raise HTTPException(422, "Mã test case Sample và Hidden không được trùng nhau.")

    updated_record = existing.model_copy(
        update={
            "difficulty": body.difficulty,
            "est_minutes": body.est_minutes,
            "title": body.title.strip() if body.title is not None else existing.title,
            "language": body.language or existing.language,
            "entrypoint": body.entrypoint.strip()
            if body.entrypoint is not None
            else existing.entrypoint,
            "statement": body.statement.strip()
            if body.statement is not None
            else existing.statement,
            "starter_code": body.starter_code
            if body.starter_code is not None
            else existing.starter_code,
            "driver_code": body.driver_code
            if body.driver_code is not None
            else existing.driver_code,
            "public_tests": pub_tests,
            "hidden_tests": hid_tests,
            "reference_solution": body.reference_solution
            if body.reference_solution is not None
            else existing.reference_solution,
            "discussion_prompts": body.discussion_prompts
            if body.discussion_prompts is not None
            else existing.discussion_prompts,
            "published": body.published
            if body.published is not None
            else existing.published,
        }
    )
    saved = store.save_record(updated_record)
    return _as_config(saved)


@router.post("/coding-tasks/{task_id}/verify")
def verify_coding_task(
    task_id: str, body: VerifyCodingTaskRequest
) -> VerifyCodingTaskResult:
    runtime_dir = Runtime().mocktrics_runtime_dir
    merged = merged_admin_tasks(runtime_dir, interviews.knowledge().coding_tasks)
    existing = merged.get(task_id)
    if existing is None:
        raise HTTPException(404, "Không tìm thấy bài lập trình.")

    solution = (
        body.reference_solution
        if body.reference_solution is not None
        else existing.reference_solution
    )
    if not solution.strip():
        raise HTTPException(
            422, "Cần nhập lời giải chuẩn (reference_solution) để chạy Verify."
        )

    pub_tests = body.public_tests if body.public_tests is not None else existing.public_tests
    hid_tests = body.hidden_tests if body.hidden_tests is not None else existing.hidden_tests
    if not pub_tests:
        raise HTTPException(422, "Bài lập trình cần ít nhất 1 Sample test case.")

    task_meta = Task(
        task_id=existing.task_id,
        title=existing.title,
        difficulty=existing.difficulty,
        est_minutes=existing.est_minutes,
        language=existing.language,
        entrypoint=existing.entrypoint,
        limits=Limits(time_s_per_test=10, memory_mb=256, network=False),
        public_tests="public_tests.json",
        discussion_prompts=existing.discussion_prompts or ["Giải thích lời giải."],
    )
    trace = Run(runtime_dir)
    with coding._sandbox():
        try:
            pub_res, pub_cases = run_code_in_sandbox_detailed(
                task_meta, solution, pub_tests, trace=trace
            )
            if hid_tests:
                hid_res, hid_cases = run_code_in_sandbox_detailed(
                    task_meta, solution, hid_tests, trace=trace
                )
            else:
                hid_res, hid_cases = Results(), []
        except SandboxUnavailable:
            raise HTTPException(
                503,
                "Không thể kết nối Docker Sandbox để chạy Verify lúc này.",
            ) from None

    all_passed = (
        pub_res.failed == 0
        and pub_res.errors == 0
        and pub_res.timeout == 0
        and hid_res.failed == 0
        and hid_res.errors == 0
        and hid_res.timeout == 0
        and pub_res.passed == len(pub_tests)
        and hid_res.passed == len(hid_tests)
    )
    verified_at: float | None = None
    if all_passed:
        verified_at = time()
        store = CodingSettingsStore(runtime_dir)
        store.save_record(
            existing.model_copy(
                update={
                    "reference_solution": solution,
                    "public_tests": pub_tests,
                    "hidden_tests": hid_tests,
                    "verified_at": verified_at,
                }
            )
        )

    return VerifyCodingTaskResult(
        task_id=task_id,
        verified=all_passed,
        public=pub_res,
        hidden=hid_res,
        public_cases=pub_cases,
        hidden_cases=hid_cases,
        runtime_ms=pub_res.runtime_ms + hid_res.runtime_ms,
        verified_at=verified_at,
    )
