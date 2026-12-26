"""Owner-scoped SQLite snapshots with optimistic turn checks."""

import json
import logging
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import UUID

from mocktrics.knowledge.schemas import upgrade_question

from .lifecycle import TurnConflict
from .models import InterviewState


class MissingInterview(LookupError):
    pass


def _restore(raw: str) -> InterviewState:
    snapshot = json.loads(raw)
    for section in snapshot["plan"]["sections"]:
        section["questions"] = [upgrade_question(q) for q in section["questions"]]
    return InterviewState.model_validate_json(json.dumps(snapshot))


class InterviewStore:
    def __init__(self, directory: Path):
        self.path = directory / "interviews.sqlite3"

    @contextmanager
    def _connect(self, now: float):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("""CREATE TABLE IF NOT EXISTS interviews (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, expires REAL NOT NULL,
                version INTEGER NOT NULL, state TEXT NOT NULL
            )""")
            db.execute("DELETE FROM interviews WHERE expires <= ?", (now,))
            yield db

    def purge(self, now: float) -> int:
        with self._connect(now) as db:
            return db.total_changes

    def practice_history(
        self, owner: UUID, now: float
    ) -> list[tuple[UUID, InterviewState]]:
        with self._connect(now) as db:
            rows = db.execute(
                """SELECT id,state FROM interviews WHERE owner=?
                AND json_extract(state,'$.bank_revision') IS NOT NULL
                ORDER BY json_extract(state,'$.consent_at') DESC""",
                (str(owner),),
            ).fetchall()
        return [(UUID(key), _restore(raw)) for key, raw in rows]

    def delete(self, key: UUID, owner: UUID, now: float) -> None:
        with self._connect(now) as db:
            result = db.execute(
                "DELETE FROM interviews WHERE id=? AND owner=?", (str(key), str(owner))
            )
        if not result.rowcount:
            raise MissingInterview

    def create(self, key: UUID, owner: UUID, state: InterviewState, days: int) -> None:
        with self._connect(state.consent_at) as db:
            db.execute(
                "INSERT INTO interviews VALUES (?, ?, ?, 0, ?)",
                (
                    str(key),
                    str(owner),
                    state.consent_at + days * 86400,
                    state.model_dump_json(),
                ),
            )

    def read(self, key: UUID, owner: UUID, now: float) -> InterviewState:
        with self._connect(now) as db:
            row = db.execute(
                "SELECT state,version,expires FROM interviews WHERE id=? AND owner=?",
                (str(key), str(owner)),
            ).fetchone()
        if row is None:
            logging.getLogger(__name__).warning(
                "Interview access denied or unavailable"
            )
            raise MissingInterview
        state = _restore(row[0])
        state.version, state.retention_until = row[1:]
        return state

    def update(self, key: UUID, owner: UUID, state: InterviewState, now: float) -> None:
        with self._connect(now) as db:
            result = db.execute(
                "UPDATE interviews SET state=?, version=version+1 WHERE id=? AND owner=? AND version=?",
                (
                    state.model_dump_json(),
                    str(key),
                    str(owner),
                    state.version,
                ),
            )
        if not result.rowcount:
            raise TurnConflict
        state.version += 1
