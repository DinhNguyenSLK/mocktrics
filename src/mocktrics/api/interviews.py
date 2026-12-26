"""Authenticated UC-03 session lifecycle and explicit transcript projection."""

import logging
import sqlite3
from collections.abc import Callable
from contextlib import contextmanager
from functools import cache, partial
from pathlib import Path
from time import time
from typing import Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import Field, ValidationError

from mocktrics.config import ModelSettings, Runtime
from mocktrics.core.trace import Run
from mocktrics.integrations.router import Router
from mocktrics.interview.engine import InvalidPlan, answer_turn, expire
from mocktrics.interview.lifecycle import (
    InvalidSection,
    ResumeExpired,
    TurnConflict,
    end,
    pause,
    resume,
    switch_section,
)
from mocktrics.interview.models import InterviewState, Status, Turn, TurnDecision
from mocktrics.interview.store import InterviewStore, MissingInterview
from mocktrics.knowledge import load_public
from mocktrics.knowledge.schemas import Difficulty, Record
from mocktrics.profiling.privacy import PrivacyUnavailable

from .accounts import User

router = APIRouter(prefix="/interviews")


class Control(Record):
    version: int = Field(ge=0)


class SectionSwitch(Record):
    version: int = Field(ge=0)
    section_index: int = Field(ge=0)


class Answer(Record):
    turn: int = Field(ge=1)
    answer: str = Field(max_length=4000)


class SectionStatus(Record):
    index: int
    competency_id: str
    question_count: int
    answered_questions: int
    time_budget_min: int
    remaining_seconds: float
    status: Literal["pending", "active", "completed", "timeout"]


class Session(Record):
    coding_active: bool
    coding_enabled: bool
    coding_completed: bool
    coding_pending: bool
    coding_budget_min: int
    coding_difficulty: Difficulty | None
    interview_round: str = "full_loop"
    max_follow_ups: int = 2
    status: Status
    version: int
    resume_until: float | None
    session_id: str
    consent_at: float
    turn: int | None
    section_index: int | None
    question_id: str | None
    question_text: str | None
    competency_id: str | None
    question_number: int | None
    total_questions: int
    remaining_seconds: float
    section_remaining_seconds: float
    follow_ups: int
    sections: list[SectionStatus]
    decision: TurnDecision
    transcript: list[Turn]


@cache
def knowledge():
    return load_public(Path("data/knowledge"))


def _section_statuses(state: InterviewState, now: float) -> list[SectionStatus]:
    closed = state.status(now) in {"expired", "ended"}
    has_progress = len(state.section_progress) == len(state.plan.sections)
    items: list[SectionStatus] = []
    for idx, section in enumerate(state.plan.sections):
        total = len(section.questions)
        if has_progress:
            progress = state.section_progress[idx]
            if progress.timed_out:
                sec_status: Literal["pending", "active", "completed", "timeout"] = (
                    "timeout"
                )
                answered = progress.question_index
            elif progress.completed:
                sec_status = "completed"
                answered = total
            elif (
                not closed
                and not state.all_oral_completed
                and idx == state.section_index
            ):
                sec_status = "active"
                answered = progress.question_index
            else:
                sec_status = "pending"
                answered = progress.question_index
        elif closed or idx < state.section_index:
            sec_status = "completed"
            answered = total
        elif idx == state.section_index:
            sec_status = "active"
            answered = state.question_index
        else:
            sec_status = "pending"
            answered = 0
        items.append(
            SectionStatus(
                index=idx,
                competency_id=section.competency_id,
                question_count=total,
                answered_questions=min(total, answered),
                time_budget_min=section.time_budget_min,
                remaining_seconds=state.section_remaining(idx, now),
                status=sec_status,
            )
        )
    return items


