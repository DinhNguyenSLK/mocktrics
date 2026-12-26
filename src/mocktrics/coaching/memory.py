"""Owner-scoped SQLite storage and strict PII guards for long-term memory."""

import os
import re
import sqlite3
import unicodedata
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from mocktrics.core import pii_patterns as patterns
from mocktrics.core.privacy import redact_fields, redact_pii
from mocktrics.knowledge.schemas import Role

from .models import CandidateMemory, SessionRecord

WEAK_SCORE_THRESHOLD = 4.0
MAX_PLAN_ITEMS = 8
MAX_PLAN_ITEM_LENGTH = 280
DEFAULT_RETENTION_DAYS = 90

_EXTRA_PROTECTED = re.compile(
    r"\b(?:tuoi|sinh nam|nam sinh|gioi tinh|dan toc|ton giao|hon nhan|"
    r"da ket hon|doc than|mang thai|suc khoe|khuyet tat|que quan|noi sinh|"
    r"quoc tich|cccd|cmnd|so dien thoai|sdt|dia chi|email)\b"
    r"|\b\d{1,2}\s*tuoi\b"
    r"|\b(?:0|\+84)\d{8,10}\b"
    r"|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
    re.IGNORECASE,
)

_ALLOWED_MEMORY_KEYS = frozenset(
    {
        "candidate_id",
        "target_role",
        "weak_competencies",
        "sessions",
        "improvement_plan",
        "updated_at",
        "retention_until",
        "session_id",
        "date",
        "role",
        "scores",
    }
)


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("đ", "d"))
    return "".join(c for c in text if unicodedata.category(c) not in {"Mn", "Cf"})


def retention_days(default: int = DEFAULT_RETENTION_DAYS) -> int:
    raw = os.getenv("MEMORY_RETENTION_DAYS") or os.getenv("INTERVIEW_RETENTION_DAYS")
    if raw and raw.isdecimal() and int(raw) > 0:
        return int(raw)
    return default


