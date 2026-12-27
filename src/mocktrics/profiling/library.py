"""Owner-scoped candidate file vault for saved PDF CVs and target JDs."""

import re
import sqlite3
from base64 import b64decode
from binascii import Error as Base64Error
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from unicodedata import normalize
from uuid import UUID, uuid4

from pydantic import BaseModel

from mocktrics.knowledge.schemas import Level, Role

CVFormat = Literal["pdf", "docx", "text"]
JobFormat = Literal["pdf", "txt"]

MEDIA_TYPES: dict[str, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
}


class SavedCV(BaseModel):
    cv_id: str
    title: str
    filename: str | None = None
    format: CVFormat
    size_bytes: int = 0
    has_file: bool = False
    content_text: str
    char_count: int
    created_at: float
    updated_at: float


class SavedJob(BaseModel):
    job_id: str
    title: str
    company: str = ""
    role: Role
    target_level: Level
    filename: str
    format: JobFormat = "txt"
    size_bytes: int = 0
    has_file: bool = True
    jd_text: str
    created_at: float
    updated_at: float


class ProfileLibraryView(BaseModel):
    cvs: list[SavedCV]
    jobs: list[SavedJob]
    retention_days: int


@dataclass(frozen=True)
class StoredFile:
    filename: str
    media_type: str
    content: bytes
    fmt: str


def safe_filename(name: str | None, fallback_stem: str, ext: str) -> str:
    """Return a display-safe filename ending with the expected extension."""
    suffix = f".{ext.lstrip('.').lower()}"
    raw = (name or "").replace("\\", "/").split("/")[-1]
    cleaned = re.sub(r"[\x00-\x1f\x7f\"<>|:*?]+", "", raw).strip(" .")
    if cleaned:
        stem = cleaned[: -len(suffix)] if cleaned.lower().endswith(suffix) else cleaned
        stem = stem.strip(" .")[:140]
        if stem:
            return f"{stem}{suffix}"
    folded = (
        normalize("NFKD", fallback_stem)
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )
    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")[:80] or "document"
    return f"{slug}{suffix}"


def _table_columns(db: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in db.execute(f"PRAGMA table_info({table})").fetchall()}