def _view(key: UUID, state: InterviewState) -> Session:
    now = time()
    status = state.status(now)
    frozen = state.paused_at if state.paused_at is not None else now
    closed = status in {"expired", "ended"}
    oral_open = not closed and not state.all_oral_completed
    total_questions = sum(len(section.questions) for section in state.plan.sections)
    question_number = (
        None
        if not oral_open
        else 1
        + sum(
            len(section.questions)
            for section in state.plan.sections[: state.section_index]
        )
        + state.question_index
    )
    return Session(
        coding_active=state.coding_active and not closed,
        coding_enabled=state.coding_enabled,
        coding_completed=state.coding_completed,
        coding_pending=state.coding_pending and not closed,
        coding_budget_min=state.plan.coding_budget_min,
        coding_difficulty=state.coding_difficulty,
        interview_round=state.interview_round,
        max_follow_ups=state.max_follow_ups,
        status=status,
        version=state.version,
        resume_until=state.resume_until,
        session_id=str(key),
        consent_at=state.consent_at,
        turn=len(state.transcript) + 1
        if status == "active" and not state.coding_active and not state.all_oral_completed
        else None,
        section_index=state.section_index if oral_open else None,
        question_id=state.question.question_id if oral_open else None,
        question_text=state.question.text if oral_open else None,
        competency_id=state.question.competency_id if oral_open else None,
        question_number=question_number,
        total_questions=total_questions,
        remaining_seconds=0 if closed else max(0, state.deadline - frozen),
        section_remaining_seconds=0
        if closed
        else max(0, state.section_deadline - frozen),
        follow_ups=state.follow_ups if oral_open else 0,
        sections=_section_statuses(state, now),
        decision=state.decision,
        transcript=state.transcript,
    )


@contextmanager
def interview_store():
    try:
        yield InterviewStore(Runtime().mocktrics_runtime_dir)
    except MissingInterview:
        raise HTTPException(404, "Không tìm thấy phiên.") from None
    except ResumeExpired:
        logging.getLogger(__name__).warning("Interview resume denied: expired")
        raise HTTPException(410, "Đã hết thời hạn tiếp tục phiên.") from None
    except TurnConflict:
        raise HTTPException(
            409, "Lượt trả lời đã thay đổi hoặc phiên đã kết thúc."
        ) from None
    except InvalidSection:
        raise HTTPException(422, "Năng lực đã chọn không hợp lệ.") from None
    except InvalidPlan:
        raise HTTPException(422, "Kịch bản không hợp lệ.") from None
    except (sqlite3.Error, OSError, PrivacyUnavailable):
        raise HTTPException(503, "Không thể xử lý phiên lúc này.") from None


@router.get("/{key}")
def read(key: UUID, user: User) -> Session:
    with interview_store() as store:
        state = store.read(key, user.id, time())
        if expire(state, time()):
            store.update(key, user.id, state, time())
        return _view(key, state)


def process_answer(key: UUID, state: InterviewState, text: str) -> InterviewState:
    try:
        settings = ModelSettings()
    except ValidationError:
        return answer_turn(state, text, None, time)
    run = Run(settings.mocktrics_runtime_dir, session_id=key)
    with httpx.Client(trust_env=False) as client:
        generate = partial(Router(settings, client).generate, run)
        return answer_turn(state, text, generate, time)


@router.post("/{key}/answers")
def answer(key: UUID, body: Answer, user: User) -> Session:
    with interview_store() as store:
        state = store.read(key, user.id, time())
        if (
            state.coding_active
            or state.all_oral_completed
            or state.status(time()) != "active"
            or body.turn != len(state.transcript) + 1
        ):
            raise TurnConflict
        state = process_answer(key, state, body.answer)
        store.update(key, user.id, state, time())
        return _view(key, state)


def _control(
    key: UUID,
    user: User,
    body: Control,
    change: Callable[[InterviewState, float], None],
) -> Session:
    with interview_store() as store:
        state = store.read(key, user.id, time())
        if state.version != body.version:
            raise TurnConflict
        change(state, time())
        store.update(key, user.id, state, time())
        return _view(key, state)


@router.post("/{key}/section")
def change_section(key: UUID, body: SectionSwitch, user: User) -> Session:
    with interview_store() as store:
        state = store.read(key, user.id, time())
        if state.version != body.version:
            raise TurnConflict
        switch_section(state, body.section_index, time())
        store.update(key, user.id, state, time())
        return _view(key, state)


@router.post("/{key}/pause")
def pause_interview(key: UUID, body: Control, user: User) -> Session:
    return _control(key, user, body, pause)


@router.post("/{key}/resume")
def resume_interview(key: UUID, body: Control, user: User) -> Session:
    return _control(key, user, body, resume)


@router.post("/{key}/end")
def end_interview(key: UUID, body: Control, user: User) -> Session:
    return _control(key, user, body, end)


@router.delete("/{key}", status_code=204)
def delete_interview(key: UUID, user: User) -> None:
    with interview_store() as store:
        store.delete(key, user.id, time())
