"""Persistent admin overrides for coding task difficulty and time budgets."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from mocktrics.knowledge.schemas import (
    CODING_DIFFICULTY_MINUTES,
    DIFFICULTIES,
    Difficulty,
    PublicTask,
)


class CodingSettingsStore:
    def __init__(self, directory: Path):
        self.path = directory / "coding_settings.sqlite3"

    @contextmanager
    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS coding_task_settings (
                task_id TEXT PRIMARY KEY,
                difficulty TEXT NOT NULL,
                est_minutes INTEGER NOT NULL
            )""")
            yield db

    def read_all(self) -> dict[str, tuple[Difficulty, int]]:
        if not self.path.exists():
            return {}
        with self._connect() as db:
            rows = db.execute(
                "SELECT task_id, difficulty, est_minutes FROM coding_task_settings"
            ).fetchall()
        result: dict[str, tuple[Difficulty, int]] = {}
        for task_id, difficulty, minutes in rows:
            if difficulty in DIFFICULTIES and isinstance(minutes, int) and minutes > 0:
                result[task_id] = (difficulty, minutes)
        return result

    def save(self, task_id: str, difficulty: Difficulty, est_minutes: int) -> None:
        if difficulty not in DIFFICULTIES or est_minutes < 1 or est_minutes > 60:
            raise ValueError("Invalid coding task settings")
        with self._connect() as db:
            db.execute(
                """INSERT INTO coding_task_settings(task_id, difficulty, est_minutes)
                VALUES (?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    difficulty = excluded.difficulty,
                    est_minutes = excluded.est_minutes""",
                (task_id, difficulty, est_minutes),
            )


def apply_settings(
    directory: Path, tasks: dict[str, PublicTask]
) -> dict[str, PublicTask]:
    """Return coding tasks overlaid with persisted admin difficulty/time settings."""
    overrides = CodingSettingsStore(directory).read_all()
    configured: dict[str, PublicTask] = {}
    for task_id, task in tasks.items():
        if task_id in overrides:
            difficulty, minutes = overrides[task_id]
        else:
            difficulty = task.meta.difficulty
            minutes = task.meta.duration_min
        configured[task_id] = task.model_copy(
            update={
                "meta": task.meta.model_copy(
                    update={"difficulty": difficulty, "est_minutes": minutes}
                )
            }
        )
    return configured


def difficulty_defaults(
    tasks: dict[str, PublicTask],
) -> list[tuple[Difficulty, int, int]]:
    """Return (difficulty, task_count, default_minutes) for each difficulty level."""
    summary: list[tuple[Difficulty, int, int]] = []
    for level in DIFFICULTIES:
        matching = [task for task in tasks.values() if task.meta.difficulty == level]
        if matching:
            minutes = min(task.meta.duration_min for task in matching)
        else:
            minutes = CODING_DIFFICULTY_MINUTES[level]
        summary.append((level, len(matching), minutes))
    return summary
