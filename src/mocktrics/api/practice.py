"""Practice planning preview, coaching feedback, candidate memory and dashboard APIs."""

from collections import Counter
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from statistics import mean
from uuid import UUID, uuid4

import httpx
import psycopg
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StrictBool, ValidationError

from mocktrics.coaching.feedback import build_coaching_feedback
from mocktrics.coaching.memory import MemoryStore, retention_days
from mocktrics.coaching.models import AnswerFeedback, CandidateMemory
from mocktrics.coding.settings import apply_settings, difficulty_defaults
from mocktrics.config import ModelSettings, Runtime
from mocktrics.core.trace import Run
from mocktrics.integrations.router import Router
from mocktrics.interview.engine import expire, start
from mocktrics.interview.models import InterviewState, Status
from mocktrics.knowledge import editions
from mocktrics.knowledge.editions import published
from mocktrics.knowledge.schemas import Difficulty, Level, QuestionKey, Role
from mocktrics.knowledge.validation import load_grading
from mocktrics.planning import (
    InterviewPlan,
    InvalidTarget,
    ManualRequest,
    ProfileRequest,
    plan_interview,
    resolve_target,
)
from mocktrics.recruitment.report import Score, Source, compose

from . import interviews, questions
from .accounts import Input, User
from .questions import Catalog

router = APIRouter()


class CodingSelection(Input):
    enabled: StrictBool = False
    difficulty: Difficulty = "easy"
    minutes: int | None = Field(default=None, ge=1, le=60, strict=True)


class PreviewRequest(Input):
    request: ManualRequest | ProfileRequest
    coding: CodingSelection = Field(default_factory=CodingSelection)
    use_memory: StrictBool = True


class Begin(Input):
    consent: StrictBool
    request: ManualRequest | ProfileRequest
    coding: CodingSelection | None = None
    use_memory: StrictBool = True


class SectionPreview(BaseModel):
    competency_id: str
    name: str
    question_count: int
    time_budget_min: int
    gap_to_probe: bool = False


class DifficultyOption(BaseModel):
    difficulty: Difficulty
    task_count: int
    default_minutes: int


class CodingPreview(BaseModel):
    enabled: bool
    difficulty: Difficulty
    allocated_minutes: int
    eligible_count: int
    options: list[DifficultyOption]


class PracticePreview(BaseModel):
    role: Role
    level: Level
    total_duration_min: int
    oral_duration_min: int
    total_questions: int
    can_start: bool
    memory_applied: bool = False
    memory_weak_competencies: list[str] = Field(default_factory=list)
    sections: list[SectionPreview]
    uncovered_competencies: list[str]
    warnings: list[str]
    coding: CodingPreview


class Feedback(BaseModel):
    source: Source
    scores: list[Score]
    strengths: list[str]
    clarification: list[str]
    next_questions: dict[str, str]
    answers: list[AnswerFeedback] = Field(default_factory=list)
    improvement_plan: list[str] = Field(default_factory=list)
    weak_competencies: list[str] = Field(default_factory=list)


class Summary(BaseModel):
    session_id: UUID
    role: Role
    level: Level
    duration_min: int
    consent_at: float
    status: Status
    personalized: bool
    feedback: Feedback | None


class MemoryView(BaseModel):
    memory: CandidateMemory | None
    retention_days: int


class UpdateMemory(Input):
    target_role: Role
    weak_competencies: list[str] = Field(default_factory=list)
    improvement_plan: list[str] = Field(default_factory=list)


class FrequencyBucket(BaseModel):
    label: str
    count: int


class ActivityDay(BaseModel):
    date: str
    count: int


class SessionTrendPoint(BaseModel):
    session_id: str
    date: str
    role: Role
    average_score: float | None
    scores: dict[str, float]


class CompetencyPoint(BaseModel):
    competency_id: str
    name: str
    latest_score: float
    previous_score: float | None
    is_weak: bool
    sessions_count: int


