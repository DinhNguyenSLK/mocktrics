"""Stateless, authenticated UC-01 endpoints."""

from base64 import b64decode
from binascii import Error
from threading import Lock
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, ValidationError

from mocktrics.config import ModelSettings
from mocktrics.core.trace import Run
from mocktrics.integrations.router import InvalidOutput, ModelError, Router
from mocktrics.profiling.analysis import analyze
from mocktrics.profiling.documents import MAX_BYTES, InvalidDocument, extract
from mocktrics.profiling.models import CompetencyProfile
from mocktrics.profiling.privacy import PrivacyUnavailable
from mocktrics.profiling.target import Target, UnsupportedTarget, resolve

from .accounts import require_user

router = APIRouter(dependencies=[Depends(require_user)])
processing = Lock()


class Job(Target):
    jd: str = Field(min_length=1, max_length=20000, pattern=r"\S")


class Upload(Job):
    format: Literal["pdf", "docx"]
    cv: str = Field(min_length=1, max_length=4 * ((MAX_BYTES + 2) // 3))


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
