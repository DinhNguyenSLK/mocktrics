"""Administrator-only publishing with optimistic concurrency and soft deletion."""

from fastapi import APIRouter, Depends, HTTPException
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field, PositiveInt, ValidationError

from mocktrics.coding.settings import CodingSettingsStore, apply_settings
from mocktrics.config import Runtime
from mocktrics.grading.validation import InvalidRubric
from mocktrics.knowledge import editions
from mocktrics.knowledge.schemas import Difficulty, Question, QuestionKey, Rubric

from . import interviews
from .accounts import Input, User, require_admin
from .questions import catalog

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])


class Bank(editions.Edition):
    competencies: dict[str, str]


class EditQuestion(Input):
    revision: PositiveInt
    question: Question
    key: QuestionKey


class EditRubric(Input):
    revision: PositiveInt
    rubric: Rubric


class CodingTaskConfig(BaseModel):
    task_id: str
    title: str
    language: str
    entrypoint: str
    difficulty: Difficulty
    est_minutes: int


class EditCodingTask(Input):
    difficulty: Difficulty
    est_minutes: int = Field(ge=1, le=60, strict=True)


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


@router.get("/coding-tasks")
def coding_tasks() -> list[CodingTaskConfig]:
    tasks = apply_settings(
        Runtime().mocktrics_runtime_dir, interviews.knowledge().coding_tasks
    )
    return [
        CodingTaskConfig(
            task_id=task.meta.task_id,
            title=task.meta.title,
            language=task.meta.language,
            entrypoint=task.meta.entrypoint,
            difficulty=task.meta.difficulty,
            est_minutes=task.meta.duration_min,
        )
        for task in tasks.values()
    ]


@router.put("/coding-tasks/{task_id}")
def edit_coding_task(task_id: str, body: EditCodingTask) -> CodingTaskConfig:
    base = interviews.knowledge().coding_tasks
    if task_id not in base:
        raise HTTPException(404, "Không tìm thấy bài lập trình.")
    store = CodingSettingsStore(Runtime().mocktrics_runtime_dir)
    store.save(task_id, body.difficulty, body.est_minutes)
    updated = apply_settings(Runtime().mocktrics_runtime_dir, base)[task_id].meta
    return CodingTaskConfig(
        task_id=updated.task_id,
        title=updated.title,
        language=updated.language,
        entrypoint=updated.entrypoint,
        difficulty=updated.difficulty,
        est_minutes=updated.duration_min,
    )