class DashboardData(BaseModel):
    memory: CandidateMemory | None
    retention_days: int
    total_sessions: int
    graded_sessions: int
    average_score: float | None
    score_delta: float | None
    streak_days: int
    sessions_this_week: int
    weekly_frequency: list[FrequencyBucket]
    activity_days: list[ActivityDay]
    session_trend: list[SessionTrendPoint]
    competency_radar: list[CompetencyPoint]
    recent_sessions: list[Summary]


@router.get("/competencies")
def competencies(user: User) -> dict[str, str]:
    return questions.catalog().competencies


def catalog() -> tuple[int, Catalog]:
    revision, items = published()
    return revision, Catalog(
        competencies=questions.catalog().competencies, questions=items
    )


def _memory_retention() -> int:
    default = interviews.knowledge().data_retention.interviews.retention_days
    return retention_days(default)


def _coding_options() -> list[DifficultyOption]:
    tasks = apply_settings(
        Runtime().mocktrics_runtime_dir, interviews.knowledge().coding_tasks
    )
    return [
        DifficultyOption(difficulty=level, task_count=count, default_minutes=minutes)
        for level, count, minutes in difficulty_defaults(tasks)
    ]


def _weak_from_memory(
    user_id: UUID,
    request: ManualRequest | ProfileRequest,
    use_memory: bool,
) -> list[str]:
    if (
        not use_memory
        or not isinstance(request, ManualRequest)
        or request.required_competencies is not None
    ):
        return []
    memory = MemoryStore(Runtime().mocktrics_runtime_dir).read(
        user_id, interviews.time()
    )
    if not memory or memory.target_role != request.role:
        return []
    return [
        comp
        for comp in memory.weak_competencies
        if comp.startswith(f"{request.role}.")
    ]


def _compose(
    request: ManualRequest | ProfileRequest,
    coding: CodingSelection | None,
    bank: Catalog,
    *,
    weak_competencies: list[str] | None = None,
) -> tuple[InterviewPlan | None, CodingPreview, list[str]]:
    target = resolve_target(request, bank.competencies)
    options = _coding_options()
    option_by_level = {item.difficulty: item for item in options}

    enabled = bool(coding and coding.enabled)
    difficulty = coding.difficulty if coding else "easy"
    selected_option = option_by_level[difficulty]
    allocated = (coding.minutes or selected_option.default_minutes) if enabled else 0
    coding_preview = CodingPreview(
        enabled=enabled,
        difficulty=difficulty,
        allocated_minutes=allocated,
        eligible_count=selected_option.task_count,
        options=options,
    )

    warnings: list[str] = []
    if enabled and selected_option.task_count == 0:
        warnings.append("Chưa có bài lập trình ở độ khó đã chọn.")

    oral_duration = target.duration_min - allocated
    if oral_duration < 1:
        warnings.append(
            "Tổng thời lượng phải lớn hơn thời gian dành cho bài lập trình."
        )
        return None, coding_preview, warnings

    by_id = {item.question_id: item for item in bank.questions}
    oral_request = request.model_copy(update={"duration_min": oral_duration})
    plan = plan_interview(
        oral_request,
        bank.competencies,
        bank.questions,
        lambda query: list(by_id),
        weak_competencies=weak_competencies,
    )
    plan = plan.model_copy(
        update={
            "duration_min": target.duration_min,
            "coding_budget_min": allocated,
            "coding_difficulty": difficulty if enabled else None,
        }
    )
    return plan, coding_preview, [*warnings, *plan.warnings]


