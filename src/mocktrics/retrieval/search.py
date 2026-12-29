"""Search public records and resolve confidential evidence by exact question ID."""

from functools import partial
from typing import Literal

from psycopg import sql
from pydantic import PositiveInt

from mocktrics.core.permissions import Role, Tool
from mocktrics.core.tools import ToolRunner
from mocktrics.core.trace import Run
from mocktrics.knowledge.schemas import Difficulty, Level, Record, Text
from mocktrics.knowledge.schemas import Role as Job

from .chunks import Chunk
from .encoder import REVISION, Jina, vector_literal
from .postgres import Database, Scope, table
from .ranking import rerank


class Search(Record):
    query: Text
    role: Job
    competency: Text | None = None
    question_type: Literal["technical", "behavioral", "situational"] | None = None
    difficulty: Difficulty | None = None
    limit: PositiveInt = 5


def _fetch_candidates(
    connection,
    request: Search,
    vector: list[float],
    *,
    level: Level | None = None,
    kind: Literal["question", "competency"] = "question",
) -> list[Chunk]:
    conditions = [sql.SQL("profile=%s AND kind=%s AND role=%s")]
    values = [REVISION, kind, request.role]
    for clause, value in [
        ("level=%s", level if kind == "competency" else None),
        ("competency=%s", request.competency),
        ("payload->>'type'=%s", request.question_type),
        ("payload->>'difficulty'=%s", request.difficulty),
    ]:
        if value is not None:
            conditions.append(sql.SQL(clause))
            values.append(str(value))
    statement = sql.SQL("""
        SELECT kind,id,role,level,competency,body,payload FROM {}
        WHERE {} ORDER BY embedding <=> %s::vector, id
    """).format(table(Scope.PUBLIC), sql.SQL(" AND ").join(conditions))
    rows = connection.execute(statement, [*values, vector_literal(vector)])
    return [Chunk(*row) for row in rows]


def ranked(
    db: Database,
    request: Search,
    vector: list[float],
    *,
    level: Level | None = None,
    kind: Literal["question", "competency"] = "question",
) -> list[Chunk]:
    with db.connect(Scope.PUBLIC) as connection:
        candidates = _fetch_candidates(
            connection, request, vector, level=level, kind=kind
        )
    return rerank(request.query, candidates)[: request.limit]


def search(
    db: Database,
    encoder: Jina,
    request: Search,
    *,
    level: Level | None = None,
    kind: Literal["question", "competency"] = "question",
) -> list[Chunk]:
    (vector,) = encoder.encode([request.query], "query")
    return ranked(db, request, vector, level=level, kind=kind)


def search_batch(
    db: Database,
    encoder: Jina,
    requests: list[Search],
    *,
    level: Level | None = None,
    kind: Literal["question", "competency"] = "question",
) -> list[list[Chunk]]:
    """Encode unique queries in one batch and search all requests over one DB connection."""
    if not requests:
        return []
    unique_queries = list(dict.fromkeys(req.query for req in requests))
    encoded = encoder.encode(unique_queries, "query")
    vectors = dict(zip(unique_queries, encoded, strict=True))
    candidate_sets: list[list[Chunk]] = []
    with db.connect(Scope.PUBLIC) as connection:
        for req in requests:
            candidate_sets.append(
                _fetch_candidates(
                    connection, req, vectors[req.query], level=level, kind=kind
                )
            )
    return [
        rerank(req.query, candidates)[: req.limit]
        for req, candidates in zip(requests, candidate_sets, strict=True)
    ]


def _question(db: Database, question_id: str) -> dict:
    with db.connect(Scope.PUBLIC) as connection:
        row = connection.execute(
            "SELECT payload FROM interview.chunks WHERE kind='question' AND id=%s AND profile=%s",
            (question_id, REVISION),
        ).fetchone()
    if not row:
        raise LookupError("Unknown question or stale index")
    return row[0]


def _grading(db: Database, question_id: str) -> dict:
    # Resolve both records in the same snapshot, even during a concurrent refresh.
    with db.connect(Scope.GRADING) as connection:
        row = connection.execute(
            """
            SELECT k.payload, r.payload
            FROM grading.chunks k
            JOIN grading.chunks r ON r.kind='rubric'
                AND r.id=k.payload->>'rubric_id'
                AND r.payload->>'rubric_version'=k.payload->>'rubric_version'
                AND r.competency=k.competency AND r.profile=k.profile
            WHERE k.kind='key' AND k.id=%s AND k.profile=%s
        """,
            (question_id, REVISION),
        ).fetchone()
    if not row:
        raise LookupError("Missing grading records or stale index")
    return {"key": row[0], "rubric": row[1]}


def retrieval_tools(db: Database, encoder: Jina, run: Run, role: Role) -> ToolRunner:
    def questions(**kwargs):
        return [item.payload for item in search(db, encoder, Search(**kwargs))]

    handlers = {Tool.SEARCH: questions, Tool.QUESTION: partial(_question, db)}
    if role == Role.GRADER:
        handlers[Tool.RUBRIC] = partial(_grading, db)
    return ToolRunner(run, role, handlers)