class ProfileLibraryStore:
    def __init__(self, directory: Path):
        self.path = directory / "candidate_profiles.sqlite3"
        self.files_root = directory / "profile_files"

    def _resolve(self, rel_path: str | None) -> Path | None:
        if not rel_path:
            return None
        root = self.files_root.resolve()
        target = (self.files_root / rel_path).resolve()
        if not target.is_relative_to(root):
            return None
        return target

    def _write_file(self, rel_path: str, data: bytes) -> None:
        target = self._resolve(rel_path)
        if target is None:
            raise ValueError("Invalid vault file path.")
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(f"{target.suffix}.tmp-{uuid4().hex[:8]}")
        try:
            temp.write_bytes(data)
            temp.replace(target)
        except OSError:
            temp.unlink(missing_ok=True)
            raise

    def _unlink_file(self, rel_path: str | None) -> None:
        target = self._resolve(rel_path)
        if target is not None:
            target.unlink(missing_ok=True)

    def _file_exists(self, rel_path: str | None) -> bool:
        target = self._resolve(rel_path)
        return bool(target is not None and target.is_file())

    def _ensure_schema(self, db: sqlite3.Connection) -> None:
        db.execute("""CREATE TABLE IF NOT EXISTS candidate_cvs (
            id TEXT PRIMARY KEY,
            owner TEXT NOT NULL,
            title TEXT NOT NULL,
            filename TEXT,
            format TEXT NOT NULL,
            file_path TEXT,
            size_bytes INTEGER NOT NULL DEFAULT 0,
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
            filename TEXT,
            format TEXT NOT NULL DEFAULT 'txt',
            file_path TEXT,
            size_bytes INTEGER NOT NULL DEFAULT 0,
            jd_text TEXT NOT NULL,
            cv_id TEXT,
            match_json TEXT,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            expires REAL NOT NULL
        )""")
        # Migrate pre-existing SQLite vaults without dropping candidate records.
        cv_cols = _table_columns(db, "candidate_cvs")
        if "file_path" not in cv_cols:
            db.execute("ALTER TABLE candidate_cvs ADD COLUMN file_path TEXT")
        if "size_bytes" not in cv_cols:
            db.execute(
                "ALTER TABLE candidate_cvs ADD COLUMN size_bytes INTEGER NOT NULL DEFAULT 0"
            )
        job_cols = _table_columns(db, "candidate_jobs")
        if "filename" not in job_cols:
            db.execute("ALTER TABLE candidate_jobs ADD COLUMN filename TEXT")
        if "format" not in job_cols:
            db.execute(
                "ALTER TABLE candidate_jobs ADD COLUMN format TEXT NOT NULL DEFAULT 'txt'"
            )
        if "file_path" not in job_cols:
            db.execute("ALTER TABLE candidate_jobs ADD COLUMN file_path TEXT")
        if "size_bytes" not in job_cols:
            db.execute(
                "ALTER TABLE candidate_jobs ADD COLUMN size_bytes INTEGER NOT NULL DEFAULT 0"
            )

    @contextmanager
    def _connect(self, now: float):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        expired_paths: list[str] = []
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            self._ensure_schema(db)
            expired_paths.extend(
                row[0]
                for row in db.execute(
                    "SELECT file_path FROM candidate_cvs WHERE expires <= ? AND file_path IS NOT NULL",
                    (now,),
                ).fetchall()
            )
            expired_paths.extend(
                row[0]
                for row in db.execute(
                    "SELECT file_path FROM candidate_jobs WHERE expires <= ? AND file_path IS NOT NULL",
                    (now,),
                ).fetchall()
            )
            db.execute("DELETE FROM candidate_cvs WHERE expires <= ?", (now,))
            db.execute("DELETE FROM candidate_jobs WHERE expires <= ?", (now,))
            # Honor retention for legacy records without creating a notes table.
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='candidate_notes'"
            ).fetchone():
                db.execute("DELETE FROM candidate_notes WHERE expires <= ?", (now,))
            yield db
        for rel_path in expired_paths:
            self._unlink_file(rel_path)

    def _cv_from_row(self, row: tuple) -> SavedCV:
        (
            cv_id,
            title,
            filename,
            fmt,
            file_path,
            size_bytes,
            content_text,
            has_legacy_b64,
            created_at,
            updated_at,
        ) = row
        on_disk = self._file_exists(file_path)
        resolved_size = int(size_bytes or 0)
        if on_disk and not resolved_size:
            target = self._resolve(file_path)
            if target is not None:
                resolved_size = target.stat().st_size
        return SavedCV(
            cv_id=cv_id,
            title=title,
            filename=filename,
            format=fmt,
            size_bytes=resolved_size,
            has_file=on_disk or bool(has_legacy_b64),
            content_text=content_text,
            char_count=len(content_text),
            created_at=created_at,
            updated_at=updated_at,
        )

    def _job_from_row(self, row: tuple) -> SavedJob:
        (
            job_id,
            title,
            company,
            role,
            target_level,
            filename,
            fmt,
            file_path,
            size_bytes,
            jd_text,
            created_at,
            updated_at,
        ) = row
        job_fmt: JobFormat = "pdf" if fmt == "pdf" else "txt"
        on_disk = self._file_exists(file_path)
        resolved_size = int(size_bytes or 0)
        if not resolved_size:
            if on_disk:
                target = self._resolve(file_path)
                if target is not None:
                    resolved_size = target.stat().st_size
            elif job_fmt == "txt":
                resolved_size = len(jd_text.encode("utf-8"))
        return SavedJob(
            job_id=job_id,
            title=title,
            company=company,
            role=role,
            target_level=target_level,
            filename=safe_filename(filename, title, job_fmt),
            format=job_fmt,
            size_bytes=resolved_size,
            has_file=on_disk or job_fmt == "txt",
            jd_text=jd_text,
            created_at=created_at,
            updated_at=updated_at,
        )

    def list_all(
        self, owner: UUID, now: float, retention_days: int
    ) -> ProfileLibraryView:
        owner_str = str(owner)
        with self._connect(now) as db:
            cv_rows = db.execute(
                """SELECT id, title, filename, format, file_path, size_bytes, content_text,
                raw_b64 IS NOT NULL, created_at, updated_at
                FROM candidate_cvs WHERE owner = ? ORDER BY updated_at DESC""",
                (owner_str,),
            ).fetchall()
            job_rows = db.execute(
                """SELECT id, title, company, role, target_level, filename, format,
                file_path, size_bytes, jd_text, created_at, updated_at
                FROM candidate_jobs WHERE owner = ? ORDER BY updated_at DESC""",
                (owner_str,),
            ).fetchall()

        return ProfileLibraryView(
            cvs=[self._cv_from_row(row) for row in cv_rows],
            jobs=[self._job_from_row(row) for row in job_rows],
            retention_days=retention_days,
        )

    def create_cv(
        self,
        owner: UUID,
        *,
        title: str,
        filename: str | None,
        content_text: str,
        file_bytes: bytes,
        now: float,
        retention_days: int,
    ) -> SavedCV:
        cv_id = str(uuid4())
        expires = now + retention_days * 86400
        clean_name = safe_filename(filename, title, "pdf")
        rel_path = f"{owner}/cvs/{cv_id}.pdf"
        self._write_file(rel_path, file_bytes)
        try:
            with self._connect(now) as db:
                db.execute(
                    """INSERT INTO candidate_cvs
                    (id, owner, title, filename, format, file_path, size_bytes,
                     content_text, raw_b64, created_at, updated_at, expires)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?)""",
                    (
                        cv_id,
                        str(owner),
                        title,
                        clean_name,
                        "pdf",
                        rel_path,
                        len(file_bytes),
                        content_text,
                        now,
                        now,
                        expires,
                    ),
                )
        except Exception:
            self._unlink_file(rel_path)
            raise
        return SavedCV(
            cv_id=cv_id,
            title=title,
            filename=clean_name,
            format="pdf",
            size_bytes=len(file_bytes),
            has_file=True,
            content_text=content_text,
            char_count=len(content_text),
            created_at=now,
            updated_at=now,
        )

    def get_cv(self, owner: UUID, cv_id: str, now: float) -> SavedCV | None:
        with self._connect(now) as db:
            row = db.execute(
                """SELECT id, title, filename, format, file_path, size_bytes, content_text,
                raw_b64 IS NOT NULL, created_at, updated_at
                FROM candidate_cvs WHERE id = ? AND owner = ?""",
                (cv_id, str(owner)),
            ).fetchone()
        return self._cv_from_row(row) if row else None

    def read_cv_file(self, owner: UUID, cv_id: str, now: float) -> StoredFile | None:
        with self._connect(now) as db:
            row = db.execute(
                """SELECT title, filename, format, file_path, raw_b64
                FROM candidate_cvs WHERE id = ? AND owner = ?""",
                (cv_id, str(owner)),
            ).fetchone()
        if not row:
            return None
        title, filename, fmt, file_path, raw_b64 = row
        if fmt not in {"pdf", "docx"}:
            return None
        content: bytes | None = None
        target = self._resolve(file_path)
        if target is not None and target.is_file():
            content = target.read_bytes()
        elif raw_b64:
            try:
                content = b64decode(raw_b64, validate=True)
            except (Base64Error, ValueError):
                return None
        if not content:
            return None
        return StoredFile(
            filename=safe_filename(filename, title, fmt),
            media_type=MEDIA_TYPES[fmt],
            content=content,
            fmt=fmt,
        )

    def delete_cv(self, owner: UUID, cv_id: str, now: float) -> bool:
        rel_path: str | None = None
        deleted = False
        with self._connect(now) as db:
            row = db.execute(
                "SELECT file_path FROM candidate_cvs WHERE id = ? AND owner = ?",
                (cv_id, str(owner)),
            ).fetchone()
            if row:
                rel_path = row[0]
            res = db.execute(
                "DELETE FROM candidate_cvs WHERE id = ? AND owner = ?",
                (cv_id, str(owner)),
            )
            deleted = res.rowcount > 0
        if deleted:
            self._unlink_file(rel_path)
        return deleted

    def create_job(
        self,
        owner: UUID,
        *,
        title: str,
        company: str,
        role: Role,
        target_level: Level,
        filename: str | None,
        fmt: JobFormat,
        jd_text: str,
        file_bytes: bytes,
        now: float,
        retention_days: int,
    ) -> SavedJob:
        job_id = str(uuid4())
        expires = now + retention_days * 86400
        clean_name = safe_filename(filename, title, fmt)
        rel_path = f"{owner}/jds/{job_id}.{fmt}"
        self._write_file(rel_path, file_bytes)
        try:
            with self._connect(now) as db:
                db.execute(
                    """INSERT INTO candidate_jobs
                    (id, owner, title, company, role, target_level, filename, format,
                     file_path, size_bytes, jd_text, cv_id, match_json,
                     created_at, updated_at, expires)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?)""",
                    (
                        job_id,
                        str(owner),
                        title,
                        company,
                        role,
                        target_level,
                        clean_name,
                        fmt,
                        rel_path,
                        len(file_bytes),
                        jd_text,
                        now,
                        now,
                        expires,
                    ),
                )
        except Exception:
            self._unlink_file(rel_path)
            raise
        return SavedJob(
            job_id=job_id,
            title=title,
            company=company,
            role=role,
            target_level=target_level,
            filename=clean_name,
            format=fmt,
            size_bytes=len(file_bytes),
            has_file=True,
            jd_text=jd_text,
            created_at=now,
            updated_at=now,
        )

    def get_job(self, owner: UUID, job_id: str, now: float) -> SavedJob | None:
        with self._connect(now) as db:
            row = db.execute(
                """SELECT id, title, company, role, target_level, filename, format,
                file_path, size_bytes, jd_text, created_at, updated_at
                FROM candidate_jobs WHERE id = ? AND owner = ?""",
                (job_id, str(owner)),
            ).fetchone()
        return self._job_from_row(row) if row else None

    def read_job_file(self, owner: UUID, job_id: str, now: float) -> StoredFile | None:
        with self._connect(now) as db:
            row = db.execute(
                """SELECT title, filename, format, file_path, jd_text
                FROM candidate_jobs WHERE id = ? AND owner = ?""",
                (job_id, str(owner)),
            ).fetchone()
        if not row:
            return None
        title, filename, fmt, file_path, jd_text = row
        job_fmt: JobFormat = "pdf" if fmt == "pdf" else "txt"
        content: bytes | None = None
        target = self._resolve(file_path)
        if target is not None and target.is_file():
            content = target.read_bytes()
        elif job_fmt == "txt" and jd_text:
            content = jd_text.encode("utf-8")
        if not content:
            return None
        return StoredFile(
            filename=safe_filename(filename, title, job_fmt),
            media_type=MEDIA_TYPES[job_fmt],
            content=content,
            fmt=job_fmt,
        )

    def delete_job(self, owner: UUID, job_id: str, now: float) -> bool:
        rel_path: str | None = None
        deleted = False
        with self._connect(now) as db:
            row = db.execute(
                "SELECT file_path FROM candidate_jobs WHERE id = ? AND owner = ?",
                (job_id, str(owner)),
            ).fetchone()
            if row:
                rel_path = row[0]
            res = db.execute(
                "DELETE FROM candidate_jobs WHERE id = ? AND owner = ?",
                (job_id, str(owner)),
            )
            deleted = res.rowcount > 0
        if deleted:
            self._unlink_file(rel_path)
        return deleted