@router.post("/practice/preview")
def preview(body: PreviewRequest, user: User) -> PracticePreview:
    _, bank = catalog()
    weak = _weak_from_memory(user.id, body.request, body.use_memory)
    try:
        target = resolve_target(body.request, bank.competencies)
        plan, coding_preview, warnings = _compose(
            body.request, body.coding, bank, weak_competencies=weak
        )
    except InvalidTarget as exc:
        raise HTTPException(422, str(exc)) from None

    sections = (
        [
            SectionPreview(
                competency_id=section.competency_id,
                name=bank.competencies.get(
                    section.competency_id, section.competency_id
                ),
                question_count=len(section.questions),
                time_budget_min=section.time_budget_min,
                gap_to_probe=section.gap_to_probe,
            )
            for section in plan.sections
        ]
        if plan
        else []
    )
    total_questions = sum(item.question_count for item in sections)
    oral_duration = max(0, target.duration_min - coding_preview.allocated_minutes)
    coding_ready = not coding_preview.enabled or coding_preview.eligible_count > 0
    can_start = bool(plan and plan.sections and coding_ready and oral_duration >= 1)
    if not sections and not warnings:
        warnings.append("Không đủ thời gian hoặc chưa có câu hỏi phù hợp.")

    return PracticePreview(
        role=target.role,
        level=target.target_level,
        total_duration_min=target.duration_min,
        oral_duration_min=oral_duration,
        total_questions=total_questions,
        can_start=can_start,
        memory_applied=bool(weak and sections),
        memory_weak_competencies=weak,
        sections=sections,
        uncovered_competencies=plan.uncovered_competencies if plan else [],
        warnings=warnings,
        coding=coding_preview,
    )


@router.post("/practice/start", status_code=201)
def begin(body: Begin, user: User) -> interviews.Session:
    if not body.consent:
        raise HTTPException(403, "Cần đồng ý trước khi bắt đầu.")
    revision, bank = catalog()
    by_id = {item.question_id: item for item in bank.questions}
    weak = _weak_from_memory(user.id, body.request, body.use_memory)
    try:
        plan, coding_preview, warnings = _compose(
            body.request, body.coding, bank, weak_competencies=weak
        )
    except InvalidTarget as exc:
        raise HTTPException(422, str(exc)) from None
    if coding_preview.enabled and coding_preview.eligible_count == 0:
        raise HTTPException(422, "Chưa có bài lập trình ở độ khó đã chọn.")
    if not plan or not plan.sections:
        detail = (
            warnings[0]
            if warnings
            else "Không đủ thời gian hoặc chưa có câu hỏi phù hợp."
        )
        raise HTTPException(422, detail)
    with interviews.interview_store() as store:
        state = start(plan, by_id, interviews.time())
        state.bank_revision = revision
        state.personalized = isinstance(body.request, ProfileRequest)
        # Preserve legacy optional coding access when callers omit `coding`.
        state.coding_enabled = True if body.coding is None else body.coding.enabled
        state.coding_difficulty = (
            body.coding.difficulty if body.coding and body.coding.enabled else None
        )
        key = uuid4()
        days = interviews.knowledge().data_retention.interviews.retention_days
        store.create(key, user.id, state, days)
        return interviews._view(key, state)


def _lookup_keys(state: InterviewState) -> dict[str, QuestionKey]:
    qids = [
        question.question_id
        for section in state.plan.sections
        for question in section.questions
    ]
    keys: dict[str, QuestionKey] = {}
    if state.bank_revision is not None:
        try:
            for qid in qids:
                record = editions.lookup(state.bank_revision, qid)
                keys[qid] = QuestionKey.model_validate(record["key"])
            return keys
        except (psycopg.Error, ValidationError, LookupError, ValueError, OSError):
            keys.clear()
    try:
        _, local_keys = load_grading(Path("data/knowledge"), interviews.knowledge())
        for qid in qids:
            if qid in local_keys:
                keys[qid] = local_keys[qid]
    except (OSError, ValueError, ValidationError):
        return {}
    return keys


