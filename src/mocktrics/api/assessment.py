"""Candidate-only invitation exchange and redacted assessment screens."""

from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import (
    BaseModel,
    Field,
    StrictBool,
)

from mocktrics.accounts.auth import digest
from mocktrics.accounts.database import settings
from mocktrics.interview.engine import expire, start
from mocktrics.interview.models import InterviewState
from mocktrics.planning import InterviewPlan
from mocktrics.recruitment import service

from . import interviews
from .accounts import Input

router = APIRouter()


class Access(Input):
    token: str = Field(min_length=32, repr=False)


class Consent(Access):
    consent: StrictBool
    session_token: str = Field(min_length=32, repr=False)


class Submission(Access, interviews.Answer):
    pass


class Screen(BaseModel):
    title: str
    duration_min: int
    status: Literal["invited", "active", "ended"]
    prompt: str | None = None
    turn: int | None = None
    deadline: float | None = None


def screen(row: dict, state: InterviewState | None = None) -> Screen:
    base = {"title": row["title"], "duration_min": row["duration_min"]}
    if state is None:
        return Screen(**base, status="invited")
    if state.ended:
        return Screen(**base, status="ended")
    return Screen(
        **base,
        status="active",
        prompt=state.decision.utterance,
        turn=len(state.transcript) + 1,
        deadline=state.deadline,
    )


@router.post("/assessment/start")
def begin(body: Consent) -> Screen:
    if not body.consent or body.session_token == body.token:
        raise HTTPException(403, "Cần xác nhận đồng ý trước khi bắt đầu.")
    with settings().connect() as db, interviews.interview_store() as store:
        row = service.lookup(db, body.token)
        if row["session_id"]:
            raise service.Conflict
        bank = interviews.knowledge()
        state = start(
            InterviewPlan.model_validate(row["plan"]), bank.questions, interviews.time()
        )
        key = uuid4()
        db.execute(
            """UPDATE applications SET invitation=%s, session_id=%s, deadline=to_timestamp(%s)
                      WHERE id=%s""",
            (digest(body.session_token), key, state.deadline, row["id"]),
        )
        store.create(
            key, row["id"], state, bank.data_retention.interviews.retention_days
        )
        service.audit(db, None, row["id"], "started")
        return screen(row, state)


def _session(body: Access | Submission) -> Screen:
    with settings().connect() as db:
        row = service.lookup(db, body.token)
        key = row["session_id"]
        if not key:
            if isinstance(body, Submission):
                raise service.Conflict
            return screen(row)
    with interviews.interview_store() as store:
        state = store.read(key, row["id"], interviews.time())
        changed = expire(state, interviews.time())
        if isinstance(body, Submission) and not changed:
            if state.ended or body.turn != len(state.transcript) + 1:
                raise service.Conflict
            state = interviews.process_answer(key, state, body.answer)
            changed = True
        if changed:
            store.update(key, row["id"], state, interviews.time())
        if state.ended:
            with settings().connect() as db:
                updated = db.execute(
                    "UPDATE applications SET completed=true WHERE id=%s AND NOT completed",
                    (row["id"],),
                )
                if updated.rowcount:
                    service.audit(db, None, row["id"], "completed")
        return screen(row, state)


@router.post("/assessment")
def read(body: Access) -> Screen:
    return _session(body)


@router.post("/assessment/answers")
def answer(body: Submission) -> Screen:
    return _session(body)
