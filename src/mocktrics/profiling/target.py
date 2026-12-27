"""Candidate-selected assessment target and job description validation."""

from pydantic import BaseModel

from mocktrics.knowledge.schemas import Level, Role

from .privacy import filter_instructions


class Target(BaseModel):
    role: Role
    target_level: Level


class InvalidJob(ValueError):
    pass


def job_content(jd: str) -> tuple[str, bool]:
    text, flagged = filter_instructions(jd)
    if not text.strip():
        raise InvalidJob
    return text, flagged