def finalize_coaching(
    key: UUID, user_id: UUID, state: InterviewState, directory: Path
) -> None:
    """Generate grounded per-answer coaching and record session progress in memory."""
    if not state.ended or not (state.grading or state.council):
        return
    try:
        report = compose(state, "practice")
    except (ValueError, KeyError):
        return

    comp_names = {
        comp_id: comp.name_vi
        for comp_id, comp in interviews.knowledge().competencies.items()
    }
    keys = _lookup_keys(state)
    generate = None
    client: httpx.Client | None = None
    try:
        settings = ModelSettings()
        run = Run(directory, session_id=key)
        client = httpx.Client(trust_env=False)
        generate = partial(Router(settings, client).generate, run)
    except ValidationError:
        generate = None

    try:
        coaching = build_coaching_feedback(state, keys, comp_names, generate=generate)
    finally:
        if client is not None:
            client.close()

    state.coaching = coaching
    numeric_scores = {
        item.competency: item.score for item in report.scores if item.score is not None
    }
    MemoryStore(directory).record_session(
        candidate_id=user_id,
        role=state.plan.role,
        session_id=str(key),
        scores=numeric_scores,
        improvement_plan=coaching.improvement_plan,
        valid_competencies=set(comp_names),
        now=interviews.time(),
        days=_memory_retention(),
    )


def feedback(state: InterviewState) -> Feedback | None:
    if not (state.council or state.grading):
        return None
    try:
        report = compose(state, "practice")
    except (ValueError, KeyError):
        raise HTTPException(502, "Không xác minh được dẫn chứng.") from None
    base = report.model_dump(
        include={"source", "scores", "strengths", "clarification", "next_questions"}
    )
    if state.coaching:
        base.update(
            answers=state.coaching.answers,
            improvement_plan=state.coaching.improvement_plan,
            weak_competencies=state.coaching.weak_competencies,
        )
    return Feedback.model_validate(base)


@router.get("/practice/{key}/feedback")
def review(key: UUID, user: User) -> Feedback:
    with interviews.interview_store() as store:
        state = store.read(key, user.id, interviews.time())
    result = feedback(state)
    if result is None:
        raise HTTPException(404, "Phiên chưa có kết quả.")
    return result


@router.get("/practice/memory")
def read_memory(user: User) -> MemoryView:
    store = MemoryStore(Runtime().mocktrics_runtime_dir)
    return MemoryView(
        memory=store.read(user.id, interviews.time()),
        retention_days=_memory_retention(),
    )


@router.put("/practice/memory")
def edit_memory(body: UpdateMemory, user: User) -> MemoryView:
    comp_names = questions.catalog().competencies
    invalid = [
        comp
        for comp in body.weak_competencies
        if comp not in comp_names or not comp.startswith(f"{body.target_role}.")
    ]
    if invalid:
        raise HTTPException(
            422, "Danh sách năng lực yếu phải thuộc vị trí mục tiêu đã chọn."
        )
    store = MemoryStore(Runtime().mocktrics_runtime_dir)
    updated = store.update_preferences(
        candidate_id=user.id,
        target_role=body.target_role,
        weak_competencies=body.weak_competencies,
        improvement_plan=body.improvement_plan,
        valid_competencies=set(comp_names),
        now=interviews.time(),
        days=_memory_retention(),
    )
    return MemoryView(memory=updated, retention_days=_memory_retention())


@router.delete("/practice/memory", status_code=204)
def delete_memory(user: User) -> None:
    MemoryStore(Runtime().mocktrics_runtime_dir).delete(user.id, interviews.time())


