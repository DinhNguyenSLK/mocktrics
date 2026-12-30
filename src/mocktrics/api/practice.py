"""Practice planning preview, coaching feedback, candidate memory and dashboard APIs."""

from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from statistics import mean
from typing import Literal
from uuid import UUID, uuid4

import httpx
import psycopg
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StrictBool, ValidationError

from mocktrics.coaching.feedback import build_coaching_feedback
from mocktrics.coaching.memory import MemoryStore, retention_days, weak_for_role
from mocktrics.coaching.models import AnswerFeedback, CandidateMemory
from mocktrics.coding.models import CodingEvaluation, Explanation
from mocktrics.coding.settings import apply_settings, difficulty_defaults
from mocktrics.config import ModelSettings, Runtime
from mocktrics.core.trace import Run
from mocktrics.integrations.router import Router
from mocktrics.interview.engine import expire, start
from mocktrics.interview.models import (
    InterviewState,
    ProfileContext,
    ProfileEvidenceItem,
    Status,
    Turn,
)
from mocktrics.interview.policy import AgentPolicyStore
from mocktrics.knowledge import editions
from mocktrics.knowledge.editions import published
from mocktrics.knowledge.schemas import Difficulty, Level, Question, QuestionKey, Role
from mocktrics.knowledge.validation import load_grading
from mocktrics.operations.store import (
    IssueReport,
    OperationsStore,
    ReportCategory,
    ReportTarget,
)
from mocktrics.planning import (
    InterviewPlan,
    InvalidTarget,
    ManualRequest,
    ProfileRequest,
    plan_interview,
    resolve_target,
)
from mocktrics.profiling.documents import Document
from mocktrics.profiling.privacy import filter_instructions, sanitize
from mocktrics.recruitment.report import Score, Source, compose
from mocktrics.retrieval.search import Search

from . import interviews, questions
from .accounts import Input, User
from .questions import Catalog

router = APIRouter()

InterviewRound = Literal["full_loop", "hr_behavioral", "technical_qa", "live_coding"]


class CodingSelection(Input):
    enabled: StrictBool = False
    difficulty: Difficulty = "easy"
    minutes: int | None = Field(default=None, ge=1, le=60, strict=True)


class PreviewRequest(Input):
    request: ManualRequest | ProfileRequest
    coding: CodingSelection = Field(default_factory=CodingSelection)
    use_memory: StrictBool = True
    interview_round: InterviewRound = "full_loop"


class Begin(Input):
    consent: StrictBool
    request: ManualRequest | ProfileRequest
    coding: CodingSelection | None = None
    use_memory: StrictBool = True
    interview_round: InterviewRound = "full_loop"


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
    available_sources: list[Source]
    scores: list[Score]
    strengths: list[str]
    clarification: list[str]
    next_questions: dict[str, str]
    answers: list[AnswerFeedback] = Field(default_factory=list)
    improvement_plan: list[str] = Field(default_factory=list)
    weak_competencies: list[str] = Field(default_factory=list)
    coding_evaluation: CodingEvaluation | None = None


class Summary(BaseModel):
    session_id: UUID
    role: Role
    level: Level
    duration_min: int
    consent_at: float
    status: Status
    personalized: bool
    interview_round: str = "full_loop"
    has_coding_submission: bool = False
    feedback: Feedback | None


class CodingSubmissionDetail(BaseModel):
    task_id: str
    task_title: str
    language: str
    code: str
    public_passed: int
    public_failed: int
    public_errors: int
    public_timeout: int
    hidden_passed: int | None = None
    hidden_total: int | None = None
    runtime_ms: int
    explanations: list[Explanation] = Field(default_factory=list)
    evaluation: CodingEvaluation | None = None


class SessionDetail(BaseModel):
    session_id: UUID
    role: Role
    level: Level
    duration_min: int
    consent_at: float
    status: Status
    personalized: bool
    interview_round: str
    transcript: list[Turn]
    coding: CodingSubmissionDetail | None = None
    feedback: Feedback | None = None


class AnswerMistake(BaseModel):
    session_id: str
    session_date: float
    role: Role
    question_id: str
    competency_id: str
    competency_name: str
    question_text: str
    score: float | None
    missing_signals: list[str]
    sample_answer: str


