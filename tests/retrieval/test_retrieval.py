import math
from pathlib import Path
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from mocktrics.core.permissions import Role, Tool
from mocktrics.core.trace import Run
from mocktrics.knowledge import load_public
from mocktrics.retrieval.chunks import Chunk, grading_chunks, public_chunks
from mocktrics.retrieval.encoder import DIMENSION, vector_literal
from mocktrics.retrieval.ranking import rerank
from mocktrics.retrieval.search import Search, retrieval_tools


def test_complete_chunks_and_isolation():
    root = Path("data/knowledge")
    catalog = load_public(root)
    public = list(public_chunks(catalog))
    private = list(grading_chunks(root, catalog))
    assert len(public) == len(catalog.questions) + 2 * len(catalog.competencies)
    assert len(private) == len(catalog.questions) + len(catalog.competencies)
    assert {c.kind for c in private} == {"key", "rubric"}
    assert {c.kind for c in public} == {"question", "competency"}
    for chunk in public:
        assert (
            not {"expected_signals", "hidden_tests", "rubric_id"} & chunk.payload.keys()
        )
        if chunk.kind == "question":
            q = catalog.questions[chunk.key]
            assert all(hint in chunk.body for hint in q.follow_up_hints)
            assert chunk.body.startswith(q.text)


@pytest.mark.parametrize(
    "values", [[], [0.0] * DIMENSION, [math.nan] * DIMENSION, [math.inf] * DIMENSION]
)
def test_reject_invalid_vectors(values):
    with pytest.raises(ValueError):
        vector_literal(values)


def test_rank_fusion_prefers_matching_document_and_preserves_ties():
    first = Chunk("question", "a", "backend", "intern", "test", "Unit tests", {})
    second = Chunk("question", "b", "backend", "intern", "test", "Thiết kế API", {})
    assert rerank("thiết kế", [first, second]) == [second, first]
    assert rerank("unknown", [first, second]) == [first, second]
    assert rerank("API", []) == []


@pytest.mark.parametrize(
    "change",
    [
        {"role": "data_analyst"},
        {"level": "middle"},
        {"limit": 0},
        {"query": " "},
        {"language": "en"},
        {"scope": "grading"},
        {"difficulty": -1},
    ],
)
def test_invalid_filters(change):
    with pytest.raises(ValidationError):
        Search.model_validate(
            {"query": "API", "role": "backend", "level": "intern"} | change
        )


def test_private_access_denied_before_embedding_or_sql(tmp_path):
    db, encoder = Mock(), Mock()
    runner = retrieval_tools(db, encoder, Run(tmp_path), Role.INTERVIEWER)
    assert Tool.RUBRIC not in runner.handlers
    with pytest.raises(PermissionError):
        runner.invoke("get_rubric", question_id="missing")
    db.connect.assert_not_called()
    encoder.encode.assert_not_called()


def test_search_default_and_empty_result(monkeypatch, capsys):
    from mocktrics import main

    fake = Mock(return_value=[])
    monkeypatch.setattr("mocktrics.retrieval.cli.search", fake)
    assert main(["search", "SQL", "--role", "backend", "--level", "intern"]) == 0
    assert fake.call_args.args[2].limit == 5
    assert capsys.readouterr().out.strip() == "[]"


def test_invalid_limit_fails_before_search(monkeypatch, capsys):
    from mocktrics import main

    fake = Mock()
    monkeypatch.setattr("mocktrics.retrieval.cli.search", fake)
    args = [
        "search",
        "private_marker",
        "--role",
        "frontend",
        "--level",
        "junior",
        "--limit",
        "0",
    ]
    assert main(args) == 1
    fake.assert_not_called()
    assert "private_marker" not in capsys.readouterr().err
