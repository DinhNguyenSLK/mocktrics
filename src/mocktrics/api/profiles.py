"""UC-01 profiling and owner-scoped candidate CV, JD and project notes library."""

from base64 import b64decode
from binascii import Error
from threading import Lock
from time import time
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import Field, ValidationError

from mocktrics.config import ModelSettings, Runtime
from mocktrics.core.trace import Run
from mocktrics.integrations.router import InvalidOutput, ModelError, Router
from mocktrics.knowledge.schemas import Level, Role
from mocktrics.profiling.analysis import analyze
from mocktrics.profiling.documents import MAX_BYTES, InvalidDocument, extract
from mocktrics.profiling.library import (
    MatchBreakdown,
    ProfileLibraryStore,
    ProfileLibraryView,
    ProjectNote,
    SavedCV,
    SavedJob,
    compute_match,
)
from mocktrics.profiling.models import CompetencyProfile
from mocktrics.profiling.privacy import PrivacyUnavailable
from mocktrics.profiling.target import Target, UnsupportedTarget, resolve

from . import interviews
from .accounts import Input, User

router = APIRouter()
processing = Lock()


class Job(Target):
    jd: str = Field(min_length=1, max_length=20000, pattern=r"\S")


class Upload(Job):
    format: Literal["pdf", "docx"]
    cv: str = Field(min_length=1, max_length=4 * ((MAX_BYTES + 2) // 3))


class SaveCVRequest(Input):
    title: str = Field(min_length=1, max_length=160)
    filename: str | None = Field(default=None, max_length=200)
    format: Literal["pdf", "docx", "text"]
    cv_b64: str | None = Field(default=None, max_length=4 * ((MAX_BYTES + 2) // 3))
    content_text: str | None = Field(default=None, max_length=60000)


class SaveJobRequest(Input):
    title: str = Field(min_length=1, max_length=160)
    company: str = Field(default="", max_length=120)
    role: Role
    target_level: Level
    jd_text: str = Field(min_length=1, max_length=20000, pattern=r"\S")
    cv_id: str | None = None
    profile: CompetencyProfile | None = None


class MatchJobRequest(Input):
    cv_id: str | None = None
    profile: CompetencyProfile | None = None


class SaveNoteRequest(Input):
    title: str = Field(min_length=1, max_length=160)
    tech_stack: list[str] = Field(default_factory=list, max_length=20)
    summary: str = Field(min_length=1, max_length=4000)
    highlights: list[str] = Field(default_factory=list, max_length=12)


def _retention_days() -> int:
    return interviews.knowledge().data_retention.interviews.retention_days


@router.post("/profiles/target")
def target(body: Job) -> Target:
    try:
        return resolve(body.jd, body)
    except UnsupportedTarget:
        raise HTTPException(
            422, "JD có cấp độ ngoài phạm vi Intern và Junior."
        ) from None


def _profile(body, selection):
    try:
        binary = b64decode(body.cv, validate=True)
    except (Error, ValueError):
        raise InvalidDocument from None
    document = extract(binary, body.format)
    settings = ModelSettings()
    with httpx.Client(trust_env=False) as client:
        return analyze(
            selection,
            body.jd,
            document,
            Router(settings, client),
            Run(settings.mocktrics_runtime_dir),
        )


@router.post("/profiles")
def profile(body: Upload) -> CompetencyProfile:
    selection = target(body)
    if not selection.role or not selection.target_level:
        raise HTTPException(422, "Hãy xác nhận vị trí và cấp độ còn thiếu.")
    if not processing.acquire(blocking=False):
        raise HTTPException(503, "Đang xử lý hồ sơ khác. Vui lòng thử lại.")
    try:
        return _profile(body, selection)
    except InvalidDocument:
        raise HTTPException(
            422,
            "Không đọc được nội dung. Kiểm tra CV PDF/DOCX có văn bản, tối đa 5 MB, 20 trang.",
        ) from None
    except PrivacyUnavailable:
        raise HTTPException(
            503,
            "Chưa thể che thông tin cá nhân bằng NER. Đã dừng trước khi gửi dữ liệu.",
        ) from None
    except InvalidOutput:
        raise HTTPException(
            502, "Kết quả không đúng cấu trúc hoặc thiếu trích dẫn hợp lệ từ JD."
        ) from None
    except (ModelError, ValidationError, OSError):
        raise HTTPException(503, "Dịch vụ phân tích chưa sẵn sàng.") from None
    finally:
        processing.release()


@router.get("/profiles/library")
def read_library(user: User) -> ProfileLibraryView:
    store = ProfileLibraryStore(Runtime().mocktrics_runtime_dir)
    return store.list_all(user.id, time(), _retention_days())


@router.post("/profiles/cvs", status_code=201)
def save_cv(body: SaveCVRequest, user: User) -> SavedCV:
    raw_b64: str | None = None
    if body.format in {"pdf", "docx"}:
        if not body.cv_b64:
            raise HTTPException(422, "Thiếu dữ liệu tệp CV PDF/DOCX.")
        try:
            binary = b64decode(body.cv_b64, validate=True)
            doc = extract(binary, body.format)
        except (Error, ValueError, InvalidDocument):
            raise HTTPException(
                422,
                "Không đọc được nội dung CV. Kiểm tra tệp PDF/DOCX hợp lệ (tối đa 5 MB, 20 trang).",
            ) from None
        content_text = doc.text
        raw_b64 = body.cv_b64
    else:
        if not body.content_text or not body.content_text.strip():
            raise HTTPException(422, "Vui lòng nhập nội dung CV.")
        content_text = body.content_text.strip()

    store = ProfileLibraryStore(Runtime().mocktrics_runtime_dir)
    return store.create_cv(
        user.id,
        title=body.title.strip(),
        filename=body.filename,
        fmt=body.format,
        content_text=content_text,
        raw_b64=raw_b64,
        now=time(),
        retention_days=_retention_days(),
    )


@router.delete("/profiles/cvs/{cv_id}", status_code=204)
def remove_cv(cv_id: str, user: User) -> None:
    store = ProfileLibraryStore(Runtime().mocktrics_runtime_dir)
    if not store.delete_cv(user.id, cv_id, time()):
        raise HTTPException(404, "Không tìm thấy CV.")


@router.post("/profiles/jobs", status_code=201)
def save_job(body: SaveJobRequest, user: User) -> SavedJob:
    now = time()
    store = ProfileLibraryStore(Runtime().mocktrics_runtime_dir)
    match: MatchBreakdown | None = None
    cv_id = body.cv_id
    if body.profile is not None:
        match = compute_match(
            body.jd_text,
            "",
            body.role,
            interviews.knowledge().competencies,
            profile=body.profile,
        )
    elif cv_id:
        found = store.get_cv(user.id, cv_id, now)
        if found is None:
            raise HTTPException(404, "Không tìm thấy CV đã chọn.")
        saved_cv, _ = found
        match = compute_match(
            body.jd_text,
            saved_cv.content_text,
            body.role,
            interviews.knowledge().competencies,
        )
    return store.create_job(
        user.id,
        title=body.title.strip(),
        company=body.company.strip(),
        role=body.role,
        target_level=body.target_level,
        jd_text=body.jd_text.strip(),
        cv_id=cv_id,
        match=match,
        now=now,
        retention_days=_retention_days(),
    )


@router.post("/profiles/jobs/{job_id}/match")
def match_job(job_id: str, body: MatchJobRequest, user: User) -> SavedJob:
    now = time()
    store = ProfileLibraryStore(Runtime().mocktrics_runtime_dir)
    job = store.get_job(user.id, job_id, now)
    if job is None:
        raise HTTPException(404, "Không tìm thấy JD mục tiêu.")
    if body.profile is not None:
        match = compute_match(
            job.jd_text,
            "",
            job.role,
            interviews.knowledge().competencies,
            profile=body.profile,
        )
        updated = store.update_job_match(
            user.id, job_id, cv_id=body.cv_id or job.cv_id, match=match, now=now
        )
    else:
        target_cv_id = body.cv_id or job.cv_id
        if not target_cv_id:
            raise HTTPException(422, "Vui lòng chọn một CV để chấm độ khớp.")
        found = store.get_cv(user.id, target_cv_id, now)
        if found is None:
            raise HTTPException(404, "Không tìm thấy CV đã chọn.")
        saved_cv, _ = found
        match = compute_match(
            job.jd_text,
            saved_cv.content_text,
            job.role,
            interviews.knowledge().competencies,
        )
        updated = store.update_job_match(
            user.id, job_id, cv_id=target_cv_id, match=match, now=now
        )
    if updated is None:
        raise HTTPException(404, "Không tìm thấy JD mục tiêu.")
    return updated


@router.delete("/profiles/jobs/{job_id}", status_code=204)
def remove_job(job_id: str, user: User) -> None:
    store = ProfileLibraryStore(Runtime().mocktrics_runtime_dir)
    if not store.delete_job(user.id, job_id, time()):
        raise HTTPException(404, "Không tìm thấy JD mục tiêu.")


@router.post("/profiles/notes", status_code=201)
def create_note(body: SaveNoteRequest, user: User) -> ProjectNote:
    store = ProfileLibraryStore(Runtime().mocktrics_runtime_dir)
    return store.upsert_note(
        user.id,
        note_id=None,
        title=body.title.strip(),
        tech_stack=[t.strip() for t in body.tech_stack if t.strip()],
        summary=body.summary.strip(),
        highlights=[h.strip() for h in body.highlights if h.strip()],
        now=time(),
        retention_days=_retention_days(),
    )


@router.put("/profiles/notes/{note_id}")
def update_note(note_id: str, body: SaveNoteRequest, user: User) -> ProjectNote:
    store = ProfileLibraryStore(Runtime().mocktrics_runtime_dir)
    return store.upsert_note(
        user.id,
        note_id=note_id,
        title=body.title.strip(),
        tech_stack=[t.strip() for t in body.tech_stack if t.strip()],
        summary=body.summary.strip(),
        highlights=[h.strip() for h in body.highlights if h.strip()],
        now=time(),
        retention_days=_retention_days(),
    )


@router.delete("/profiles/notes/{note_id}", status_code=204)
def remove_note(note_id: str, user: User) -> None:
    store = ProfileLibraryStore(Runtime().mocktrics_runtime_dir)
    if not store.delete_note(user.id, note_id, time()):
        raise HTTPException(404, "Không tìm thấy ghi chú dự án.")
