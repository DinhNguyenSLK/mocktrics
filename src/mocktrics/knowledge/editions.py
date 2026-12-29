"""Immutable editions. Public readers never open a private table."""

from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel, SecretStr

from mocktrics.grading.validation import checked_pair
from mocktrics.retrieval.postgres import Database, Scope

from .schemas import Question, QuestionKey, Rubric


class Editor(Database):
    editor_password: SecretStr

    def writer(self):
        return psycopg.connect(
            host=self.host,
            port=self.port,
            dbname="mocktrics",
            user="mocktrics_editor",
            password=self.editor_password.get_secret_value(),
            connect_timeout=10,
        )


class Edition(BaseModel):
    revision: int
    questions: list[Question]
    keys: dict[str, QuestionKey]
    rubrics: dict[str, Rubric]

    def check_links(self) -> None:
        if set(self.keys) != {q.question_id for q in self.questions}:
            raise ValueError("Unlinked question")
        for q in self.questions:
            key = self.keys[q.question_id]
            rubric = self.rubrics[key.rubric_id]
            if key.rubric_version != rubric.rubric_version:
                raise ValueError("Incompatible rubric version")
            checked_pair(
                {"key": key.model_dump(), "rubric": rubric.model_dump()},
                q.role,
                q.competency_id,
                q.question_id,
            )


def published() -> tuple[int, list[Question]]:
    with Database().connect(Scope.PUBLIC) as db:
        revision, questions = db.execute(
            "SELECT revision,questions FROM interview.editions ORDER BY revision DESC LIMIT 1"
        ).fetchone()
    return revision, [Question.model_validate(item) for item in questions]


def public_revision(revision: int) -> list[Question]:
    with Database().connect(Scope.PUBLIC) as db:
        row = db.execute(
            "SELECT questions FROM interview.editions WHERE revision=%s", (revision,)
        ).fetchone()
    if not row:
        raise LookupError("Missing archived public edition")
    return [Question.model_validate(item) for item in row[0]]


def current() -> Edition:
    revision, questions = published()
    with Database().connect(Scope.GRADING) as db:
        keys, rubrics = db.execute(
            "SELECT keys,rubrics FROM grading.editions WHERE revision=%s", (revision,)
        ).fetchone()
    return Edition(revision=revision, questions=questions, keys=keys, rubrics=rubrics)


def lookup(revision: int, question_id: str) -> dict:
    with Database().connect(Scope.GRADING) as db:
        row = db.execute(
            """SELECT keys->%s::text, rubrics->(keys->%s::text->>'rubric_id')
            FROM grading.editions WHERE revision=%s""",
            (question_id, question_id, revision),
        ).fetchone()
    if not row or not all(row):
        raise LookupError("Missing archived grading data")
    return {"key": row[0], "rubric": row[1]}


def append(db: psycopg.Connection, edition: Edition, actor: UUID | None) -> None:
    edition.check_links()
    data = edition.model_dump(mode="json")
    revision = edition.revision + 1
    db.execute(
        "INSERT INTO interview.editions(revision,questions,actor) VALUES (%s,%s,%s)",
        (revision, Jsonb(data["questions"]), actor),
    )
    db.execute(
        "INSERT INTO grading.editions(revision,keys,rubrics) VALUES (%s,%s,%s)",
        (revision, Jsonb(data["keys"]), Jsonb(data["rubrics"])),
    )
