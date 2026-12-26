"""Owner-scoped candidate library for saved CVs, target JDs, match results and project notes."""

import json
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Literal
from unicodedata import normalize
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from mocktrics.knowledge.schemas import Competency, Level, Role
from mocktrics.profiling.models import CompetencyProfile

CVFormat = Literal["pdf", "docx", "text"]


class SavedCV(BaseModel):
    cv_id: str
    title: str
    filename: str | None = None
    format: CVFormat
    content_text: str
    char_count: int
    created_at: float
    updated_at: float


class MatchBreakdown(BaseModel):
    score: int = Field(ge=0, le=100)
    matched_competencies: list[str] = Field(default_factory=list)
    missing_competencies: list[str] = Field(default_factory=list)
    matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)
    source: Literal["heuristic", "ai_profile"] = "heuristic"
    summary: str = ""
    profile: CompetencyProfile | None = None


class SavedJob(BaseModel):
    job_id: str
    title: str
    company: str = ""
    role: Role
    target_level: Level
    jd_text: str
    cv_id: str | None = None
    match: MatchBreakdown | None = None
    created_at: float
    updated_at: float


class ProjectNote(BaseModel):
    note_id: str
    title: str
    tech_stack: list[str] = Field(default_factory=list)
    summary: str
    highlights: list[str] = Field(default_factory=list)
    updated_at: float


class ProfileLibraryView(BaseModel):
    cvs: list[SavedCV]
    jobs: list[SavedJob]
    project_notes: list[ProjectNote]
    retention_days: int


_STOPWORDS = {
    "and",
    "the",
    "for",
    "with",
    "from",
    "that",
    "this",
    "have",
    "will",
    "your",
    "work",
    "team",
    "code",
    "experience",
    "kinh",
    "nghiem",
    "cong",
    "viec",
    "trong",
    "nhung",
    "duoc",
    "hoac",
    "theo",
    "bang",
    "nhieu",
    "thanh",
    "phat",
    "trien",
    "ung",
    "dung",
    "he",
    "thong",
    "viet",
    "nam",
}


def _tokens(text: str) -> set[str]:
    folded = normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()
    words = re.findall(r"[a-z0-9][a-z0-9+#._-]{1,24}", folded)
    return {w for w in words if len(w) >= 2 and w not in _STOPWORDS}


def compute_match(
    jd_text: str,
    cv_text: str,
    role: Role,
    competencies: dict[str, Competency],
    *,
    profile: CompetencyProfile | None = None,
) -> MatchBreakdown:
    """Score CV-to-JD alignment deterministically or from a grounded CompetencyProfile."""
    role_comps = {
        cid: comp for cid, comp in competencies.items() if cid.startswith(f"{role}.")
    }
    if profile is not None:
        required = [item.competency_id for item in profile.required_competencies]
        gaps = set(profile.gaps_to_probe)
        matched = [cid for cid in required if cid not in gaps]
        missing = [cid for cid in required if cid in gaps]
        total_weight = sum(item.weight for item in profile.required_competencies) or 1.0
        matched_weight = sum(
            item.weight
            for item in profile.required_competencies
            if item.competency_id not in gaps
        )
        score = max(0, min(100, round((matched_weight / total_weight) * 100)))
        summary = (
            f"Khớp {len(matched)}/{len(required)} năng lực trọng tâm theo phân tích AI."
            if required
            else "Đã phân tích độ khớp theo hồ sơ AI."
        )
        return MatchBreakdown(
            score=score,
            matched_competencies=matched,
            missing_competencies=missing,
            matched_keywords=[],
            missing_keywords=[],
            source="ai_profile",
            summary=summary,
            profile=profile,
        )

    jd_tokens = _tokens(jd_text)
    cv_tokens = _tokens(cv_text)

    matched_comps: list[str] = []
    missing_comps: list[str] = []
    for cid, comp in role_comps.items():
        comp_tokens = _tokens(
            " ".join(
                [
                    comp.name_en,
                    comp.name_vi,
                    *[b for exp in comp.levels.values() for b in exp.behaviors],
                ]
            )
        )
        if not (comp_tokens & jd_tokens):
            continue
        if comp_tokens & cv_tokens:
            matched_comps.append(cid)
        else:
            missing_comps.append(cid)

    overlap = sorted(jd_tokens & cv_tokens)
    missing_kw = sorted(jd_tokens - cv_tokens)[:12]
    kw_ratio = len(overlap) / max(len(jd_tokens), 1)
    comp_total = len(matched_comps) + len(missing_comps)
    comp_ratio = len(matched_comps) / comp_total if comp_total else kw_ratio
    score = max(0, min(100, round((0.6 * comp_ratio + 0.4 * min(kw_ratio * 2.2, 1.0)) * 100)))

    if comp_total:
        summary = (
            f"CV thể hiện {len(matched_comps)}/{comp_total} nhóm năng lực được nhắc trong JD "
            f"và trùng {len(overlap)} từ khóa kỹ thuật."
        )
    else:
        summary = f"CV trùng {len(overlap)} từ khóa kỹ thuật với JD mục tiêu."

    return MatchBreakdown(
        score=score,
        matched_competencies=matched_comps,
        missing_competencies=missing_comps,
        matched_keywords=overlap[:12],
        missing_keywords=missing_kw,
        source="heuristic",
        summary=summary,
        profile=None,
    )


