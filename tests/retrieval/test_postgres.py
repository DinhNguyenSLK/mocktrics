"""Opt in only against an initialized local Mocktrics database."""

import os
from unittest.mock import Mock

import psycopg
import pytest

from mocktrics.core.permissions import Role
from mocktrics.core.trace import Run
from mocktrics.retrieval.encoder import DIMENSION
from mocktrics.retrieval.postgres import Database, Scope
from mocktrics.retrieval.search import Search, ranked, retrieval_tools

pytestmark = pytest.mark.skipif(
    os.getenv("MOCKTRICS_TEST_POSTGRES") != "1",
    reason="requires indexed local pgvector",
)


@pytest.mark.parametrize(
    ("reader", "other"), [(Scope.PUBLIC, Scope.GRADING), (Scope.GRADING, Scope.PUBLIC)]
)
def test_readers_are_isolated(reader, other):
    with Database().connect(reader) as db:
        assert db.execute("SELECT current_user").fetchone()[0] == f"mocktrics_{reader}"
        assert not db.execute(
            "SELECT has_table_privilege(%s,'INSERT,UPDATE,DELETE')",
            (f"{reader}.chunks",),
        ).fetchone()[0]
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute(
                psycopg.sql.SQL("SELECT 1 FROM {}.chunks LIMIT 0").format(
                    psycopg.sql.Identifier(other.value)
                )
            )


def test_exact_filters_and_audited_grading(tmp_path):
    db = Database()
    vector = [1.0] * DIMENSION
    request = Search(
        query="SQL", role="backend", level="intern", competency="backend.database"
    )
    hits = ranked(db, request, vector)
    assert 0 < len(hits) <= 5
    assert all(
        (h.role, h.level, h.competency) == ("backend", "intern", "backend.database")
        for h in hits
    )
    assert not ranked(db, request.model_copy(update={"role": "frontend"}), vector)
    assert len(ranked(db, request, vector, kind="competency")) == 1
    item = hits[0]
    narrow = request.model_copy(
        update={
            "difficulty": item.payload["difficulty"],
            "question_type": item.payload["type"],
        }
    )
    assert item in ranked(db, narrow, vector)
    run = Run(tmp_path)
    interviewer = retrieval_tools(db, Mock(), run, Role.INTERVIEWER)
    assert interviewer.invoke("get_question", question_id=item.key) == item.payload
    grader = retrieval_tools(db, Mock(), run, Role.GRADER)
    grade = grader.invoke("get_rubric", question_id=item.key)
    assert grade["key"]["question_id"] == item.key
    assert grade["rubric"]["competency_id"] == item.competency
    assert (tmp_path / "audit.sqlite3").is_file()