def sanitize_plan_item(text: str) -> str:
    """Scrub PII and protected cues from a coaching plan item."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return ""
    masked = redact_pii(cleaned).text
    # Remove any redaction placeholders or protected attribute clauses cleanly.
    if "[" in masked and "]" in masked:
        masked = re.sub(r"\[[A-Z_]+\]", "", masked)
    if _EXTRA_PROTECTED.search(_fold(masked)):
        # Drop sentences mentioning protected attributes or raw contact cues.
        kept = [
            part.strip()
            for part in re.split(r"[.!?\n;]+", masked)
            if part.strip() and not _EXTRA_PROTECTED.search(_fold(part))
        ]
        masked = ". ".join(kept)
    masked = re.sub(r"\s+", " ", masked).strip(" .,;:-")
    return masked[:MAX_PLAN_ITEM_LENGTH]


def find_pii_violations(payload: dict) -> list[str]:
    """Return any PII or protected-attribute violations found in serialized memory."""
    violations: list[str] = []

    def walk(node: object, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if path == "" and key not in _ALLOWED_MEMORY_KEYS:
                    violations.append(f"unexpected_key:{key}")
                key_folded = _fold(key).replace("-", "_").replace(" ", "_")
                if key_folded in patterns.PROTECTED_FIELDS:
                    violations.append(f"protected_key:{path}{key}")
                if key in {"candidate_id", "session_id", "date", "target_role", "role"}:
                    continue
                if key == "scores" and isinstance(value, dict):
                    continue
                walk(value, f"{path}{key}.")
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk(item, f"{path}[{idx}].")
        elif isinstance(node, str):
            redacted = redact_pii(node)
            if redacted.fields:
                violations.append(f"pii_text:{path}:{','.join(redacted.fields)}")
            if _EXTRA_PROTECTED.search(_fold(node)):
                violations.append(f"protected_text:{path}")

    walk(payload, "")
    return violations


def sanitize_memory(
    memory: CandidateMemory, valid_competencies: set[str] | None = None
) -> CandidateMemory:
    """Enforce role alignment, protected-key stripping and zero PII before saving."""
    raw = redact_fields(memory.model_dump(mode="json"))
    assert isinstance(raw, dict)
    role_prefix = f"{memory.target_role}."

    weak: list[str] = []
    for comp in memory.weak_competencies:
        if not comp.startswith(role_prefix):
            continue
        if valid_competencies is not None and comp not in valid_competencies:
            continue
        if comp not in weak:
            weak.append(comp)

    plan: list[str] = []
    for item in memory.improvement_plan:
        safe = sanitize_plan_item(item)
        if safe and safe not in plan:
            plan.append(safe)
        if len(plan) >= MAX_PLAN_ITEMS:
            break

    sessions: list[SessionRecord] = []
    for entry in memory.sessions:
        clean_scores = {
            comp: round(float(val), 2)
            for comp, val in entry.scores.items()
            if (valid_competencies is None or comp in valid_competencies)
            and comp.startswith(f"{entry.role}.")
        }
        sessions.append(
            SessionRecord(
                session_id=entry.session_id,
                date=entry.date,
                role=entry.role,
                scores=clean_scores,
            )
        )

    cleaned = CandidateMemory(
        candidate_id=memory.candidate_id,
        target_role=memory.target_role,
        weak_competencies=weak,
        sessions=sessions,
        improvement_plan=plan,
        updated_at=memory.updated_at,
        retention_until=memory.retention_until,
    )
    violations = find_pii_violations(cleaned.model_dump(mode="json"))
    if violations:
        # Never persist unverified text if any PII rule still triggers.
        cleaned = cleaned.model_copy(update={"improvement_plan": []})
    return cleaned


def _compute_weak(
    role: Role,
    sessions: list[SessionRecord],
    valid_competencies: set[str] | None = None,
) -> list[str]:
    latest: dict[str, float] = {}
    prefix = f"{role}."
    for entry in sessions:
        if entry.role != role:
            continue
        for comp, val in entry.scores.items():
            if not comp.startswith(prefix):
                continue
            if valid_competencies is not None and comp not in valid_competencies:
                continue
            latest[comp] = val
    weak_pairs = [
        (comp, score)
        for comp, score in latest.items()
        if score < WEAK_SCORE_THRESHOLD
    ]
    weak_pairs.sort(key=lambda pair: (pair[1], pair[0]))
    return [comp for comp, _ in weak_pairs]


class MemoryStore:
    def __init__(self, directory: Path):
        self.path = directory / "memory.sqlite3"

    @contextmanager
    def _connect(self, now: float):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("""CREATE TABLE IF NOT EXISTS candidate_memory (
                candidate_id TEXT PRIMARY KEY,
                expires REAL NOT NULL,
                payload TEXT NOT NULL
            )""")
            db.execute("DELETE FROM candidate_memory WHERE expires <= ?", (now,))
            yield db

    def read(self, candidate_id: UUID | str, now: float) -> CandidateMemory | None:
        if not self.path.exists():
            return None
        with self._connect(now) as db:
            row = db.execute(
                "SELECT payload FROM candidate_memory WHERE candidate_id=?",
                (str(candidate_id),),
            ).fetchone()
        if row is None:
            return None
        return CandidateMemory.model_validate_json(row[0])

    def save(
        self,
        memory: CandidateMemory,
        now: float,
        valid_competencies: set[str] | None = None,
    ) -> CandidateMemory:
        cleaned = sanitize_memory(memory, valid_competencies)
        with self._connect(now) as db:
            db.execute(
                """INSERT INTO candidate_memory(candidate_id, expires, payload)
                VALUES (?, ?, ?)
                ON CONFLICT(candidate_id) DO UPDATE SET
                    expires = excluded.expires,
                    payload = excluded.payload""",
                (
                    cleaned.candidate_id,
                    cleaned.retention_until,
                    cleaned.model_dump_json(),
                ),
            )
        return cleaned

    def delete(self, candidate_id: UUID | str, now: float) -> bool:
        if not self.path.exists():
            return False
        with self._connect(now) as db:
            result = db.execute(
                "DELETE FROM candidate_memory WHERE candidate_id=?",
                (str(candidate_id),),
            )
            return result.rowcount > 0

    def record_session(
        self,
        *,
        candidate_id: UUID | str,
        role: Role,
        session_id: str,
        scores: dict[str, float],
        improvement_plan: list[str],
        valid_competencies: set[str],
        now: float,
        days: int | None = None,
        session_date: str | None = None,
    ) -> CandidateMemory:
        existing = self.read(candidate_id, now)
        sessions = list(existing.sessions) if existing else []
        date_str = session_date or datetime.fromtimestamp(now, tz=UTC).strftime(
            "%Y-%m-%d"
        )
        entry = SessionRecord(
            session_id=session_id,
            date=date_str,
            role=role,
            scores={
                comp: round(float(val), 2)
                for comp, val in scores.items()
                if comp in valid_competencies and comp.startswith(f"{role}.")
            },
        )
        replaced = False
        for idx, prev in enumerate(sessions):
            if prev.session_id == session_id:
                sessions[idx] = entry
                replaced = True
                break
        if not replaced:
            sessions.append(entry)

        weak = _compute_weak(role, sessions, valid_competencies)
        keep_days = days if days is not None else retention_days()
        memory = CandidateMemory(
            candidate_id=str(candidate_id),
            target_role=role,
            weak_competencies=weak,
            sessions=sessions,
            improvement_plan=improvement_plan,
            updated_at=now,
            retention_until=now + keep_days * 86400,
        )
        return self.save(memory, now, valid_competencies)

    def update_preferences(
        self,
        *,
        candidate_id: UUID | str,
        target_role: Role,
        weak_competencies: list[str],
        improvement_plan: list[str],
        valid_competencies: set[str],
        now: float,
        days: int | None = None,
    ) -> CandidateMemory:
        existing = self.read(candidate_id, now)
        sessions = list(existing.sessions) if existing else []
        role_changed = existing is not None and existing.target_role != target_role
        # When switching target_role, drop old-role weak competencies cleanly.
        filtered_weak = [
            comp
            for comp in weak_competencies
            if comp.startswith(f"{target_role}.") and comp in valid_competencies
        ]
        if role_changed and not filtered_weak:
            filtered_weak = _compute_weak(target_role, sessions, valid_competencies)
        keep_days = days if days is not None else retention_days()
        memory = CandidateMemory(
            candidate_id=str(candidate_id),
            target_role=target_role,
            weak_competencies=filtered_weak,
            sessions=sessions,
            improvement_plan=improvement_plan,
            updated_at=now,
            retention_until=now + keep_days * 86400,
        )
        return self.save(memory, now, valid_competencies)
