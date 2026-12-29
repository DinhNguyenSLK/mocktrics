"""Authenticated UC-03 live chatbot session lifecycle and explicit transcript projection."""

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
import psycopg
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
)
from mocktrics.interview.models import (
    ChatMessage,
    InterviewState,
    Phase,
    Status,
    Turn,
    TurnDecision,
)
from mocktrics.interview.store import InterviewStore, MissingInterview
from mocktrics.knowledge import editions, load_public
from mocktrics.knowledge.schemas import Difficulty, Question, Record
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
    phase: Phase = "interview"
    coding_active: bool
    coding_enabled: bool
    coding_completed: bool
    coding_pending: bool
    coding_budget_min: int
    coding_difficulty: Difficulty | None
    coding_explain_index: int | None = None
    coding_explain_prompt: str | None = None
    can_skip: bool = False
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
    chat: list[ChatMessage] = Field(default_factory=list)
    decision: TurnDecision
    transcript: list[Turn]


@cache
def knowledge():
    return load_public(Path("data/knowledge"))


def recovery_bank(state: InterviewState) -> dict[str, Question]:
    """Load the approved public question bank pinned to this session's revision."""
    if state.bank_revision is not None:
        try:
            items = editions.public_revision(state.bank_revision)
            return {q.question_id: q for q in items}
        except (psycopg.Error, LookupError, ValueError, OSError, ValidationError):
            pass
    return knowledge().questions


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
                and state.phase == "interview"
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


def _legacy_chat(state: InterviewState) -> list[ChatMessage]:
    """Synthesize a chat stream for legacy SQLite snapshots created before chat persistence."""
    items: list[ChatMessage] = []
    if state.transcript:
        first_prompt = state.transcript[0].prompt
        items.append(
            ChatMessage(
                id="legacy-0",
                role="assistant",
                kind="question",
                text=first_prompt,
                at=state.consent_at,
            )
        )
        for idx, turn in enumerate(state.transcript, 1):
            if turn.answer:
                items.append(
                    ChatMessage(
                        id=f"legacy-u-{idx}",
                        role="user",
                        kind="answer",
                        text=turn.answer,
                        at=turn.at,
                    )
                )
            kind = (
                turn.decision.action
                if turn.decision.action in {"follow_up", "clarify", "end"}
                else "question"
            )
            items.append(
                ChatMessage(
                    id=f"legacy-a-{idx}",
                    role="assistant",
                    kind=kind,  # type: ignore[arg-type]
                    text=turn.decision.utterance,
                    at=turn.at,
                    referenced_answer_span=turn.decision.referenced_answer_span,
                )
            )
    else:
        items.append(
            ChatMessage(
                id="legacy-start",
                role="assistant",
                kind="greeting" if state.phase == "intro" else "question",
                text=state.decision.utterance,
                at=state.consent_at,
            )
        )
    return items


def _view(key: UUID, state: InterviewState) -> Session:
    now = time()
    status = state.status(now)
    frozen = state.paused_at if state.paused_at is not None else now
    closed = status in {"expired", "ended"}
    chat_messages = state.chat if state.chat else _legacy_chat(state)

    explain_index: int | None = None
    explain_prompt: str | None = None
    if (
        not closed
        and state.coding_active
        and state.coding is not None
        and state.coding.submission is not None
        and state.coding.pending is not None
    ):
        explain_index = (
            state.coding.submission.questions.index(state.coding.pending) + 1
        )
        explain_prompt = state.coding.pending.prompt

    can_answer_chat = (
        status == "active"
        and not state.coding_active
        and state.phase in {"intro", "interview", "wrap_up_offer"}
    )
    can_skip = (
        status == "active"
        and state.phase == "interview"
        and not state.coding_active
        and not state.all_oral_completed
    )

    total_questions = (
        sum(len(section.questions) for section in state.plan.sections) if closed else 0
    )

    # During live sessions, hide question roadmap, counts, and section navigation
    # so the candidate interacts purely with the live interviewer chatbot.
    return Session(
        phase="ended" if closed else state.phase,
        coding_active=state.coding_active and not closed,
        coding_enabled=state.coding_enabled,
        coding_completed=state.coding_completed,
        coding_pending=state.coding_pending and not closed,
        coding_budget_min=state.plan.coding_budget_min,
        coding_difficulty=state.coding_difficulty,
        coding_explain_index=explain_index,
        coding_explain_prompt=explain_prompt,
        can_skip=can_skip,
        interview_round=state.interview_round,
        max_follow_ups=state.max_follow_ups,
        status=status,
        version=state.version,
        resume_until=state.resume_until,
        session_id=str(key),
        consent_at=state.consent_at,
        turn=state.next_input_turn() if can_answer_chat else None,
        section_index=None,
        question_id=None,
        question_text=None,
        competency_id=None,
        question_number=None,
        total_questions=total_questions,
        remaining_seconds=0 if closed else max(0, state.deadline - frozen),
        section_remaining_seconds=0
        if closed
        else max(0, state.section_deadline - frozen),
        follow_ups=state.follow_ups if (not closed and state.phase == "interview") else 0,
        sections=_section_statuses(state, now) if closed else [],
        chat=chat_messages,
        decision=state.decision,
        transcript=state.transcript if closed else [],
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
        if expire(state, time(), recovery_bank=lambda: recovery_bank(state)):
            store.update(key, user.id, state, time())
        return _view(key, state)


def process_answer(key: UUID, state: InterviewState, text: str) -> InterviewState:
    bank_loader = lambda: recovery_bank(state)
    runtime_dir = Runtime().mocktrics_runtime_dir
    run = Run(runtime_dir, session_id=key)
    try:
        settings = ModelSettings()
    except ValidationError:
        return answer_turn(
            state, text, None, time, run=run, recovery_bank=bank_loader
        )
    run = Run(settings.mocktrics_runtime_dir, session_id=key)
    with httpx.Client(trust_env=False) as client:
        model = Router(settings, client)
        chat_fn = partial(model.chat_with_tools, run)
        generate = partial(model.generate, run)
        return answer_turn(
            state,
            text,
            generate,
            time,
            chat_fn=chat_fn,
            run=run,
            recovery_bank=bank_loader,
        )


@router.post("/{key}/answers")
def answer(key: UUID, body: Answer, user: User) -> Session:
    with interview_store() as store:
        state = store.read(key, user.id, time())
        if (
            state.coding_active
            or state.phase == "coding"
            or state.status(time()) != "active"
            or body.turn != state.next_input_turn()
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
        # Still verify session ownership so other candidates get 404.
        store.read(key, user.id, time())
    raise HTTPException(
        403,
        "Không thể chuyển thủ công câu hỏi hoặc năng lực khi đang phỏng vấn trực tiếp.",
    )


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
