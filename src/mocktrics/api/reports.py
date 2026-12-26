"""Produce a verified assessment before a recruiter can submit a decision."""

from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import (
    BaseModel,
    ValidationError,
)

from mocktrics.accounts.database import settings
from mocktrics.config import ModelSettings
from mocktrics.core.trace import Run
from mocktrics.council.service import CouncilUnavailable, convene
from mocktrics.integrations.router import ModelError
from mocktrics.interview.engine import expire
from mocktrics.interview.models import InterviewState
from mocktrics.recruitment import service
from mocktrics.recruitment.report import InterviewReport, Source, compose

from . import council, grading, interviews
from .accounts import Input
from .recruitment import Staff

router = APIRouter()


class Method(Input):
    source: Source


class TranscriptEntry(BaseModel):
    turn: int
    prompt: str
    answer: str | None


class Review(BaseModel):
    report: InterviewReport
    transcript: list[TranscriptEntry]


def _review(state: InterviewState, model: str) -> Review:
    try:
        report = compose(state, model)
    except (ValueError, KeyError):
        raise HTTPException(502, "Không xác minh được dẫn chứng.") from None
    return Review(
        report=report,
        transcript=[
            TranscriptEntry(turn=t.turn, prompt=t.prompt, answer=t.answer)
            for t in state.transcript
        ],
    )


def _grade(state: InterviewState, key: UUID, source: Source, directory: Path) -> None:
    try:
        if source == "single":
            state.grading = grading.evaluate(
                state.plan, state.transcript, Run(directory, session_id=key)
            )
        else:
            state.council = convene(
                state.plan, state.transcript, council.make_grader(key, directory)
            )
    except (CouncilUnavailable, LookupError, ValueError, ModelError, PermissionError):
        raise HTTPException(503, "Chưa thể chấm điểm. Vui lòng thử lại.") from None


@router.post("/applications/{key}/report")
def grade(key: UUID, body: Method, user: Staff) -> Review:
    with settings().connect() as db:
        row = service.get_application(db, key)
        session = row["session_id"]
        if not session or row["source"]:
            raise service.Conflict
    # Model inference must never hold a PostgreSQL connection or a row lock.
    with grading.reserve(session), interviews.interview_store() as store:
        state = store.read(session, key, interviews.time())
        expire(state, interviews.time())
        if not state.ended:
            raise service.Conflict
        try:
            model = ModelSettings().flight_model
        except ValidationError:
            model = "unreported"
        if not state.grading and not state.council:
            _grade(state, session, body.source, store.path.parent)
        result = _review(state, model)
        with settings().connect() as db:
            current = service.get_application(db, key)
            if current["source"] or current["session_id"] != session:
                raise service.Conflict
            store.update(session, key, state, interviews.time())
            _publish(db, key, user.id, result.report)
        return result


def _publish(db, key: UUID, actor: UUID, report: InterviewReport) -> None:
    db.execute(
        """UPDATE applications SET source=%s,model_version=%s,recommendation=%s,
                   completed=true WHERE id=%s""",
        (report.source, report.model_version, report.recommend_level, key),
    )
    service.audit(db, actor, key, "awaiting_human_decision")


@router.get("/applications/{key}/report")
def report(key: UUID, user: Staff) -> Review:
    with settings().connect() as db, interviews.interview_store() as store:
        row = service.get_application(db, key)
        if not row["source"]:
            raise service.Conflict
        return _review(
            store.read(row["session_id"], key, interviews.time()), row["model_version"]
        )