class CodingMistake(BaseModel):
    source: Literal["interview", "drill"]
    session_id: str | None = None
    task_id: str
    task_title: str
    language: str
    passed: int
    failed: int
    errors: int
    timeout: int
    failed_cases: list[str] = Field(default_factory=list)
    code: str
    created_at: float


class MistakesView(BaseModel):
    answer_mistakes: list[AnswerMistake]
    coding_mistakes: list[CodingMistake]


class CreateReportRequest(Input):
    target_type: ReportTarget
    target_id: str = Field(min_length=1, max_length=120)
    category: ReportCategory
    description: str = Field(min_length=5, max_length=2000)


class MemoryView(BaseModel):
    memory: CandidateMemory | None
    retention_days: int


class UpdateMemory(Input):
    target_role: Role
    target_level: Level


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
    readiness_score: int | None = None
    total_sessions: int
    graded_sessions: int
    average_score: float | None
    score_delta: float | None
    streak_days: int
    longest_streak: int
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
    return weak_for_role(request.role, memory.sessions) if memory else []


def _difficulty_order(level: Level) -> list[Difficulty] | None:
    agent_policy = AgentPolicyStore(Runtime().mocktrics_runtime_dir).read()
    if agent_policy.updated_at is None:
        return None
    policy = agent_policy.for_level(level)
    ratios: list[tuple[Difficulty, int]] = [
        ("easy", policy.easy_ratio),
        ("medium", policy.medium_ratio),
        ("hard", policy.hard_ratio),
    ]
    return [diff for diff, _ in sorted(ratios, key=lambda pair: -pair[1])]


def _round_types(interview_round: InterviewRound) -> set[str] | None:
    if interview_round == "hr_behavioral":
        return {"behavioral", "situational"}
    if interview_round == "technical_qa":
        return {"technical"}
    if interview_round == "live_coding":
        return {"technical"}
    return None


@contextmanager
def _planner_generate(directory: Path) -> Iterator[Callable | None]:
    try:
        settings = ModelSettings()
    except ValidationError:
        yield None
        return
    run = Run(directory)
    with httpx.Client(trust_env=False) as client:
        yield partial(Router(settings, client).generate, run)


def _retrieve_for_practice(
    by_id: dict[str, Question], *, use_semantic: bool
) -> Callable[[Search], list[str]]:
    published_ids = list(by_id)
    if not use_semantic:
        return lambda query: published_ids

    def retrieve(query: Search) -> list[str]:
        try:
            ranked = questions.retrieve_ids(query)
        except (
            HTTPException,
            psycopg.Error,
            ValueError,
            RuntimeError,
            ImportError,
            OSError,
        ):
            return published_ids
        # Keep hybrid-ranked published IDs first, then append newly published items
        # that may not yet be reflected in the semantic index.
        return [*ranked, *published_ids]

    return retrieve


def _retrieve_batch_for_practice(
    by_id: dict[str, Question], *, use_semantic: bool
) -> Callable[[list[Search]], list[list[str]]] | None:
    if not use_semantic:
        return None
    published_ids = list(by_id)

    def retrieve_batch(queries: list[Search]) -> list[list[str]]:
        try:
            ranked_lists = questions.retrieve_ids_batch(queries)
        except (
            HTTPException,
            psycopg.Error,
            ValueError,
            RuntimeError,
            ImportError,
            OSError,
        ):
            return [published_ids for _ in queries]
        return [[*ranked, *published_ids] for ranked in ranked_lists]

    return retrieve_batch


