"""SQLite store for issue reports, coding drills and trace/session telemetry."""

import json
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from mocktrics.interview.store import _restore

ReportTarget = Literal["question", "coding_task", "session"]
ReportCategory = Literal[
    "wrong_content", "unclear_prompt", "broken_test", "scoring_issue", "other"
]
ReportStatus = Literal["open", "in_review", "resolved"]


class IssueReport(BaseModel):
    report_id: str
    reporter_email: str
    target_type: ReportTarget
    target_id: str
    category: ReportCategory
    description: str
    status: ReportStatus
    admin_note: str = ""
    created_at: float
    resolved_at: float | None = None


class CodingDrillAttempt(BaseModel):
    attempt_id: str
    task_id: str
    task_title: str
    language: str
    code: str
    passed: int
    failed: int
    errors: int
    timeout: int
    runtime_ms: int
    failed_cases: list[str] = Field(default_factory=list)
    created_at: float


class DailyUsagePoint(BaseModel):
    date: str
    llm_calls: int
    total_tokens: int
    cost_usd: float
    sandbox_runs: int
    avg_sandbox_ms: float


class SessionQualityRow(BaseModel):
    session_id: str
    role: str
    level: str
    status: str
    duration_min: int
    turns_count: int
    average_score: float | None
    created_at: float


class OperationsOverview(BaseModel):
    total_sessions: int
    completed_sessions: int
    active_sessions: int
    graded_sessions: int
    average_score: float | None
    score_distribution: dict[str, int]
    llm_calls: int
    llm_error_calls: int
    prompt_tokens: int
    completion_tokens: int
    total_cost_usd: float
    avg_llm_latency_ms: float
    sandbox_runs: int
    sandbox_errors: int
    avg_sandbox_latency_ms: float
    p95_sandbox_latency_ms: float
    open_reports: int
    daily_usage: list[DailyUsagePoint]
    recent_sessions: list[SessionQualityRow]
    reports: list[IssueReport]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((pct / 100.0) * (len(ordered) - 1))))
    return round(ordered[index], 1)