@router.get("/practice/dashboard")
def dashboard(user: User) -> DashboardData:
    now = interviews.time()
    today = datetime.fromtimestamp(now, tz=UTC).date()
    comp_names = questions.catalog().competencies
    memory = MemoryStore(Runtime().mocktrics_runtime_dir).read(user.id, now)

    with interviews.interview_store() as store:
        records = store.practice_history(user.id, now)

    summaries: list[Summary] = []
    session_dates: Counter[str] = Counter()
    for key, state in records:
        expire(state, now)
        day_key = datetime.fromtimestamp(state.consent_at, tz=UTC).strftime("%Y-%m-%d")
        session_dates[day_key] += 1
        summaries.append(
            Summary(
                session_id=key,
                role=state.plan.role,
                level=state.plan.level,
                duration_min=state.plan.duration_min,
                consent_at=state.consent_at,
                status=state.status(now),
                personalized=state.personalized,
                feedback=feedback(state),
            )
        )

    # Include any memory-only session dates (e.g. if history rows were purged separately).
    if memory:
        for item in memory.sessions:
            if item.date not in session_dates:
                session_dates[item.date] += 1

    # 35-day activity heatmap (5 full weeks ending today).
    activity_days: list[ActivityDay] = []
    for offset in range(34, -1, -1):
        day = (today - timedelta(days=offset)).isoformat()
        activity_days.append(ActivityDay(date=day, count=session_dates.get(day, 0)))

    # 8-week frequency bars.
    week_start = today - timedelta(days=today.weekday())
    weekly_frequency: list[FrequencyBucket] = []
    for w in range(7, -1, -1):
        start_day = week_start - timedelta(days=w * 7)
        count = sum(
            session_dates.get((start_day + timedelta(days=d)).isoformat(), 0)
            for d in range(7)
        )
        weekly_frequency.append(
            FrequencyBucket(
                label=start_day.strftime("%d/%m"),
                count=count,
            )
        )
    sessions_this_week = weekly_frequency[-1].count if weekly_frequency else 0

    # Active practice streak (consecutive days up to today or yesterday).
    streak = 0
    cursor = today if session_dates.get(today.isoformat(), 0) > 0 else today - timedelta(days=1)
    while session_dates.get(cursor.isoformat(), 0) > 0:
        streak += 1
        cursor -= timedelta(days=1)

    # Progress trend & competency radar sourced strictly from CandidateMemory.
    session_trend: list[SessionTrendPoint] = []
    comp_history: dict[str, list[float]] = {}
    weak_set = set(memory.weak_competencies) if memory else set()
    if memory:
        for entry in memory.sessions:
            vals = list(entry.scores.values())
            avg = round(mean(vals), 2) if vals else None
            session_trend.append(
                SessionTrendPoint(
                    session_id=entry.session_id,
                    date=entry.date,
                    role=entry.role,
                    average_score=avg,
                    scores=entry.scores,
                )
            )
            if entry.role == memory.target_role:
                for comp_id, score_val in entry.scores.items():
                    comp_history.setdefault(comp_id, []).append(score_val)

    scored_points = [
        pt.average_score for pt in session_trend if pt.average_score is not None
    ]
    average_score = round(mean(scored_points), 2) if scored_points else None
    score_delta = (
        round(scored_points[-1] - scored_points[-2], 2)
        if len(scored_points) >= 2
        else None
    )

    competency_radar = [
        CompetencyPoint(
            competency_id=comp_id,
            name=comp_names.get(comp_id, comp_id),
            latest_score=round(values[-1], 2),
            previous_score=round(values[-2], 2) if len(values) >= 2 else None,
            is_weak=comp_id in weak_set,
            sessions_count=len(values),
        )
        for comp_id, values in sorted(comp_history.items())
    ]

    return DashboardData(
        memory=memory,
        retention_days=_memory_retention(),
        total_sessions=max(len(summaries), len(session_trend)),
        graded_sessions=len(session_trend),
        average_score=average_score,
        score_delta=score_delta,
        streak_days=streak,
        sessions_this_week=sessions_this_week,
        weekly_frequency=weekly_frequency,
        activity_days=activity_days,
        session_trend=session_trend,
        competency_radar=competency_radar,
        recent_sessions=summaries[:5],
    )


@router.get("/practice")
def history(user: User) -> list[Summary]:
    now = interviews.time()
    with interviews.interview_store() as store:
        records = store.practice_history(user.id, now)
    result = []
    for key, state in records:
        expire(state, now)
        result.append(
            Summary(
                session_id=key,
                role=state.plan.role,
                level=state.plan.level,
                duration_min=state.plan.duration_min,
                consent_at=state.consent_at,
                status=state.status(now),
                personalized=state.personalized,
                feedback=feedback(state),
            )
        )
    return result
