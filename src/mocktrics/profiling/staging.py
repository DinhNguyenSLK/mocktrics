"""Short-lived, owner-scoped staging for Step 1 redacted CV and cleaned JD."""

import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid4

DEFAULT_TTL_SECONDS = 30 * 60


@dataclass(frozen=True)
class PreparedRecord:
    prepare_id: str
    cleaned_jd: str
    jd_injection: bool
    redacted_cv: str
    redacted_fields: tuple[str, ...]
    cv_injection: bool
    created_at: float
    expires: float


class StagingStore:
    """Persist only sanitized JD and already-redacted CV between Step 1 and Step 2."""

    def __init__(self, directory: Path, *, ttl_seconds: int = DEFAULT_TTL_SECONDS):
        self.path = directory / "profile_staging.sqlite3"
        self.ttl_seconds = ttl_seconds

    @contextmanager
    def _connect(self, now: float):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("""CREATE TABLE IF NOT EXISTS prepared_profiles (
                id TEXT PRIMARY KEY,
                owner TEXT NOT NULL,
                cleaned_jd TEXT NOT NULL,
                jd_injection INTEGER NOT NULL,
                redacted_cv TEXT NOT NULL,
                redacted_fields_json TEXT NOT NULL,
                cv_injection INTEGER NOT NULL,
                created_at REAL NOT NULL,
                expires REAL NOT NULL
            )""")
            db.execute("DELETE FROM prepared_profiles WHERE expires <= ?", (now,))
            yield db

    def save(
        self,
        owner: UUID,
        *,
        cleaned_jd: str,
        jd_injection: bool,
        redacted_cv: str,
        redacted_fields: list[str] | tuple[str, ...],
        cv_injection: bool,
        now: float,
    ) -> PreparedRecord:
        prepare_id = str(uuid4())
        expires = now + self.ttl_seconds
        fields = tuple(sorted(set(redacted_fields)))
        with self._connect(now) as db:
            db.execute(
                """INSERT INTO prepared_profiles
                (id, owner, cleaned_jd, jd_injection, redacted_cv,
                 redacted_fields_json, cv_injection, created_at, expires)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    prepare_id,
                    str(owner),
                    cleaned_jd,
                    int(jd_injection),
                    redacted_cv,
                    json.dumps(list(fields)),
                    int(cv_injection),
                    now,
                    expires,
                ),
            )
        return PreparedRecord(
            prepare_id=prepare_id,
            cleaned_jd=cleaned_jd,
            jd_injection=jd_injection,
            redacted_cv=redacted_cv,
            redacted_fields=fields,
            cv_injection=cv_injection,
            created_at=now,
            expires=expires,
        )

    def get(self, owner: UUID, prepare_id: str, now: float) -> PreparedRecord | None:
        with self._connect(now) as db:
            row = db.execute(
                """SELECT id, cleaned_jd, jd_injection, redacted_cv,
                redacted_fields_json, cv_injection, created_at, expires
                FROM prepared_profiles WHERE id = ? AND owner = ?""",
                (prepare_id, str(owner)),
            ).fetchone()
        if not row:
            return None
        return PreparedRecord(
            prepare_id=row[0],
            cleaned_jd=row[1],
            jd_injection=bool(row[2]),
            redacted_cv=row[3],
            redacted_fields=tuple(json.loads(row[4])),
            cv_injection=bool(row[5]),
            created_at=row[6],
            expires=row[7],
        )

    def update_cv(
        self,
        owner: UUID,
        prepare_id: str,
        *,
        redacted_cv: str,
        cv_injection: bool,
        now: float,
    ) -> PreparedRecord | None:
        with self._connect(now) as db:
            row = db.execute(
                """SELECT id, cleaned_jd, jd_injection, redacted_fields_json,
                cv_injection, created_at, expires
                FROM prepared_profiles WHERE id = ? AND owner = ?""",
                (prepare_id, str(owner)),
            ).fetchone()
            if not row:
                return None
            # Keep injection flag monotonic so manual edits cannot clear an existing flag.
            merged_injection = bool(row[4]) or cv_injection
            db.execute(
                """UPDATE prepared_profiles
                SET redacted_cv = ?, cv_injection = ?
                WHERE id = ? AND owner = ?""",
                (redacted_cv, int(merged_injection), prepare_id, str(owner)),
            )
        return PreparedRecord(
            prepare_id=row[0],
            cleaned_jd=row[1],
            jd_injection=bool(row[2]),
            redacted_cv=redacted_cv,
            redacted_fields=tuple(json.loads(row[3])),
            cv_injection=merged_injection,
            created_at=row[5],
            expires=row[6],
        )

    def delete(self, owner: UUID, prepare_id: str, now: float) -> bool:
        with self._connect(now) as db:
            res = db.execute(
                "DELETE FROM prepared_profiles WHERE id = ? AND owner = ?",
                (prepare_id, str(owner)),
            )
            return res.rowcount > 0