class OperationsStore:
    def __init__(self, directory: Path):
        self.directory = directory
        self.path = directory / "operations.sqlite3"

    @contextmanager
    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("""CREATE TABLE IF NOT EXISTS issue_reports (
                id TEXT PRIMARY KEY,
                reporter_id TEXT NOT NULL,
                reporter_email TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL,
                admin_note TEXT NOT NULL,
                created_at REAL NOT NULL,
                resolved_at REAL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS coding_drills (
                id TEXT PRIMARY KEY,
                owner TEXT NOT NULL,
                task_id TEXT NOT NULL,
                task_title TEXT NOT NULL,
                language TEXT NOT NULL,
                code TEXT NOT NULL,
                passed INTEGER NOT NULL,
                failed INTEGER NOT NULL,
                errors INTEGER NOT NULL,
                timeout INTEGER NOT NULL,
                runtime_ms INTEGER NOT NULL,
                failed_cases_json TEXT NOT NULL,
                created_at REAL NOT NULL,
                expires REAL NOT NULL
            )""")
            yield db

    def create_report(
        self,
        *,
        reporter_id: UUID,
        reporter_email: str,
        target_type: ReportTarget,
        target_id: str,
        category: ReportCategory,
        description: str,
        now: float,
    ) -> IssueReport:
        report_id = str(uuid4())
        with self._connect() as db:
            db.execute(
                """INSERT INTO issue_reports
                (id, reporter_id, reporter_email, target_type, target_id, category,
                 description, status, admin_note, created_at, resolved_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'open', '', ?, NULL)""",
                (
                    report_id,
                    str(reporter_id),
                    reporter_email,
                    target_type,
                    target_id,
                    category,
                    description,
                    now,
                ),
            )
        return IssueReport(
            report_id=report_id,
            reporter_email=reporter_email,
            target_type=target_type,
            target_id=target_id,
            category=category,
            description=description,
            status="open",
            admin_note="",
            created_at=now,
            resolved_at=None,
        )

    def list_reports(self) -> list[IssueReport]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT id, reporter_email, target_type, target_id, category,
                description, status, admin_note, created_at, resolved_at
                FROM issue_reports ORDER BY created_at DESC LIMIT 100"""
            ).fetchall()
        return [
            IssueReport(
                report_id=row[0],
                reporter_email=row[1],
                target_type=row[2],
                target_id=row[3],
                category=row[4],
                description=row[5],
                status=row[6],
                admin_note=row[7],
                created_at=row[8],
                resolved_at=row[9],
            )
            for row in rows
        ]

    def update_report(
        self,
        report_id: str,
        *,
        status: ReportStatus,
        admin_note: str,
        now: float,
    ) -> IssueReport | None:
        resolved_at = now if status == "resolved" else None
        with self._connect() as db:
            res = db.execute(
                """UPDATE issue_reports SET status = ?, admin_note = ?, resolved_at = ?
                WHERE id = ?""",
                (status, admin_note, resolved_at, report_id),
            )
            if not res.rowcount:
                return None
            row = db.execute(
                """SELECT id, reporter_email, target_type, target_id, category,
                description, status, admin_note, created_at, resolved_at
                FROM issue_reports WHERE id = ?""",
                (report_id,),
            ).fetchone()
        if not row:
            return None
        return IssueReport(
            report_id=row[0],
            reporter_email=row[1],
            target_type=row[2],
            target_id=row[3],
            category=row[4],
            description=row[5],
            status=row[6],
            admin_note=row[7],
            created_at=row[8],
            resolved_at=row[9],
        )

    def record_drill(
        self,
        *,
        owner: UUID,
        task_id: str,
        task_title: str,
        language: str,
        code: str,
        passed: int,
        failed: int,
        errors: int,
        timeout: int,
        runtime_ms: int,
        failed_cases: list[str],
        now: float,
        retention_days: int,
    ) -> CodingDrillAttempt:
        attempt_id = str(uuid4())
        expires = now + retention_days * 86400
        with self._connect() as db:
            db.execute("DELETE FROM coding_drills WHERE expires <= ?", (now,))
            db.execute(
                """INSERT INTO coding_drills
                (id, owner, task_id, task_title, language, code, passed, failed,
                 errors, timeout, runtime_ms, failed_cases_json, created_at, expires)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    attempt_id,
                    str(owner),
                    task_id,
                    task_title,
                    language,
                    code,
                    passed,
                    failed,
                    errors,
                    timeout,
                    runtime_ms,
                    json.dumps(failed_cases, ensure_ascii=False),
                    now,
                    expires,
                ),
            )
        return CodingDrillAttempt(
            attempt_id=attempt_id,
            task_id=task_id,
            task_title=task_title,
            language=language,
            code=code,
            passed=passed,
            failed=failed,
            errors=errors,
            timeout=timeout,
            runtime_ms=runtime_ms,
            failed_cases=failed_cases,
            created_at=now,
        )

    def list_drills(self, owner: UUID, now: float) -> list[CodingDrillAttempt]:
        with self._connect() as db:
            db.execute("DELETE FROM coding_drills WHERE expires <= ?", (now,))
            rows = db.execute(
                """SELECT id, task_id, task_title, language, code, passed, failed,
                errors, timeout, runtime_ms, failed_cases_json, created_at
                FROM coding_drills WHERE owner = ? ORDER BY created_at DESC LIMIT 60""",
                (str(owner),),
            ).fetchall()
        return [
            CodingDrillAttempt(
                attempt_id=row[0],
                task_id=row[1],
                task_title=row[2],
                language=row[3],
                code=row[4],
                passed=row[5],
                failed=row[6],
                errors=row[7],
                timeout=row[8],
                runtime_ms=row[9],
                failed_cases=json.loads(row[10]),
                created_at=row[11],
            )
            for row in rows
        ]

    def overview(self, now: float) -> OperationsOverview:
        reports = self.list_reports()
        open_reports = sum(1 for item in reports if item.status != "resolved")

        # 1. Aggregate anonymized session quality metrics from interviews.sqlite3
        total_sessions = 0
        completed_sessions = 0
        active_sessions = 0
        graded_sessions = 0
        all_scores: list[float] = []
        score_buckets: Counter[str] = Counter({"1": 0, "2": 0, "3": 0, "4": 0, "5": 0})
        recent_sessions: list[SessionQualityRow] = []

        interviews_db = self.directory / "interviews.sqlite3"
        if interviews_db.exists():
            try:
                with closing(sqlite3.connect(interviews_db)) as db:
                    rows = db.execute(
                        """SELECT id, state FROM interviews
                        WHERE expires > ?
                        ORDER BY json_extract(state, '$.consent_at') DESC
                        LIMIT 200""",
                        (now,),
                    ).fetchall()
            except sqlite3.Error:
                rows = []
            for session_id, raw in rows:
                try:
                    state = _restore(raw)
                except (ValueError, KeyError, json.JSONDecodeError):
                    continue
                total_sessions += 1
                st = state.status(now)
                if st == "ended":
                    completed_sessions += 1
                elif st in {"active", "paused"}:
                    active_sessions += 1

                session_scores: list[float] = []
                if state.council:
                    session_scores = [
                        float(c.score)
                        for c in state.council.scores
                        if isinstance(c.score, (int, float))
                    ]
                elif state.grading:
                    session_scores = [
                        float(c.score)
                        for c in state.grading.scores
                        if isinstance(c.score, (int, float))
                    ]
                avg = round(mean(session_scores), 2) if session_scores else None
                if avg is not None:
                    graded_sessions += 1
                    all_scores.append(avg)
                    bucket = str(max(1, min(5, round(avg))))
                    score_buckets[bucket] += 1

                if len(recent_sessions) < 12:
                    recent_sessions.append(
                        SessionQualityRow(
                            session_id=session_id,
                            role=state.plan.role,
                            level=state.plan.level,
                            status=st,
                            duration_min=state.plan.duration_min,
                            turns_count=len(state.transcript),
                            average_score=avg,
                            created_at=state.consent_at,
                        )
                    )

        # 2. Aggregate LLM token/cost and Sandbox latency from metadata-only JSONL traces
        llm_calls = 0
        llm_errors = 0
        prompt_tokens = 0
        completion_tokens = 0
        total_cost = 0.0
        llm_latencies: list[float] = []
        sandbox_runs = 0
        sandbox_errors = 0
        sandbox_latencies: list[float] = []
        daily: dict[str, dict[str, list[float] | int | float]] = {}

        trace_dir = self.directory / "traces"
        if trace_dir.exists():
            for path in sorted(trace_dir.glob("*.jsonl"))[-400:]:
                try:
                    lines = path.read_text(encoding="utf-8").splitlines()
                except OSError:
                    continue
                for line in lines:
                    if not line.strip():
                        continue
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    ts = str(event.get("timestamp", ""))
                    day = ts[:10] if len(ts) >= 10 else datetime.now(UTC).strftime("%Y-%m-%d")
                    bucket = daily.setdefault(
                        day,
                        {
                            "llm_calls": 0,
                            "tokens": 0,
                            "cost": 0.0,
                            "sandbox_runs": 0,
                            "sandbox_ms": [],
                        },
                    )
                    action = event.get("action")
                    status = event.get("status")
                    dur = float(event.get("duration_ms") or 0.0)
                    if action == "model":
                        llm_calls += 1
                        bucket["llm_calls"] = int(bucket["llm_calls"]) + 1
                        if status == "error":
                            llm_errors += 1
                        if dur > 0:
                            llm_latencies.append(dur)
                        pt = int(event.get("prompt_tokens") or 0)
                        ct = int(event.get("completion_tokens") or 0)
                        cost = float(event.get("cost_usd") or 0.0)
                        prompt_tokens += pt
                        completion_tokens += ct
                        total_cost += cost
                        bucket["tokens"] = int(bucket["tokens"]) + pt + ct
                        bucket["cost"] = float(bucket["cost"]) + cost
                    elif action == "sandbox":
                        sandbox_runs += 1
                        bucket["sandbox_runs"] = int(bucket["sandbox_runs"]) + 1
                        if status == "error":
                            sandbox_errors += 1
                        if dur > 0:
                            sandbox_latencies.append(dur)
                            cast_list = bucket["sandbox_ms"]
                            if isinstance(cast_list, list):
                                cast_list.append(dur)

        daily_usage = [
            DailyUsagePoint(
                date=day,
                llm_calls=int(item["llm_calls"]),
                total_tokens=int(item["tokens"]),
                cost_usd=round(float(item["cost"]), 6),
                sandbox_runs=int(item["sandbox_runs"]),
                avg_sandbox_ms=round(mean(item["sandbox_ms"]), 1)
                if isinstance(item["sandbox_ms"], list) and item["sandbox_ms"]
                else 0.0,
            )
            for day, item in sorted(daily.items())[-14:]
        ]

        return OperationsOverview(
            total_sessions=total_sessions,
            completed_sessions=completed_sessions,
            active_sessions=active_sessions,
            graded_sessions=graded_sessions,
            average_score=round(mean(all_scores), 2) if all_scores else None,
            score_distribution={k: score_buckets[k] for k in ("1", "2", "3", "4", "5")},
            llm_calls=llm_calls,
            llm_error_calls=llm_errors,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_cost_usd=round(total_cost, 6),
            avg_llm_latency_ms=round(mean(llm_latencies), 1) if llm_latencies else 0.0,
            sandbox_runs=sandbox_runs,
            sandbox_errors=sandbox_errors,
            avg_sandbox_latency_ms=round(mean(sandbox_latencies), 1)
            if sandbox_latencies
            else 0.0,
            p95_sandbox_latency_ms=_percentile(sandbox_latencies, 95),
            open_reports=open_reports,
            daily_usage=daily_usage,
            recent_sessions=recent_sessions,
            reports=reports,
        )