def _compose(
    request: ManualRequest | ProfileRequest,
    coding: CodingSelection | None,
    bank: Catalog,
    *,
    weak_competencies: list[str] | None = None,
    interview_round: InterviewRound = "full_loop",
    use_semantic: bool = False,
    generate: Callable | None = None,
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
    retrieve = _retrieve_for_practice(by_id, use_semantic=use_semantic)
    retrieve_batch = _retrieve_batch_for_practice(by_id, use_semantic=use_semantic)
    oral_request = request.model_copy(update={"duration_min": oral_duration})
    allowed_types = _round_types(interview_round)
    diff_order = _difficulty_order(target.target_level)
    plan = plan_interview(
        oral_request,
        bank.competencies,
        bank.questions,
        retrieve,
        retrieve_batch=retrieve_batch,
        weak_competencies=weak_competencies,
        allowed_types=allowed_types,
        difficulty_order=diff_order,
        generate=generate,
    )
    if not plan.sections and allowed_types is not None:
        warnings.append(
            "Các năng lực đã chọn chưa có đủ câu hỏi riêng cho vòng này; đã mở rộng sang toàn bộ câu hỏi của năng lực."
        )
        plan = plan_interview(
            oral_request,
            bank.competencies,
            bank.questions,
            retrieve,
            retrieve_batch=retrieve_batch,
            weak_competencies=weak_competencies,
            difficulty_order=diff_order,
            generate=generate,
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
            body.request,
            body.coding,
            bank,
            weak_competencies=weak,
            interview_round=body.interview_round,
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


def _build_profile_context(request: ProfileRequest) -> ProfileContext:
    """Re-sanitize redacted CV and JD text on the server before storing in session state."""
    safe_cv = ""
    if request.cv_text and request.cv_text.strip():
        redacted, _ = sanitize(Document(request.cv_text))
        safe_cv = redacted.text
    safe_jd = ""
    if request.jd_text and request.jd_text.strip():
        cleaned_jd, _ = filter_instructions(request.jd_text)
        safe_jd = cleaned_jd.strip()
    profile = request.profile
    return ProfileContext(
        cv_text=safe_cv,
        jd_text=safe_jd,
        jd_quotes={
            req.competency_id: req.source_quote_jd
            for req in profile.required_competencies
            if req.source_quote_jd.strip()
        },
        cv_evidence=[
            ProfileEvidenceItem(
                competency_id=ev.competency_id,
                quote=ev.quote,
                strength=ev.strength,
            )
            for ev in profile.evidence_in_cv
        ],
        gaps_to_probe=list(profile.gaps_to_probe),
        red_flags=list(profile.red_flags),
    )


@router.post("/practice/start", status_code=201)
def begin(body: Begin, user: User) -> interviews.Session:
    if not body.consent:
        raise HTTPException(403, "Cần đồng ý trước khi bắt đầu.")
    revision, bank = catalog()
    by_id = {item.question_id: item for item in bank.questions}
    weak = _weak_from_memory(user.id, body.request, body.use_memory)
    personalized = isinstance(body.request, ProfileRequest)
    try:
        if personalized:
            with _planner_generate(Runtime().mocktrics_runtime_dir) as generate:
                plan, coding_preview, warnings = _compose(
                    body.request,
                    body.coding,
                    bank,
                    weak_competencies=weak,
                    interview_round=body.interview_round,
                    use_semantic=True,
                    generate=generate,
                )
        else:
            plan, coding_preview, warnings = _compose(
                body.request,
                body.coding,
                bank,
                weak_competencies=weak,
                interview_round=body.interview_round,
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
    policy = AgentPolicyStore(Runtime().mocktrics_runtime_dir).read().for_level(
        plan.level
    )
    profile_ctx = (
        _build_profile_context(body.request)
        if isinstance(body.request, ProfileRequest)
        else None
    )
    with interviews.interview_store() as store:
        state = start(
            plan,
            by_id,
            interviews.time(),
            with_intro=True,
            profile_context=profile_ctx,
        )
        state.bank_revision = revision
        state.personalized = personalized
        state.interview_round = body.interview_round
        state.max_follow_ups = policy.max_follow_ups
        state.hint_threshold = policy.hint_threshold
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


def _report_view(state: InterviewState, source: Source | None) -> InterviewState:
    if source == "single" and state.council:
        return state.model_copy(
            update={"council": None, "coaching": state.single_coaching}
        )
    return state


def finalize_coaching(
    key: UUID,
    user_id: UUID,
    state: InterviewState,
    directory: Path,
    *,
    source: Source,
) -> None:
    """Generate grounded per-answer coaching and record session progress in memory."""
    if not state.ended or not (state.grading or state.council):
        return
    view = _report_view(state, source)
    try:
        report = compose(view, "practice")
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
        coaching = build_coaching_feedback(view, keys, comp_names, generate=generate)
    finally:
        if client is not None:
            client.close()

    # Council takes precedence for memory, regardless of grading order.
    if state.council and state.grading:
        if source == "single":
            state.single_coaching = coaching
            return
        state.single_coaching = state.coaching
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


def feedback(state: InterviewState, source: Source | None = None) -> Feedback | None:
    available: list[Source] = []
    if state.grading:
        available.append("single")
    if state.council:
        available.append("council")
    if not available or (source and source not in available):
        return None
    view = _report_view(state, source)
    try:
        report = compose(view, "practice")
    except (ValueError, KeyError):
        raise HTTPException(502, "Không xác minh được dẫn chứng.") from None
    base = report.model_dump(
        include={"source", "scores", "strengths", "clarification", "next_questions"}
    )
    if view.coaching:
        base.update(
            answers=view.coaching.answers,
            improvement_plan=view.coaching.improvement_plan,
            weak_competencies=view.coaching.weak_competencies,
        )
    if (
        state.coding
        and state.coding.submission
        and state.coding.submission.evaluation is not None
    ):
        base["coding_evaluation"] = state.coding.submission.evaluation
    return Feedback(available_sources=available, **base)


@router.get("/practice/{key}/feedback")
def review(key: UUID, user: User, source: Source | None = None) -> Feedback:
    with interviews.interview_store() as store:
        state = store.read(key, user.id, interviews.time())
    result = feedback(state, source)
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
    store = MemoryStore(Runtime().mocktrics_runtime_dir)
    updated = store.update_preferences(
        candidate_id=user.id,
        target_role=body.target_role,
        target_level=body.target_level,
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
                interview_round=state.interview_round,
                has_coding_submission=bool(state.coding and state.coding.submission),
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

    # Active practice streak (consecutive days up to today or yesterday) and all-time best.
    streak = 0
    cursor = today if session_dates.get(today.isoformat(), 0) > 0 else today - timedelta(days=1)
    while session_dates.get(cursor.isoformat(), 0) > 0:
        streak += 1
        cursor -= timedelta(days=1)

    active_dates = sorted(
        datetime.strptime(day, "%Y-%m-%d").date()
        for day, cnt in session_dates.items()
        if cnt > 0
    )
    longest_streak = 0
    run_len = 0
    prev_day = None
    for day in active_dates:
        if prev_day is not None and (day - prev_day).days == 1:
            run_len += 1
        else:
            run_len = 1
        longest_streak = max(longest_streak, run_len)
        prev_day = day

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

    target_role = memory.target_role if memory else "backend"
    role_total_comps = sum(
        1 for cid in comp_names if cid.startswith(f"{target_role}.")
    )
    readiness_score: int | None = None
    if average_score is not None:
        score_part = (average_score / 5.0) * 75.0
        coverage_part = (
            (len(competency_radar) / max(role_total_comps, 1)) * 15.0
            if role_total_comps
            else 0.0
        )
        streak_part = min(streak, 5) * 2.0
        readiness_score = max(
            0, min(100, round(score_part + coverage_part + streak_part))
        )

    return DashboardData(
        memory=memory,
        retention_days=_memory_retention(),
        readiness_score=readiness_score,
        total_sessions=max(len(summaries), len(session_trend)),
        graded_sessions=len(session_trend),
        average_score=average_score,
        score_delta=score_delta,
        streak_days=streak,
        longest_streak=longest_streak,
        sessions_this_week=sessions_this_week,
        weekly_frequency=weekly_frequency,
        activity_days=activity_days,
        session_trend=session_trend,
        competency_radar=competency_radar,
        recent_sessions=summaries[:5],
    )


@router.get("/practice/mistakes")
def mistakes(user: User) -> MistakesView:
    now = interviews.time()
    runtime_dir = Runtime().mocktrics_runtime_dir
    comp_names = questions.catalog().competencies
    tasks = apply_settings(
        runtime_dir, interviews.knowledge().coding_tasks, include_unpublished=True
    )

    answer_mistakes: list[AnswerMistake] = []
    coding_mistakes: list[CodingMistake] = []

    with interviews.interview_store() as store:
        records = store.practice_history(user.id, now)

    for key, state in records:
        expire(state, now)
        fb = feedback(state)
        score_by_comp = (
            {s.competency: s.score for s in fb.scores if s.score is not None}
            if fb
            else {}
        )
        if fb and fb.answers:
            for ans in fb.answers:
                comp_score = score_by_comp.get(ans.competency_id)
                missing_texts = [m.signal_text for m in ans.missing]
                if (comp_score is not None and comp_score <= 3.0) or missing_texts:
                    answer_mistakes.append(
                        AnswerMistake(
                            session_id=str(key),
                            session_date=state.consent_at,
                            role=state.plan.role,
                            question_id=ans.question_id,
                            competency_id=ans.competency_id,
                            competency_name=comp_names.get(
                                ans.competency_id, ans.competency_id
                            ),
                            question_text=ans.question_text,
                            score=comp_score,
                            missing_signals=missing_texts,
                            sample_answer=ans.sample_answer,
                        )
                    )
        if state.coding and state.coding.submission:
            sub = state.coding.submission
            hid = sub.hidden
            pub_bad = sub.public.failed + sub.public.errors + sub.public.timeout
            hid_bad = (
                (hid.failed + hid.errors + hid.timeout) if hid is not None else 0
            )
            if pub_bad > 0 or hid_bad > 0:
                task = tasks.get(state.coding.task_id)
                coding_mistakes.append(
                    CodingMistake(
                        source="interview",
                        session_id=str(key),
                        task_id=state.coding.task_id,
                        task_title=task.meta.title if task else state.coding.task_id,
                        language=task.meta.language if task else "python",
                        passed=sub.public.passed + (hid.passed if hid else 0),
                        failed=sub.public.failed + (hid.failed if hid else 0),
                        errors=sub.public.errors + (hid.errors if hid else 0),
                        timeout=sub.public.timeout + (hid.timeout if hid else 0),
                        failed_cases=[],
                        code=sub.code,
                        created_at=sub.submitted_at,
                    )
                )

    for drill in OperationsStore(runtime_dir).list_drills(user.id, now):
        if drill.failed + drill.errors + drill.timeout > 0:
            coding_mistakes.append(
                CodingMistake(
                    source="drill",
                    session_id=None,
                    task_id=drill.task_id,
                    task_title=drill.task_title,
                    language=drill.language,
                    passed=drill.passed,
                    failed=drill.failed,
                    errors=drill.errors,
                    timeout=drill.timeout,
                    failed_cases=drill.failed_cases,
                    code=drill.code,
                    created_at=drill.created_at,
                )
            )

    coding_mistakes.sort(key=lambda item: item.created_at, reverse=True)
    return MistakesView(
        answer_mistakes=answer_mistakes[:40],
        coding_mistakes=coding_mistakes[:40],
    )


@router.post("/practice/reports", status_code=201)
def create_report(body: CreateReportRequest, user: User) -> IssueReport:
    return OperationsStore(Runtime().mocktrics_runtime_dir).create_report(
        reporter_id=user.id,
        reporter_email=user.email,
        target_type=body.target_type,
        target_id=body.target_id.strip(),
        category=body.category,
        description=body.description.strip(),
        now=interviews.time(),
    )


@router.get("/practice/{key}/detail")
def session_detail(key: UUID, user: User) -> SessionDetail:
    now = interviews.time()
    runtime_dir = Runtime().mocktrics_runtime_dir
    with interviews.interview_store() as store:
        state = store.read(key, user.id, now)
        expire(state, now)

    coding_detail: CodingSubmissionDetail | None = None
    if state.coding and state.coding.submission:
        sub = state.coding.submission
        hid = sub.hidden
        tasks = apply_settings(
            runtime_dir, interviews.knowledge().coding_tasks, include_unpublished=True
        )
        task = tasks.get(state.coding.task_id)
        hidden_total = (
            (hid.passed + hid.failed + hid.errors + hid.timeout)
            if hid is not None
            else (sub.evaluation.hidden_total if sub.evaluation else None)
        )
        coding_detail = CodingSubmissionDetail(
            task_id=state.coding.task_id,
            task_title=task.meta.title if task else state.coding.task_id,
            language=task.meta.language if task else "python",
            code=sub.code,
            public_passed=sub.public.passed,
            public_failed=sub.public.failed,
            public_errors=sub.public.errors,
            public_timeout=sub.public.timeout,
            hidden_passed=hid.passed if hid is not None else None,
            hidden_total=hidden_total,
            runtime_ms=sub.public.runtime_ms + (hid.runtime_ms if hid else 0),
            explanations=sub.questions,
            evaluation=sub.evaluation,
        )

    return SessionDetail(
        session_id=key,
        role=state.plan.role,
        level=state.plan.level,
        duration_min=state.plan.duration_min,
        consent_at=state.consent_at,
        status=state.status(now),
        personalized=state.personalized,
        interview_round=state.interview_round,
        transcript=state.transcript,
        coding=coding_detail,
        feedback=feedback(state),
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
                interview_round=state.interview_round,
                has_coding_submission=bool(state.coding and state.coding.submission),
                feedback=feedback(state),
            )
        )
    return result
