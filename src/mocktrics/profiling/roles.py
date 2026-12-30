"""Admin settings for candidate role selection, separate from the assessment frameworks."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from mocktrics.knowledge.schemas import ROLES, Role

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class RoleRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    description: Text
    keywords: list[Text]


class RolePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    backend: RoleRule = RoleRule(
        description="Xây dựng dịch vụ máy chủ, API, xử lý nghiệp vụ và cơ sở dữ liệu.",
        keywords=[
            "backend",
            "back-end",
            "back end",
            "Spring Boot",
            "FastAPI",
            "Django",
        ],
    )
    frontend: RoleRule = RoleRule(
        description="Xây dựng giao diện web và tương tác người dùng trên trình duyệt.",
        keywords=[
            "frontend",
            "front-end",
            "front end",
            "React.js",
            "Vue.js",
            "Angular",
        ],
    )

    def rules(self) -> dict[Role, RoleRule]:
        return {role: getattr(self, role) for role in ROLES}

    def active(self) -> dict[Role, RoleRule]:
        return {role: rule for role, rule in self.rules().items() if rule.enabled}


class RoleStore:
    def __init__(self, directory: Path):
        self.path = directory / "profile_roles.sqlite3"

    def read(self) -> RolePolicy:
        if not self.path.exists():
            return RolePolicy()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS policy (payload TEXT NOT NULL)")
            row = db.execute("SELECT payload FROM policy").fetchone()
        return RolePolicy.model_validate_json(row[0]) if row else RolePolicy()

    def save(self, policy: RolePolicy) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS policy (payload TEXT NOT NULL)")
            db.execute("DELETE FROM policy")
            db.execute("INSERT INTO policy VALUES (?)", (policy.model_dump_json(),))
