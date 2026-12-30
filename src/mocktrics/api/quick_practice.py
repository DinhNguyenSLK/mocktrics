"""Candidate Quick Practice (mini theory sessions without raw question listing) and Coding IDE."""

from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StrictBool

from mocktrics.coding.sandbox import (
    CaseOutcome,
    Results,
    SandboxUnavailable,
    run_code_in_sandbox_detailed,
)
from mocktrics.coding.settings import apply_settings
from mocktrics.config import Runtime
from mocktrics.core.trace import Run
from mocktrics.interview.engine import start
from mocktrics.interview.policy import AgentPolicyStore
from mocktrics.knowledge.schemas import Difficulty, Level, PublicTask, Role
from mocktrics.operations.store import CodingDrillAttempt, OperationsStore
from mocktrics.planning import Focus, InvalidTarget, ManualRequest, plan_interview

from . import coding, interviews, practice
from .accounts import Input, User

router = APIRouter(prefix="/quick-practice")

DifficultyFilter = Literal["all", "easy", "medium", "hard"]
TypeFilter = Literal["all", "technical", "behavioral", "situational"]


class TopicSummary(BaseModel):
    competency_id: str
    role: Role
    name: str
    total_questions: int
    by_difficulty: dict[Difficulty, int]
    by_type: dict[Literal["technical", "behavioral", "situational"], int]
    topics: list[str]


class QuickStartRequest(Input):
    consent: StrictBool
    role: Role
    target_level: Level = "intern"
    competency_ids: list[str] = Field(min_length=1)
    difficulty: DifficultyFilter = "all"
    question_type: TypeFilter = "all"
    duration_min: int = Field(default=10, ge=5, le=20, strict=True)


class CodingLibraryView(BaseModel):
    tasks: list[PublicTask]
    recent_attempts: list[CodingDrillAttempt]


class DrillRunResponse(BaseModel):
    results: Results
    cases: list[CaseOutcome]
    attempt: CodingDrillAttempt


@router.get("/topics")
def list_topics(user: User) -> list[TopicSummary]:
    """Return aggregated topic/competency counts only — never raw questions or rubrics."""
    _, bank = practice.catalog()
    grouped: dict[str, list] = {}
    for q in bank.questions:
        grouped.setdefault(q.competency_id, []).append(q)

    items: list[TopicSummary] = []
    for comp_id, name in bank.competencies.items():
        role_prefix = comp_id.split(".", 1)[0]
        if role_prefix not in ("backend", "frontend"):
            continue
        qs = grouped.get(comp_id, [])
        by_diff: dict[Difficulty, int] = {"easy": 0, "medium": 0, "hard": 0}
        by_type: dict[Literal["technical", "behavioral", "situational"], int] = {
            "technical": 0,
            "behavioral": 0,
            "situational": 0,
        }
        tags: list[str] = []
        for q in qs:
            by_diff[q.difficulty] += 1
            by_type[q.type] += 1
            if q.topic and q.topic not in tags:
                tags.append(q.topic)
        items.append(
            TopicSummary(
                competency_id=comp_id,
                role=role_prefix,  # type: ignore[arg-type]
                name=name,
                total_questions=len(qs),
                by_difficulty=by_diff,
                by_type=by_type,
                topics=tags,
            )
        )
    return items


@router.post("/start", status_code=201)
def start_quick_session(body: QuickStartRequest, user: User) -> interviews.Session:
    if not body.consent:
        raise HTTPException(403, "Cần đồng ý trước khi bắt đầu.")
    revision, bank = practice.catalog()
    by_id = {item.question_id: item for item in bank.questions}

    allowed_diffs: set[Difficulty] | None = (
        None if body.difficulty == "all" else {body.difficulty}
    )
    allowed_types: set[str] | None = (
        None if body.question_type == "all" else {body.question_type}
    )
    request = ManualRequest(
        role=body.role,
        target_level=body.target_level,
        duration_min=body.duration_min,
        required_competencies=[
            Focus(competency_id=cid, weight=1.0)
            for cid in dict.fromkeys(body.competency_ids)
        ],
    )
    try:
        plan = plan_interview(
            request,
            bank.competencies,
            bank.questions,
            lambda query: list(by_id),
            allowed_types=allowed_types,
            allowed_difficulties=allowed_diffs,
        )
    except InvalidTarget as exc:
        raise HTTPException(422, str(exc)) from None

    if not plan.sections:
        raise HTTPException(
            422,
            "Không có câu hỏi phù hợp với chủ đề, độ khó hoặc thời lượng bạn đã chọn. Hãy mở rộng bộ lọc.",
        )

    policy = AgentPolicyStore(Runtime().mocktrics_runtime_dir).read().for_level(
        body.target_level
    )
    with interviews.interview_store() as store:
        state = start(plan, by_id, interviews.time(), with_intro=True)
        state.bank_revision = revision
        state.interview_round = "quick_drill"
        state.max_follow_ups = policy.max_follow_ups
        state.hint_threshold = policy.hint_threshold
        state.coding_enabled = False
        key = uuid4()
        days = interviews.knowledge().data_retention.interviews.retention_days
        store.create(key, user.id, state, days)
        return interviews._view(key, state)


@router.get("/coding")
def list_coding_drills(user: User) -> CodingLibraryView:
    runtime_dir = Runtime().mocktrics_runtime_dir
    tasks = apply_settings(runtime_dir, interviews.knowledge().coding_tasks)
    attempts = OperationsStore(runtime_dir).list_drills(user.id, interviews.time())
    return CodingLibraryView(tasks=list(tasks.values()), recent_attempts=attempts)


@router.post("/coding/{task_id}/run")
def run_coding_drill(
    task_id: str, body: coding.Source, user: User
) -> DrillRunResponse:
    runtime_dir = Runtime().mocktrics_runtime_dir
    tasks = apply_settings(runtime_dir, interviews.knowledge().coding_tasks)
    task = tasks.get(task_id)
    if task is None:
        raise HTTPException(404, "Không tìm thấy bài lập trình.")
    trace = Run(runtime_dir)
    with coding._sandbox():
        try:
            results, outcomes = run_code_in_sandbox_detailed(
                task.meta, body.code, task.tests, trace=trace
            )
        except SandboxUnavailable:
            raise HTTPException(
                503,
                "Không thể chạy bài lập trình lúc này (Sandbox Docker chưa sẵn sàng).",
            ) from None

    failed_cases = [c.case_id for c in outcomes if c.status != "passed"]
    days = interviews.knowledge().data_retention.interviews.retention_days
    attempt = OperationsStore(runtime_dir).record_drill(
        owner=user.id,
        task_id=task.meta.task_id,
        task_title=task.meta.title,
        language=task.meta.language,
        code=body.code,
        passed=results.passed,
        failed=results.failed,
        errors=results.errors,
        timeout=results.timeout,
        runtime_ms=results.runtime_ms,
        failed_cases=failed_cases,
        now=interviews.time(),
        retention_days=days,
    )
    return DrillRunResponse(results=results, cases=outcomes, attempt=attempt)
