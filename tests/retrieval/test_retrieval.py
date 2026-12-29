import math
from pathlib import Path
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from mocktrics.core.permissions import Role, Tool
from mocktrics.core.trace import Run
from mocktrics.knowledge import load_public
from mocktrics.retrieval.chunks import Chunk, grading_chunks, public_chunks
from mocktrics.retrieval.encoder import DIMENSION, REVISION, vector_literal
from mocktrics.retrieval.ingest import _refresh
from mocktrics.retrieval.postgres import Scope
from mocktrics.retrieval.ranking import lexical_scores, rerank, tokenize
from mocktrics.retrieval.search import Search, retrieval_tools, search_batch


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


def test_tokenize_splits_camel_case_and_drops_stopwords():
    tokens = tokenize("Custom hook useFilterState có chia sẻ state và props không?")
    assert "state" in tokens
    assert "filter" in tokens
    assert "use" in tokens
    assert "và" not in tokens
    assert "có" not in tokens


def test_bm25_weights_rare_technical_terms_above_common_words():
    chunks = [
        Chunk("question", "q1", "backend", None, "db", "Cơ sở dữ liệu và ORM ánh xạ bảng", {}),
        Chunk("question", "q2", "backend", None, "db", "Cơ sở dữ liệu và dữ liệu quan hệ", {}),
        Chunk("question", "q3", "backend", None, "db", "Cơ sở dữ liệu chỉ mục và truy vấn", {}),
    ]
    scores = lexical_scores("vai trò của ORM trong cơ sở dữ liệu", chunks)
    assert scores[0] > scores[1]
    assert scores[0] > scores[2]


def test_weighted_rrf_prevents_distant_lexical_hit_from_hijacking_top_semantic():
    semantic = [
        Chunk("question", "top1", "backend", None, "sec", "Lộ thông tin nội bộ qua response lỗi", {}),
        Chunk("question", "s2", "backend", None, "sec", "Xác thực phiên đăng nhập", {}),
        Chunk("question", "s3", "backend", None, "sec", "Phân quyền RBAC cơ bản", {}),
        Chunk("question", "s4", "backend", None, "sec", "Chống SQL injection bằng tham số hóa", {}),
        Chunk("question", "s5", "backend", None, "sec", "Hash mật khẩu hệ thống thử nghiệm", {}),
    ]
    ranked_chunks = rerank("sự cố hệ thống phơi bày chi tiết kỹ thuật", semantic)
    assert ranked_chunks[0].key == "top1"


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
            {"query": "API", "role": "backend"} | change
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
    assert main(["search", "SQL", "--role", "backend"]) == 0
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
        "--limit",
        "0",
    ]
    assert main(args) == 1
    fake.assert_not_called()
    assert "private_marker" not in capsys.readouterr().err


def test_refresh_embeds_only_missing_or_changed_body():
    existing = [
        ("question", "Q-SAME", "backend", None, "backend.db", "Same body", {"a": 1}, REVISION),
        ("question", "Q-META", "backend", None, "backend.db", "Meta body", {"a": 1}, REVISION),
    ]
    chunks = [
        Chunk("question", "Q-SAME", "backend", None, "backend.db", "Same body", {"a": 1}),
        Chunk("question", "Q-META", "backend", None, "backend.db", "Meta body", {"a": 1, "topic": None}),
        Chunk("question", "Q-NEW", "backend", None, "backend.db", "New body", {"a": 2}),
    ]
    cursor = Mock()
    db = Mock()
    db.execute.return_value = existing
    db.cursor.return_value.__enter__ = Mock(return_value=cursor)
    db.cursor.return_value.__exit__ = Mock(return_value=False)
    encoder = Mock()
    encoder.encode.return_value = [[1.0] * DIMENSION]

    embedded, updated = _refresh(db, Scope.PUBLIC, chunks, encoder)

    assert (embedded, updated) == (1, 1)
    encoder.encode.assert_called_once_with(["New body"], "document")
    assert cursor.executemany.call_count == 2


def test_search_batch_encodes_once_and_reuses_one_connection():
    rows_a = [
        ("question", "q1", "backend", None, "backend.a", "Thiết kế API", {"difficulty": "easy"}),
        ("question", "q2", "backend", None, "backend.a", "Unit test", {"difficulty": "easy"}),
    ]
    rows_b = [
        ("question", "q3", "backend", None, "backend.b", "PostgreSQL index", {"difficulty": "medium"}),
    ]
    conn = Mock()
    conn.execute.side_effect = [rows_a, rows_b, rows_a]
    db = Mock()
    db.connect.return_value.__enter__ = Mock(return_value=conn)
    db.connect.return_value.__exit__ = Mock(return_value=False)
    encoder = Mock()
    encoder.encode.return_value = [[1.0] * DIMENSION, [0.5] * DIMENSION]

    requests = [
        Search(query="thiết kế", role="backend", competency="backend.a", limit=2),
        Search(query="index", role="backend", competency="backend.b", limit=2),
        Search(query="thiết kế", role="backend", competency="backend.a", limit=1),
    ]
    results = search_batch(db, encoder, requests)

    assert search_batch(db, encoder, []) == []
    # Deduplicated 3 requests into 2 unique queries in a single encode call.
    encoder.encode.assert_called_once_with(["thiết kế", "index"], "query")
    # Reused a single public DB connection across all 3 SQL searches.
    db.connect.assert_called_once_with(Scope.PUBLIC)
    assert conn.execute.call_count == 3
    assert [[c.key for c in group] for group in results] == [["q1", "q2"], ["q3"], ["q1"]]
