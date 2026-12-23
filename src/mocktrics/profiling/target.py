"""Resolve the hiring target exclusively from the JD and staff clarification."""

import re

from pydantic import BaseModel

from mocktrics.knowledge.schemas import Level, Role


class Target(BaseModel):
    role: Role | None = None
    target_level: Level | None = None


class UnsupportedTarget(ValueError):
    pass


def resolve(jd: str, choice: Target) -> Target:
    text = " ".join(jd.lower().split())
    if re.search(
        r"\b(senior|middle|mid(?:[- ]?level)?|sr|lead developer|cao cấp|trung cấp)\b",
        text,
    ):
        raise UnsupportedTarget
    roles = [
        key
        for key, pattern in {
            "backend": r"\bback[- ]?end\b",
            "frontend": r"\bfront[- ]?end\b",
        }.items()
        if re.search(pattern, text)
    ]
    levels = [
        key
        for key, pattern in {
            "intern": r"\b(intern(ship)?|thực tập( sinh)?)\b",
            "junior": r"\b(junior|jr)\b",
        }.items()
        if re.search(pattern, text)
    ]
    return Target(
        role=roles[0] if len(roles) == 1 else choice.role,
        target_level=levels[0] if len(levels) == 1 else choice.target_level,
    )
