"""Shared staff workspace and a separate, capability-scoped candidate view."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import (
    AwareDatetime,
    BaseModel,
    EmailStr,
    FutureDatetime,
    PositiveInt,
    StrictBool,
)

from mocktrics.accounts.database import settings
from mocktrics.interview.engine import InvalidPlan, validate_plan
from mocktrics.knowledge.schemas import Level, Role, Text
from mocktrics.planning import ManualRequest
from mocktrics.recruitment import service
from mocktrics.recruitment.report import Decision, compose

from . import interviews, plans
from .accounts import Account, Input, Name, Token, User

router = APIRouter()


def require_recruitment_access(user: User) -> Account:
    if user.role not in service.RECRUITMENT_ROLES:
        raise HTTPException(403, "Bạn không có quyền truy cập hồ sơ.")
    return user


Staff = Annotated[Account, Depends(require_recruitment_access)]


class Posting(Input):
    title: Name
    description: Text
    role: Role
    level: Level
    duration_min: PositiveInt


class Job(Posting):
    id: UUID
    is_open: bool


class Availability(Input):
    is_open: StrictBool


class Candidate(Input):
    name: Name
    email: EmailStr


class Application(Candidate):
    id: UUID
    job_id: UUID
    expires_at: datetime | None
    decision: Decision | None
    status: str


class Event(BaseModel):
    target: UUID
    occurred_at: datetime
    actor: UUID | None
    event: str
    decision: Decision | None
    note: str | None
    disagreed: bool | None


class Overview(BaseModel):
    pending: int
    more: bool
    jobs: list[Job]
    applications: list[Application]
    events: list[Event]


class Invitation(Input):
    expires_at: Annotated[AwareDatetime, FutureDatetime]


class Choice(Input):
    decision: Decision
    note: Text


@router.get("/recruitment")
def overview(
    user: Staff, job_id: UUID | None = None, page: PositiveInt = 1, search: str = ""
) -> Overview:
    with settings().connect() as db:
        return Overview(
            **service.overview(
                db, job_id, page, search, settings().recruitment_page_size
            )
        )


@router.post("/jobs", status_code=201)
def post_job(body: Posting, user: Staff) -> UUID:
    request = ManualRequest(
        role=body.role, target_level=body.level, duration_min=body.duration_min
    )
    plan = plans.create_plan(request)
    try:
        validate_plan(plan, interviews.knowledge().questions)
    except InvalidPlan:
        raise HTTPException(422, "Không đủ thời gian cho kịch bản phỏng vấn.") from None
    with settings().connect() as db:
        return service.create_job(
            db, user.id, {**body.model_dump(), "plan": plan.model_dump_json()}
        )


@router.patch("/jobs/{key}", status_code=204)
def toggle(key: UUID, body: Availability, user: Staff) -> None:
    with settings().connect() as db:
        service.toggle_job(db, user.id, key, body.is_open)


@router.post("/jobs/{key}/applications", status_code=201)
def register(key: UUID, body: Candidate, user: Staff) -> UUID:
    with settings().connect() as db:
        return service.apply(db, user.id, key, body.name, body.email)


@router.post("/applications/{key}/invitation")
def invite(key: UUID, body: Invitation, user: Staff) -> str:
    with settings().connect() as db:
        token = service.invite(db, user.id, key, body.expires_at)
        return f"{settings().web_origin}/assessment#{token}"


@router.post("/applications/{key}/decision", status_code=204)
def decide(key: UUID, body: Choice, token: Token = None) -> None:
    def verify(session: UUID, level: str) -> None:
        with interviews.interview_store() as store:
            state = store.read(session, key, interviews.time())
            try:
                current = compose(state, "verification")
            except (ValueError, KeyError):
                raise service.Conflict from None
            if current.recommend_level != level:
                raise service.Conflict

    with settings().connect() as db:
        allowed = service.decide(db, token or "", key, body.decision, body.note, verify)
    # Commit the denial audit before translating the outcome to HTTP.
    if not allowed:
        raise HTTPException(403, "Cần đăng nhập bằng tài khoản Admin hoặc Recruiter.")
