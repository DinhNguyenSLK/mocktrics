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
from pydantic import BaseModel, Field, ValidationError

from mocktrics.config import ModelSettings, Runtime
from mocktrics.core.trace import Run
from mocktrics.integrations.router import InvalidOutput, ModelError, Router
from mocktrics.knowledge.schemas import Level, Role
from mocktrics.profiling.analysis import analyze, analyze_prepared
from mocktrics.profiling.documents import MAX_BYTES, Document, InvalidDocument, extract
from mocktrics.profiling.inference import TargetInference, infer_target
from mocktrics.profiling.library import (
    JobFormat,
    ProfileLibraryStore,
    ProfileLibraryView,
    SavedCV,
    SavedJob,
)
from mocktrics.profiling.models import CompetencyProfile
from mocktrics.profiling.privacy import PrivacyUnavailable, filter_instructions
from mocktrics.profiling.roles import RolePolicy, RoleRule, RoleStore
from mocktrics.profiling.staging import PreparedRecord, StagingStore
from mocktrics.profiling.target import InvalidJob, Target, job_content
from mocktrics.profiling.workflow import PrepareOutcome, run_prepare_graph

from . import interviews
from .accounts import Input, User

router = APIRouter()
processing = Lock()
MAX_JD_CHARS = 20000
MAX_CV_CHARS = 50000
MAX_B64_CHARS = 4 * ((MAX_BYTES + 2) // 3)


class InferTargetRequest(Input):
    jd: str | None = Field(
        default=None, min_length=1, max_length=MAX_JD_CHARS, pattern=r"\S"
    )
    job_id: str | None = Field(default=None, min_length=1, max_length=64)


class PrepareRequest(Input):
    jd: str | None = Field(
        default=None, min_length=1, max_length=MAX_JD_CHARS, pattern=r"\S"
    )
    job_id: str | None = Field(default=None, min_length=1, max_length=64)
    format: Literal["pdf", "docx"] | None = None
    cv: str | None = Field(default=None, min_length=1, max_length=MAX_B64_CHARS)
    cv_id: str | None = Field(default=None, min_length=1, max_length=64)


class PreparedProfile(BaseModel):
    prepare_id: str | None = None
    target: TargetInference
    redacted_cv_text: str | None = None
    redacted_fields: list[str] = Field(default_factory=list)
    cv_injection_detected: bool = False
    cv_char_count: int = 0
    cv_error: str | None = None


class UpdatePreparedCVRequest(Input):
    redacted_cv: str = Field(min_length=1, max_length=MAX_CV_CHARS, pattern=r"\S")


class UpdatedPreparedCV(BaseModel):
    prepare_id: str
    redacted_cv_text: str
    redacted_fields: list[str]
    cv_injection_detected: bool
    cv_char_count: int


class Upload(Target):
    prepare_id: str | None = Field(default=None, min_length=1, max_length=64)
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


def _staging() -> StagingStore:
    return StagingStore(Runtime().mocktrics_runtime_dir)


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


def _resolve_jd(
    body: Upload | InferTargetRequest | PrepareRequest, user: User, now: float
) -> str:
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


def _resolve_cv_bytes(
    body: Upload | PrepareRequest, user: User, now: float
) -> tuple[bytes, Literal["pdf", "docx"]]:
    if body.cv is not None:
        if body.format is None:
            raise InvalidDocument
        return _decode_b64(body.cv), body.format
    if body.cv_id:
        owner = _user_id(user)
        if owner is None:
            raise HTTPException(404, "Không tìm thấy tệp CV đã lưu.")
        stored = _store().read_cv_file(owner, body.cv_id, now)
        if stored is None or stored.fmt not in {"pdf", "docx"}:
            raise HTTPException(404, "Không tìm thấy tệp CV đã lưu.")
        return stored.content, stored.fmt  # type: ignore[return-value]
    raise HTTPException(422, "Vui lòng tải lên hoặc chọn tệp CV.")


def _resolve_cv(body: Upload, user: User, now: float) -> Document:
    content, fmt = _resolve_cv_bytes(body, user, now)
    return extract(content, fmt)


def _infer(jd: str, policy: RolePolicy) -> TargetInference:
    settings = ModelSettings()
    with httpx.Client(trust_env=False) as client:
        return infer_target(
            jd,
            policy,
            Router(settings, client),
            Run(settings.mocktrics_runtime_dir),
        )


@router.post("/profiles/infer")
def infer_profile_target(body: InferTargetRequest, user: User) -> TargetInference:
    policy = RoleStore(Runtime().mocktrics_runtime_dir).read()
    if not policy.active():
        raise HTTPException(422, "Hiện chưa có vị trí nào được mở để phân tích.")
    now = time()
    jd = _resolve_jd(body, user, now)
    if not processing.acquire(blocking=False):
        raise HTTPException(503, "Đang xử lý hồ sơ khác. Vui lòng thử lại.")
    try:
        job_content(jd)
        return _infer(jd, policy)
    except InvalidJob:
        raise HTTPException(
            422,
            "JD không hợp lệ hoặc không có nội dung công việc. Vui lòng kiểm tra lại JD.",
        ) from None
    except InvalidOutput:
        raise HTTPException(
            502, "Không thể nhận diện vị trí và cấp độ từ JD. Vui lòng thử lại."
        ) from None
    except (ModelError, ValidationError, OSError):
        raise HTTPException(503, "Dịch vụ phân tích chưa sẵn sàng.") from None
    finally:
        processing.release()


def _prepare(
    jd: str, cv_bytes: bytes, cv_format: Literal["pdf", "docx"], policy: RolePolicy
) -> PrepareOutcome:
    settings = ModelSettings()
    with httpx.Client(trust_env=False) as client:
        return run_prepare_graph(
            jd,
            cv_bytes,
            cv_format,
            policy,
            Router(settings, client),
            Run(settings.mocktrics_runtime_dir),
        )


@router.post("/profiles/prepare")
def prepare_profile(body: PrepareRequest, user: User) -> PreparedProfile:
    policy = RoleStore(Runtime().mocktrics_runtime_dir).read()
    if not policy.active():
        raise HTTPException(422, "Hiện chưa có vị trí nào được mở để phân tích.")
    now = time()
    jd = _resolve_jd(body, user, now)
    try:
        cv_bytes, cv_format = _resolve_cv_bytes(body, user, now)
    except InvalidDocument:
        raise HTTPException(
            422,
            "Không đọc được nội dung. Kiểm tra CV PDF/DOCX có văn bản, tối đa 5 MB, 20 trang.",
        ) from None

    if not processing.acquire(blocking=False):
        raise HTTPException(503, "Đang xử lý hồ sơ khác. Vui lòng thử lại.")
    try:
        outcome = _prepare(jd, cv_bytes, cv_format, policy)
    except InvalidJob:
        raise HTTPException(
            422,
            "JD không hợp lệ hoặc không có nội dung công việc. Vui lòng kiểm tra lại JD.",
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
            502, "Không thể nhận diện vị trí và cấp độ từ JD. Vui lòng thử lại."
        ) from None
    except (ModelError, ValidationError, OSError):
        raise HTTPException(503, "Dịch vụ phân tích chưa sẵn sàng.") from None
    finally:
        processing.release()

    prepare_id: str | None = None
    if outcome.target.role_supported and outcome.redacted_cv is not None:
        owner = _user_id(user)
        if owner is None:
            raise HTTPException(401, "Cần đăng nhập tài khoản ứng viên.")
        record = _staging().save(
            owner,
            cleaned_jd=outcome.cleaned_jd,
            jd_injection=outcome.jd_injection,
            redacted_cv=outcome.redacted_cv,
            redacted_fields=outcome.redacted_fields,
            cv_injection=outcome.cv_injection,
            now=now,
        )
        prepare_id = record.prepare_id

    return PreparedProfile(
        prepare_id=prepare_id,
        target=outcome.target,
        redacted_cv_text=outcome.redacted_cv,
        redacted_fields=list(outcome.redacted_fields),
        cv_injection_detected=outcome.cv_injection,
        cv_char_count=len(outcome.redacted_cv or ""),
        cv_error=outcome.cv_error,
    )


@router.patch("/profiles/prepare/{prepare_id}")
def update_prepared_cv(
    prepare_id: str, body: UpdatePreparedCVRequest, user: User
) -> UpdatedPreparedCV:
    owner = _user_id(user)
    if owner is None:
        raise HTTPException(
            404,
            "Phiên chuẩn bị hồ sơ đã hết hạn hoặc không tồn tại. Vui lòng tải lại CV và JD.",
        )
    filtered, suspicious = filter_instructions(body.redacted_cv)
    cleaned = filtered.strip()
    if not cleaned:
        raise HTTPException(
            422,
            "Nội dung CV sau chỉnh sửa không hợp lệ hoặc bị trống.",
        )
    updated = _staging().update_cv(
        owner,
        prepare_id,
        redacted_cv=cleaned,
        cv_injection=suspicious,
        now=time(),
    )
    if updated is None:
        raise HTTPException(
            404,
            "Phiên chuẩn bị hồ sơ đã hết hạn hoặc không tồn tại. Vui lòng tải lại CV và JD.",
        )
    return UpdatedPreparedCV(
        prepare_id=updated.prepare_id,
        redacted_cv_text=updated.redacted_cv,
        redacted_fields=list(updated.redacted_fields),
        cv_injection_detected=updated.cv_injection,
        cv_char_count=len(updated.redacted_cv),
    )


@router.delete("/profiles/prepare/{prepare_id}", status_code=204)
def discard_prepared_profile(prepare_id: str, user: User) -> None:
    owner = _user_id(user)
    if owner is not None:
        _staging().delete(owner, prepare_id, time())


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


def _profile_prepared(
    record: PreparedRecord, selection: Target
) -> CompetencyProfile:
    settings = ModelSettings()
    with httpx.Client(trust_env=False) as client:
        return analyze_prepared(
            selection,
            record,
            Router(settings, client),
            Run(settings.mocktrics_runtime_dir),
        )


@router.post("/profiles")
def profile(body: Upload, user: User) -> CompetencyProfile:
    if body.role not in available_roles():
        raise HTTPException(422, "Vị trí đã chọn không còn được hỗ trợ.")
    selection = Target(role=body.role, target_level=body.target_level)
    now = time()

    if body.prepare_id:
        owner = _user_id(user)
        if owner is None:
            raise HTTPException(
                404,
                "Phiên chuẩn bị hồ sơ đã hết hạn hoặc không tồn tại. Vui lòng tải lại CV và JD.",
            )
        record = _staging().get(owner, body.prepare_id, now)
        if record is None:
            raise HTTPException(
                404,
                "Phiên chuẩn bị hồ sơ đã hết hạn hoặc không tồn tại. Vui lòng tải lại CV và JD.",
            )
        if not processing.acquire(blocking=False):
            raise HTTPException(503, "Đang xử lý hồ sơ khác. Vui lòng thử lại.")
        try:
            result = _profile_prepared(record, selection)
        except InvalidJob:
            raise HTTPException(
                422,
                "JD không có yêu cầu công việc phù hợp với vị trí đã chọn. Vui lòng kiểm tra lại JD.",
            ) from None
        except InvalidOutput:
            raise HTTPException(
                502, "Kết quả không đúng cấu trúc hoặc thiếu trích dẫn hợp lệ từ JD."
            ) from None
        except (ModelError, ValidationError, OSError):
            raise HTTPException(503, "Dịch vụ phân tích chưa sẵn sàng.") from None
        finally:
            processing.release()
        _staging().delete(owner, body.prepare_id, time())
        return result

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
