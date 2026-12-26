"""Persistent admin overrides and full task definitions for coding exercises."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from mocktrics.knowledge.files import children, read_cases, read_text, section
from mocktrics.knowledge.schemas import (
    CODING_DIFFICULTY_MINUTES,
    DIFFICULTIES,
    Case,
    Difficulty,
    HiddenCase,
    Limits,
    PublicTask,
    Task,
)


class StoredCodingTask(BaseModel):
    task_id: str
    title: str
    language: Literal["python", "javascript"]
    entrypoint: str
    difficulty: Difficulty
    est_minutes: int = Field(ge=1, le=60)
    statement: str
    starter_code: str
    driver_code: str = ""
    public_tests: list[Case] = Field(min_length=1)
    hidden_tests: list[HiddenCase] = Field(default_factory=list)
    reference_solution: str = ""
    discussion_prompts: list[str] = Field(default_factory=list)
    published: bool = True
    verified_at: float | None = None
    is_custom: bool = False


def default_driver_code(language: Literal["python", "javascript"]) -> str:
    runner = "runner.py" if language == "python" else "runner.cjs"
    path = Path(__file__).with_name(runner)
    return path.read_text(encoding="utf-8") if path.exists() else ""


def load_private_task_assets(
    root: Path, task: PublicTask
) -> tuple[list[HiddenCase], str]:
    """Read hidden test cases and reference solution from the private corpus tree."""
    try:
        private = section(root, "private")
        folders = children(section(private, "coding_tasks"))
        folder = folders.get(task.meta.task_id)
        if folder is None:
            return [], ""
        files = children(folder)
        hidden = (
            read_cases(files["hidden_tests.json"], HiddenCase)
            if "hidden_tests.json" in files
            else []
        )
        sol_name = f"reference_solution.{task.meta.extension}"
        solution = read_text(files[sol_name]) if sol_name in files else ""
        return hidden, solution
    except (OSError, ValueError):
        return [], ""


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
            db.execute("""CREATE TABLE IF NOT EXISTS coding_task_records (
                task_id TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                is_custom INTEGER NOT NULL DEFAULT 0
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
            row = db.execute(
                "SELECT payload FROM coding_task_records WHERE task_id = ?",
                (task_id,),
            ).fetchone()
            if row:
                data = json.loads(row[0])
                data["difficulty"] = difficulty
                data["est_minutes"] = est_minutes
                db.execute(
                    "UPDATE coding_task_records SET payload = ? WHERE task_id = ?",
                    (json.dumps(data, ensure_ascii=False), task_id),
                )

    def read_records(self) -> dict[str, StoredCodingTask]:
        if not self.path.exists():
            return {}
        with self._connect() as db:
            rows = db.execute(
                "SELECT task_id, payload, is_custom FROM coding_task_records"
            ).fetchall()
        records: dict[str, StoredCodingTask] = {}
        for task_id, raw, is_custom in rows:
            try:
                item = StoredCodingTask.model_validate_json(raw)
                item.is_custom = bool(is_custom)
                records[task_id] = item
            except ValueError:
                continue
        return records

    def save_record(self, record: StoredCodingTask) -> StoredCodingTask:
        with self._connect() as db:
            db.execute(
                """INSERT INTO coding_task_records(task_id, payload, is_custom)
                VALUES (?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    payload = excluded.payload,
                    is_custom = excluded.is_custom""",
                (
                    record.task_id,
                    record.model_dump_json(),
                    1 if record.is_custom else 0,
                ),
            )
            db.execute(
                """INSERT INTO coding_task_settings(task_id, difficulty, est_minutes)
                VALUES (?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    difficulty = excluded.difficulty,
                    est_minutes = excluded.est_minutes""",
                (record.task_id, record.difficulty, record.est_minutes),
            )
        return record

    def mark_verified(self, task_id: str, verified_at: float) -> None:
        records = self.read_records()
        existing = records.get(task_id)
        if existing:
            self.save_record(existing.model_copy(update={"verified_at": verified_at}))


def merged_admin_tasks(
    directory: Path,
    base_tasks: dict[str, PublicTask],
    knowledge_root: Path = Path("data/knowledge"),
) -> dict[str, StoredCodingTask]:
    """Return full admin view combining corpus tasks (public + private) with overrides."""
    store = CodingSettingsStore(directory)
    simple = store.read_all()
    records = store.read_records()
    merged: dict[str, StoredCodingTask] = {}

    for task_id, task in base_tasks.items():
        if task_id in records:
            item = records[task_id]
        else:
            hidden, solution = load_private_task_assets(knowledge_root, task)
            difficulty, minutes = simple.get(
                task_id, (task.meta.difficulty, task.meta.duration_min)
            )
            item = StoredCodingTask(
                task_id=task.meta.task_id,
                title=task.meta.title,
                language=task.meta.language,
                entrypoint=task.meta.entrypoint,
                difficulty=difficulty,
                est_minutes=minutes,
                statement=task.statement,
                starter_code=task.starter,
                driver_code=default_driver_code(task.meta.language),
                public_tests=task.tests,
                hidden_tests=hidden,
                reference_solution=solution,
                discussion_prompts=list(task.meta.discussion_prompts),
                published=True,
                verified_at=None,
                is_custom=False,
            )
        merged[task_id] = item

    for task_id, record in records.items():
        if task_id not in merged:
            merged[task_id] = record

    return merged


def _to_public_task(record: StoredCodingTask) -> PublicTask:
    prompts = record.discussion_prompts or [
        "Giải thích độ phức tạp thời gian và bộ nhớ của lời giải."
    ]
    return PublicTask(
        meta=Task(
            task_id=record.task_id,
            title=record.title,
            difficulty=record.difficulty,
            est_minutes=record.est_minutes,
            language=record.language,
            entrypoint=record.entrypoint,
            limits=Limits(time_s_per_test=10, memory_mb=256, network=False),
            public_tests="public_tests.json",
            discussion_prompts=prompts,
        ),
        statement=record.statement,
        starter=record.starter_code,
        tests=record.public_tests,
    )


def apply_settings(
    directory: Path, tasks: dict[str, PublicTask], *, include_unpublished: bool = False
) -> dict[str, PublicTask]:
    """Return coding tasks overlaid with persisted admin difficulty/time and custom tasks."""
    store = CodingSettingsStore(directory)
    overrides = store.read_all()
    records = store.read_records()
    configured: dict[str, PublicTask] = {}

    for task_id, task in tasks.items():
        if task_id in records:
            rec = records[task_id]
            if not include_unpublished and not rec.published:
                continue
            configured[task_id] = _to_public_task(rec)
            continue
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

    for task_id, rec in records.items():
        if task_id not in configured and (include_unpublished or rec.published):
            configured[task_id] = _to_public_task(rec)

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
