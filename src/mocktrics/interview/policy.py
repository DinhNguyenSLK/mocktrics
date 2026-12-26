"""Persistent per-level policy configuration for the interview agent."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from time import time

from pydantic import BaseModel, Field, model_validator

from mocktrics.knowledge.schemas import Level


class LevelPolicy(BaseModel):
    level: Level
    easy_ratio: int = Field(ge=0, le=100, strict=True)
    medium_ratio: int = Field(ge=0, le=100, strict=True)
    hard_ratio: int = Field(ge=0, le=100, strict=True)
    default_duration_min: int = Field(ge=5, le=180, strict=True)
    max_duration_min: int = Field(ge=10, le=180, strict=True)
    max_follow_ups: int = Field(ge=0, le=5, strict=True)
    hint_threshold: int = Field(ge=1, le=5, strict=True)
    coding_budget_min: int = Field(ge=0, le=60, strict=True)

    @model_validator(mode="after")
    def check_consistency(self) -> "LevelPolicy":
        if self.easy_ratio + self.medium_ratio + self.hard_ratio != 100:
            raise ValueError("Tổng tỷ lệ độ khó phải bằng 100%.")
        if self.default_duration_min > self.max_duration_min:
            raise ValueError("Thời lượng mặc định không được lớn hơn giới hạn tối đa.")
        return self


class AgentPolicy(BaseModel):
    intern: LevelPolicy
    junior: LevelPolicy
    updated_at: float | None = None

    def for_level(self, level: Level) -> LevelPolicy:
        return self.intern if level == "intern" else self.junior


def default_policy() -> AgentPolicy:
    return AgentPolicy(
        intern=LevelPolicy(
            level="intern",
            easy_ratio=50,
            medium_ratio=40,
            hard_ratio=10,
            default_duration_min=30,
            max_duration_min=90,
            max_follow_ups=2,
            hint_threshold=1,
            coding_budget_min=5,
        ),
        junior=LevelPolicy(
            level="junior",
            easy_ratio=20,
            medium_ratio=50,
            hard_ratio=30,
            default_duration_min=45,
            max_duration_min=120,
            max_follow_ups=2,
            hint_threshold=1,
            coding_budget_min=10,
        ),
        updated_at=None,
    )


class AgentPolicyStore:
    def __init__(self, directory: Path):
        self.path = directory / "agent_policy.sqlite3"

    @contextmanager
    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS agent_policy (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                payload TEXT NOT NULL,
                updated_at REAL NOT NULL
            )""")
            yield db

    def read(self) -> AgentPolicy:
        if not self.path.exists():
            return default_policy()
        with self._connect() as db:
            row = db.execute(
                "SELECT payload, updated_at FROM agent_policy WHERE id = 1"
            ).fetchone()
        if not row:
            return default_policy()
        data = json.loads(row[0])
        data["updated_at"] = row[1]
        return AgentPolicy.model_validate(data)

    def save(self, policy: AgentPolicy, now: float | None = None) -> AgentPolicy:
        stamp = time() if now is None else now
        stored = policy.model_copy(update={"updated_at": stamp})
        payload = stored.model_dump_json(exclude={"updated_at"})
        with self._connect() as db:
            db.execute(
                """INSERT INTO agent_policy(id, payload, updated_at)
                VALUES (1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    payload = excluded.payload,
                    updated_at = excluded.updated_at""",
                (payload, stamp),
            )
        return stored
