"""Authenticated, public-only interview bank. Never serialize grading payloads."""

from functools import lru_cache
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from mocktrics.knowledge import load_public
from mocktrics.knowledge.schemas import Question
from mocktrics.retrieval.encoder import Jina
from mocktrics.retrieval.postgres import Database
from mocktrics.retrieval.search import Search, search

from .accounts import require_user

router = APIRouter(dependencies=[Depends(require_user)])


class Catalog(BaseModel):
    competencies: dict[str, str]
    questions: list[Question]


@lru_cache
def catalog() -> Catalog:
    data = load_public(Path("data/knowledge"))
    return Catalog(
        competencies={key: item.name_vi for key, item in data.competencies.items()},
        questions=list(data.questions.values()),
    )


@router.get("/questions")
def bank() -> Catalog:
    return catalog()


class SemanticRequest(Search):
    query: str = Field(min_length=1, max_length=500, pattern=r"\S")
    limit: int = Field(default=5, ge=1, le=20)


encoder = Jina()
encoding = Lock()


@router.post("/questions/search")
def semantic(body: SemanticRequest) -> list[str]:
    if not encoding.acquire(blocking=False):
        raise HTTPException(503, "Bộ tìm kiếm đang bận. Vui lòng thử lại.")
    try:
        matches = search(Database(), encoder, body)
        return [item.key for item in matches]
    except (ValueError, RuntimeError, ImportError, OSError):
        raise HTTPException(
            503, "Chưa thể tìm kiếm ngữ nghĩa. Hãy thử tìm theo từ khóa."
        ) from None
    finally:
        encoding.release()