class ProfileLibraryStore:
    def __init__(self, directory: Path):
        self.path = directory / "candidate_profiles.sqlite3"

    @contextmanager
    def _connect(self, now: float):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("""CREATE TABLE IF NOT EXISTS candidate_cvs (
                id TEXT PRIMARY KEY,
                owner TEXT NOT NULL,
                title TEXT NOT NULL,
                filename TEXT,
                format TEXT NOT NULL,
                content_text TEXT NOT NULL,
                raw_b64 TEXT,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                expires REAL NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS candidate_jobs (
                id TEXT PRIMARY KEY,
                owner TEXT NOT NULL,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                role TEXT NOT NULL,
                target_level TEXT NOT NULL,
                jd_text TEXT NOT NULL,
                cv_id TEXT,
                match_json TEXT,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                expires REAL NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS candidate_notes (
                id TEXT PRIMARY KEY,
                owner TEXT NOT NULL,
                title TEXT NOT NULL,
                tech_stack_json TEXT NOT NULL,
                summary TEXT NOT NULL,
                highlights_json TEXT NOT NULL,
                updated_at REAL NOT NULL,
                expires REAL NOT NULL
            )""")
            db.execute("DELETE FROM candidate_cvs WHERE expires <= ?", (now,))
            db.execute("DELETE FROM candidate_jobs WHERE expires <= ?", (now,))
            db.execute("DELETE FROM candidate_notes WHERE expires <= ?", (now,))
            yield db

    def list_all(self, owner: UUID, now: float, retention_days: int) -> ProfileLibraryView:
        owner_str = str(owner)
        with self._connect(now) as db:
            cv_rows = db.execute(
                """SELECT id, title, filename, format, content_text, created_at, updated_at
                FROM candidate_cvs WHERE owner = ? ORDER BY updated_at DESC""",
                (owner_str,),
            ).fetchall()
            job_rows = db.execute(
                """SELECT id, title, company, role, target_level, jd_text, cv_id, match_json,
                created_at, updated_at FROM candidate_jobs WHERE owner = ?
                ORDER BY updated_at DESC""",
                (owner_str,),
            ).fetchall()
            note_rows = db.execute(
                """SELECT id, title, tech_stack_json, summary, highlights_json, updated_at
                FROM candidate_notes WHERE owner = ? ORDER BY updated_at DESC""",
                (owner_str,),
            ).fetchall()

        cvs = [
            SavedCV(
                cv_id=row[0],
                title=row[1],
                filename=row[2],
                format=row[3],
                content_text=row[4],
                char_count=len(row[4]),
                created_at=row[5],
                updated_at=row[6],
            )
            for row in cv_rows
        ]
        jobs = [
            SavedJob(
                job_id=row[0],
                title=row[1],
                company=row[2],
                role=row[3],
                target_level=row[4],
                jd_text=row[5],
                cv_id=row[6],
                match=MatchBreakdown.model_validate_json(row[7]) if row[7] else None,
                created_at=row[8],
                updated_at=row[9],
            )
            for row in job_rows
        ]
        notes = [
            ProjectNote(
                note_id=row[0],
                title=row[1],
                tech_stack=json.loads(row[2]),
                summary=row[3],
                highlights=json.loads(row[4]),
                updated_at=row[5],
            )
            for row in note_rows
        ]
        return ProfileLibraryView(
            cvs=cvs, jobs=jobs, project_notes=notes, retention_days=retention_days
        )

    def create_cv(
        self,
        owner: UUID,
        *,
        title: str,
        filename: str | None,
        fmt: CVFormat,
        content_text: str,
        raw_b64: str | None,
        now: float,
        retention_days: int,
    ) -> SavedCV:
        cv_id = str(uuid4())
        expires = now + retention_days * 86400
        with self._connect(now) as db:
            db.execute(
                """INSERT INTO candidate_cvs
                (id, owner, title, filename, format, content_text, raw_b64, created_at, updated_at, expires)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    cv_id,
                    str(owner),
                    title,
                    filename,
                    fmt,
                    content_text,
                    raw_b64,
                    now,
                    now,
                    expires,
                ),
            )
        return SavedCV(
            cv_id=cv_id,
            title=title,
            filename=filename,
            format=fmt,
            content_text=content_text,
            char_count=len(content_text),
            created_at=now,
            updated_at=now,
        )

    def get_cv(self, owner: UUID, cv_id: str, now: float) -> tuple[SavedCV, str | None] | None:
        with self._connect(now) as db:
            row = db.execute(
                """SELECT id, title, filename, format, content_text, raw_b64, created_at, updated_at
                FROM candidate_cvs WHERE id = ? AND owner = ?""",
                (cv_id, str(owner)),
            ).fetchone()
        if not row:
            return None
        return (
            SavedCV(
                cv_id=row[0],
                title=row[1],
                filename=row[2],
                format=row[3],
                content_text=row[4],
                char_count=len(row[4]),
                created_at=row[6],
                updated_at=row[7],
            ),
            row[5],
        )

    def delete_cv(self, owner: UUID, cv_id: str, now: float) -> bool:
        with self._connect(now) as db:
            db.execute(
                "UPDATE candidate_jobs SET cv_id = NULL WHERE owner = ? AND cv_id = ?",
                (str(owner), cv_id),
            )
            res = db.execute(
                "DELETE FROM candidate_cvs WHERE id = ? AND owner = ?",
                (cv_id, str(owner)),
            )
            return res.rowcount > 0

    def create_job(
        self,
        owner: UUID,
        *,
        title: str,
        company: str,
        role: Role,
        target_level: Level,
        jd_text: str,
        cv_id: str | None,
        match: MatchBreakdown | None,
        now: float,
        retention_days: int,
    ) -> SavedJob:
        job_id = str(uuid4())
        expires = now + retention_days * 86400
        with self._connect(now) as db:
            db.execute(
                """INSERT INTO candidate_jobs
                (id, owner, title, company, role, target_level, jd_text, cv_id, match_json,
                 created_at, updated_at, expires)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    job_id,
                    str(owner),
                    title,
                    company,
                    role,
                    target_level,
                    jd_text,
                    cv_id,
                    match.model_dump_json() if match else None,
                    now,
                    now,
                    expires,
                ),
            )
        return SavedJob(
            job_id=job_id,
            title=title,
            company=company,
            role=role,
            target_level=target_level,
            jd_text=jd_text,
            cv_id=cv_id,
            match=match,
            created_at=now,
            updated_at=now,
        )

    def get_job(self, owner: UUID, job_id: str, now: float) -> SavedJob | None:
        with self._connect(now) as db:
            row = db.execute(
                """SELECT id, title, company, role, target_level, jd_text, cv_id, match_json,
                created_at, updated_at FROM candidate_jobs WHERE id = ? AND owner = ?""",
                (job_id, str(owner)),
            ).fetchone()
        if not row:
            return None
        return SavedJob(
            job_id=row[0],
            title=row[1],
            company=row[2],
            role=row[3],
            target_level=row[4],
            jd_text=row[5],
            cv_id=row[6],
            match=MatchBreakdown.model_validate_json(row[7]) if row[7] else None,
            created_at=row[8],
            updated_at=row[9],
        )

    def update_job_match(
        self,
        owner: UUID,
        job_id: str,
        *,
        cv_id: str | None,
        match: MatchBreakdown,
        now: float,
    ) -> SavedJob | None:
        with self._connect(now) as db:
            res = db.execute(
                """UPDATE candidate_jobs SET cv_id = ?, match_json = ?, updated_at = ?
                WHERE id = ? AND owner = ?""",
                (cv_id, match.model_dump_json(), now, job_id, str(owner)),
            )
            if not res.rowcount:
                return None
        return self.get_job(owner, job_id, now)

    def delete_job(self, owner: UUID, job_id: str, now: float) -> bool:
        with self._connect(now) as db:
            res = db.execute(
                "DELETE FROM candidate_jobs WHERE id = ? AND owner = ?",
                (job_id, str(owner)),
            )
            return res.rowcount > 0

    def upsert_note(
        self,
        owner: UUID,
        *,
        note_id: str | None,
        title: str,
        tech_stack: list[str],
        summary: str,
        highlights: list[str],
        now: float,
        retention_days: int,
    ) -> ProjectNote:
        key = note_id or str(uuid4())
        expires = now + retention_days * 86400
        with self._connect(now) as db:
            db.execute(
                """INSERT INTO candidate_notes
                (id, owner, title, tech_stack_json, summary, highlights_json, updated_at, expires)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    tech_stack_json = excluded.tech_stack_json,
                    summary = excluded.summary,
                    highlights_json = excluded.highlights_json,
                    updated_at = excluded.updated_at,
                    expires = excluded.expires
                WHERE candidate_notes.owner = excluded.owner""",
                (
                    key,
                    str(owner),
                    title,
                    json.dumps(tech_stack, ensure_ascii=False),
                    summary,
                    json.dumps(highlights, ensure_ascii=False),
                    now,
                    expires,
                ),
            )
        return ProjectNote(
            note_id=key,
            title=title,
            tech_stack=tech_stack,
            summary=summary,
            highlights=highlights,
            updated_at=now,
        )

    def delete_note(self, owner: UUID, note_id: str, now: float) -> bool:
        with self._connect(now) as db:
            res = db.execute(
                "DELETE FROM candidate_notes WHERE id = ? AND owner = ?",
                (note_id, str(owner)),
            )
            return res.rowcount > 0
