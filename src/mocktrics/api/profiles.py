"""UC-01 profiling and owner-scoped candidate CV and JD file vault."""

from base64 import b64decode
from binascii import Error
from threading import Lock
from time import time
from typing import Literal
from unicodedata import normalize
from urllib.parse import quote
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import Field, ValidationError

from mocktrics.config import ModelSettings, Runtime
from mocktrics.core.trace import Run
from mocktrics.integrations.router import InvalidOutput, ModelError, Router
from mocktrics.knowledge.schemas import Level, Role
from mocktrics.profiling.analysis import analyze
from mocktrics.profiling.documents import MAX_BYTES, Document, InvalidDocument, extract
from mocktrics.profiling.library import (
    JobFormat,
    ProfileLibraryStore,
    ProfileLibraryView,
    SavedCV,
    SavedJob,
)
from mocktrics.profiling.models import CompetencyProfile
from mocktrics.profiling.privacy import PrivacyUnavailable
from mocktrics.profiling.roles import RoleRule, RoleStore
from mocktrics.profiling.target import InvalidJob, Target, job_content

from . import interviews
from .accounts import Input, User

router = APIRouter()
processing = Lock()
MAX_JD_CHARS = 20000
MAX_B64_CHARS = 4 * ((MAX_BYTES + 2) // 3)


class Upload(Target):
    jd: str | None = Field(
        default=None, min_length=1, max_length=MAX_JD_CHARS, pattern=r"\S"
    )
    job_id: str | None = Field(default=None, min_length=1, max_length=64)
    format: Literal["pdf", "docx"] | None = None
    cv: str | None = Field(default=None, min_length=1, max_length=MAX_B64_CHARS)
    cv_id: str | None = Field(default=None, min_length=1, max_length=64)


class SaveCVRequest(Input):
    title: str = Field(min_length=1, max_length=160, pattern=r"\S")
    filename: str | None = Field(default=None, max_length=200)
    format: Literal["pdf"] = "pdf"
    cv_b64: str = Field(min_length=1, max_length=MAX_B64_CHARS)


class SaveJobRequest(Input):
    title: str = Field(min_length=1, max_length=160, pattern=r"\S")
    company: str = Field(default="", max_length=120)
    role: Role
    target_level: Level
    format: JobFormat = "txt"
    filename: str | None = Field(default=None, max_length=200)
    jd_text: str | None = Field(default=None, max_length=MAX_JD_CHARS)
    file_b64: str | None = Field(default=None, max_length=MAX_B64_CHARS)


def _retention_days() -> int:
    return interviews.knowledge().data_retention.interviews.retention_days


def _store() -> ProfileLibraryStore:
    return ProfileLibraryStore(Runtime().mocktrics_runtime_dir)


def _decode_b64(encoded: str) -> bytes:
    try:
        return b64decode(encoded, validate=True)
    except (Error, ValueError):
        raise InvalidDocument from None


def _inline_disposition(filename: str) -> str:
    ascii_name = (
        normalize("NFKD", filename)
        .encode("ascii", "ignore")
        .decode("ascii")
        .replace('"', "")
        .replace("\\", "")
        .strip()
        or "document"
    )
    return f"inline; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


def _user_id(user: User) -> UUID | None:
    return getattr(user, "id", None)


@router.get("/profiles/roles")
def available_roles() -> dict[Role, RoleRule]:
    return RoleStore(Runtime().mocktrics_runtime_dir).read().active()


def _resolve_jd(body: Upload, user: User, now: float) -> str:
    if body.jd is not None:
        return body.jd
    if body.job_id:
        owner = _user_id(user)
        if owner is None:
            raise HTTPException(404, "Không tìm thấy tệp JD đã lưu.")
        saved = _store().get_job(owner, body.job_id, now)
        if saved is None:
            raise HTTPException(404, "Không tìm thấy tệp JD đã lưu.")
        return saved.jd_text
    raise HTTPException(422, "Vui lòng nhập hoặc chọn mô tả công việc (JD).")


def _resolve_cv(body: Upload, user: User, now: float) -> Document:
    if body.cv is not None:
        if body.format is None:
            raise InvalidDocument
        return extract(_decode_b64(body.cv), body.format)
    if body.cv_id:
        owner = _user_id(user)
        if owner is None:
            raise HTTPException(404, "Không tìm thấy tệp CV đã lưu.")
        stored = _store().read_cv_file(owner, body.cv_id, now)
        if stored is None or stored.fmt not in {"pdf", "docx"}:
            raise HTTPException(404, "Không tìm thấy tệp CV đã lưu.")
        return extract(stored.content, stored.fmt)
    raise HTTPException(422, "Vui lòng tải lên hoặc chọn tệp CV.")


def _profile(jd: str, document: Document, selection: Target) -> CompetencyProfile:
    settings = ModelSettings()
    with httpx.Client(trust_env=False) as client:
        return analyze(
            selection,
            jd,
            document,
            Router(settings, client),
            Run(settings.mocktrics_runtime_dir),
        )


@router.post("/profiles")
def profile(body: Upload, user: User) -> CompetencyProfile:
    if body.role not in available_roles():
        raise HTTPException(422, "Vị trí đã chọn không còn được hỗ trợ.")
    selection = Target(role=body.role, target_level=body.target_level)
    now = time()
    jd = _resolve_jd(body, user, now)
    if not processing.acquire(blocking=False):
        raise HTTPException(503, "Đang xử lý hồ sơ khác. Vui lòng thử lại.")
    try:
        job_content(jd)
        document = _resolve_cv(body, user, now)
        return _profile(jd, document, selection)
    except InvalidJob:
        raise HTTPException(
            422,
            "JD không có yêu cầu công việc phù hợp với vị trí đã chọn. Vui lòng kiểm tra lại JD.",
        ) from None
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
    return _store().list_all(user.id, time(), _retention_days())


@router.post("/profiles/cvs", status_code=201)
def save_cv(body: SaveCVRequest, user: User) -> SavedCV:
    try:
        binary = _decode_b64(body.cv_b64)
        doc = extract(binary, "pdf")
    except InvalidDocument:
        raise HTTPException(
            422,
            "Không đọc được tệp PDF. Kiểm tra CV dạng PDF có văn bản, tối đa 5 MB, 20 trang.",
        ) from None

    return _store().create_cv(
        user.id,
        title=body.title.strip(),
        filename=body.filename,
        content_text=doc.text,
        file_bytes=binary,
        now=time(),
        retention_days=_retention_days(),
    )


@router.get("/profiles/cvs/{cv_id}/file")
def read_cv_file(cv_id: str, user: User) -> Response:
    stored = _store().read_cv_file(user.id, cv_id, time())
    if stored is None:
        raise HTTPException(404, "Không tìm thấy tệp CV.")
    return Response(
        content=stored.content,
        media_type=stored.media_type,
        headers={"Content-Disposition": _inline_disposition(stored.filename)},
    )


@router.delete("/profiles/cvs/{cv_id}", status_code=204)
def remove_cv(cv_id: str, user: User) -> None:
    if not _store().delete_cv(user.id, cv_id, time()):
        raise HTTPException(404, "Không tìm thấy tệp CV.")


@router.post("/profiles/jobs", status_code=201)
def save_job(body: SaveJobRequest, user: User) -> SavedJob:
    if body.format == "pdf":
        if not body.file_b64:
            raise HTTPException(422, "Vui lòng chọn tệp JD dạng PDF.")
        try:
            binary = _decode_b64(body.file_b64)
            doc = extract(binary, "pdf")
        except InvalidDocument:
            raise HTTPException(
                422,
                "Không đọc được tệp JD PDF. Kiểm tra PDF có văn bản, tối đa 5 MB, 20 trang.",
            ) from None
        jd_text = doc.text.strip()
        if not jd_text or len(jd_text) > MAX_JD_CHARS:
            raise HTTPException(
                422,
                f"Nội dung JD trích xuất phải từ 1 đến {MAX_JD_CHARS:,} ký tự.",
            )
        file_bytes = binary
    else:
        if body.file_b64:
            try:
                binary = _decode_b64(body.file_b64)
            except InvalidDocument:
                raise HTTPException(422, "Tệp JD TXT không hợp lệ.") from None
            if not 0 < len(binary) <= MAX_BYTES:
                raise HTTPException(422, "Tệp JD TXT vượt giới hạn 5 MB.")
            try:
                jd_text = binary.decode("utf-8-sig").strip()
            except UnicodeDecodeError:
                raise HTTPException(
                    422, "Tệp JD TXT phải dùng mã hóa văn bản UTF-8."
                ) from None
        else:
            jd_text = (body.jd_text or "").strip()
        if not jd_text or len(jd_text) > MAX_JD_CHARS:
            raise HTTPException(
                422,
                f"Vui lòng nhập nội dung JD (tối đa {MAX_JD_CHARS:,} ký tự).",
            )
        file_bytes = jd_text.encode("utf-8")

    return _store().create_job(
        user.id,
        title=body.title.strip(),
        company=body.company.strip(),
        role=body.role,
        target_level=body.target_level,
        filename=body.filename,
        fmt=body.format,
        jd_text=jd_text,
        file_bytes=file_bytes,
        now=time(),
        retention_days=_retention_days(),
    )


@router.get("/profiles/jobs/{job_id}/file")
def read_job_file(job_id: str, user: User) -> Response:
    stored = _store().read_job_file(user.id, job_id, time())
    if stored is None:
        raise HTTPException(404, "Không tìm thấy tệp JD.")
    return Response(
        content=stored.content,
        media_type=stored.media_type,
        headers={"Content-Disposition": _inline_disposition(stored.filename)},
    )


@router.delete("/profiles/jobs/{job_id}", status_code=204)
def remove_job(job_id: str, user: User) -> None:
    if not _store().delete_job(user.id, job_id, time()):
        raise HTTPException(404, "Không tìm thấy tệp JD.")
