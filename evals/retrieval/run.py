"""Retrieval evaluation runner (50-query benchmark) with JSON + Markdown reporting.

Compares Keyword, Vector Search, and Hybrid (pgvector + Vietnamese RRF) across two
controlled filter regimes (ignoring per-query ``filters`` in the dataset):
- Unfiltered: searches across the entire public question bank (all roles/competencies).
- Competency-filtered: filters by the query's ``role`` and target ``competency``.

Usage:
    uv run --extra rag python -m evals.retrieval.run
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

from psycopg import Error as DatabaseError
from psycopg import sql

from mocktrics.knowledge import load_public
from mocktrics.retrieval.chunks import Chunk
from mocktrics.retrieval.encoder import MODEL, REVISION, Jina, vector_literal
from mocktrics.retrieval.postgres import Database, Scope, table
from mocktrics.retrieval.ranking import lexical_scores, rerank
from mocktrics.retrieval.search import Search, ranked

Status = Literal["PASS", "FAIL"]
MethodKind = Literal["keyword", "vector", "hybrid"]
MethodId = Literal[
    "keyword",
    "vector",
    "hybrid",
    "keyword_filtered",
    "vector_filtered",
    "hybrid_filtered",
]

DEFAULT_QUERIES_PATH = Path("evals/data/retrieval/queries.json")
DEFAULT_KNOWLEDGE_DIR = Path("data/knowledge")
DEFAULT_REPORT_PATH = Path("evals/retrieval/report.md")
DEFAULT_JSON_PATH = Path("evals/retrieval/results.json")
DEFAULT_TOP_K = 10

RECALL5_PASS_THRESHOLD = 0.80
MRR5_PASS_THRESHOLD = 0.65
PRIVATE_FORBIDDEN_FIELDS = frozenset(
    {"expected_signals", "common_mistakes", "rubric_id", "rubric_version", "hidden_tests"}
)
QUERY_STYLE_ORDER = ("clear", "vague", "jd_like", "scenario", "short_keyword")
DIFFICULTY_ORDER = ("easy", "medium", "hard")
PRIMARY_METHOD: MethodId = "hybrid_filtered"
BASELINE_FILTERED_METHOD: MethodId = "vector_filtered"


@dataclass(frozen=True)
class MethodSpec:
    method_id: MethodId
    label: str
    kind: MethodKind
    filtered: bool


METHOD_SPECS: tuple[MethodSpec, ...] = (
    MethodSpec("keyword", "Keyword", "keyword", False),
    MethodSpec("vector", "Vector Search", "vector", False),
    MethodSpec("hybrid", "Hybrid", "hybrid", False),
    MethodSpec("keyword_filtered", "Keyword có lọc năng lực", "keyword", True),
    MethodSpec("vector_filtered", "Vector Search có lọc năng lực", "vector", True),
    MethodSpec("hybrid_filtered", "Hybrid có lọc năng lực", "hybrid", True),
)


@dataclass(frozen=True)
class QueryCase:
    query_id: str
    query: str
    query_style: str
    role: str
    expected_question_id: str
    target_competency: str
    target_difficulty: str
    target_type: str


@dataclass(frozen=True)
class MethodRun:
    rank: int | None
    top_ids: list[str]
    latency_ms: float
    filter_compliant: bool
    private_clean: bool


@dataclass(frozen=True)
class QueryResult:
    query_id: str
    query: str
    query_style: str
    role: str
    expected_question_id: str
    target_competency: str
    target_difficulty: str
    target_type: str
    methods: dict[MethodId, MethodRun]
    error: str | None = None


@dataclass(frozen=True)
class CheckOutcome:
    name: str
    target: str
    measured: str
    status: Status
    detail: str = ""


def load_cases(queries_path: Path, knowledge_dir: Path) -> tuple[list[QueryCase], int]:
    catalog = load_public(knowledge_dir)
    raw = json.loads(queries_path.read_text(encoding="utf-8"))
    cases: list[QueryCase] = []
    for item in raw["queries"]:
        target = catalog.questions[item["expected_question_id"]]
        cases.append(
            QueryCase(
                query_id=item["query_id"],
                query=item["query"],
                query_style=item["query_style"],
                role=item["role"],
                expected_question_id=item["expected_question_id"],
                target_competency=target.competency_id,
                target_difficulty=target.difficulty,
                target_type=target.type,
            )
        )
    return cases, len(catalog.questions)


def _fetch_public_questions(
    db: Database,
    *,
    role: str | None = None,
    competency: str | None = None,
    vector: list[float] | None = None,
    limit: int | None = None,
) -> list[Chunk]:
    conditions = [sql.SQL("profile=%s AND kind='question'")]
    values: list[Any] = [REVISION]
    if role is not None:
        conditions.append(sql.SQL("role=%s"))
        values.append(role)
    if competency is not None:
        conditions.append(sql.SQL("competency=%s"))
        values.append(competency)

    where_clause = sql.SQL(" AND ").join(conditions)
    if vector is not None:
        order_clause = sql.SQL("ORDER BY embedding <=> %s::vector, id")
        values.append(vector_literal(vector))
    else:
        order_clause = sql.SQL("ORDER BY id")

    limit_clause = sql.SQL("")
    if limit is not None:
        limit_clause = sql.SQL(" LIMIT %s")
        values.append(limit)

    statement = sql.SQL(
        "SELECT kind,id,role,level,competency,body,payload FROM {} WHERE {} {}{}"
    ).format(table(Scope.PUBLIC), where_clause, order_clause, limit_clause)
    with db.connect(Scope.PUBLIC) as connection:
        return [Chunk(*row) for row in connection.execute(statement, values)]


def keyword_search(
    db: Database,
    query: str,
    *,
    role: str | None = None,
    competency: str | None = None,
    limit: int = DEFAULT_TOP_K,
) -> list[Chunk]:
    """Rank public questions purely by Okapi BM25 (shared with mocktrics.retrieval.ranking)."""
    candidates = _fetch_public_questions(db, role=role, competency=competency)
    scores = lexical_scores(query, candidates)
    scored = [
        (score, chunk.key, chunk)
        for chunk, score in zip(candidates, scores, strict=True)
        if score > 0.0
    ]
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in scored[:limit]]


def vector_search(
    db: Database,
    vector: list[float],
    *,
    role: str | None = None,
    competency: str | None = None,
    limit: int = DEFAULT_TOP_K,
) -> list[Chunk]:
    """Query pgvector by cosine distance with optional role and competency filters."""
    return _fetch_public_questions(
        db, role=role, competency=competency, vector=vector, limit=limit
    )


def hybrid_search(
    db: Database,
    query: str,
    vector: list[float],
    *,
    role: str | None = None,
    competency: str | None = None,
    limit: int = DEFAULT_TOP_K,
) -> list[Chunk]:
    """Run pgvector + Vietnamese token-overlap RRF with or without role/competency filters."""
    if role is not None:
        request = Search(
            query=query,
            role=role,  # type: ignore[arg-type]
            competency=competency,
            limit=limit,
        )
        return ranked(db, request, vector)
    candidates = _fetch_public_questions(db, vector=vector)
    return rerank(query, candidates)[:limit]


def _execute_method(
    db: Database,
    spec: MethodSpec,
    case: QueryCase,
    vector: list[float],
    top_k: int,
) -> list[Chunk]:
    role = case.role if spec.filtered else None
    competency = case.target_competency if spec.filtered else None
    if spec.kind == "keyword":
        return keyword_search(
            db, case.query, role=role, competency=competency, limit=top_k
        )
    if spec.kind == "vector":
        return vector_search(
            db, vector, role=role, competency=competency, limit=top_k
        )
    return hybrid_search(
        db, case.query, vector, role=role, competency=competency, limit=top_k
    )


def _check_hits(
    hits: list[Chunk], *, role: str | None, competency: str | None
) -> tuple[bool, bool]:
    filter_ok = True
    private_ok = True
    for hit in hits:
        if role is not None and hit.role != role:
            filter_ok = False
        if competency is not None and hit.competency != competency:
            filter_ok = False
        if PRIVATE_FORBIDDEN_FIELDS & hit.payload.keys():
            private_ok = False
    return filter_ok, private_ok


def _find_rank(hit_ids: list[str], target_id: str) -> int | None:
    return next((idx for idx, qid in enumerate(hit_ids, 1) if qid == target_id), None)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil(pct * len(ordered)) - 1))
    return ordered[index]


def compute_method_metrics(
    results: list[QueryResult], method_id: MethodId
) -> dict[str, Any]:
    """Compute Recall@k, MRR@k, nDCG@k for k in (1, 3, 5) against expected_question_id."""
    n = len(results)
    if n == 0:
        return {"count": 0}
    ranks = [r.methods[method_id].rank for r in results]
    latencies = [r.methods[method_id].latency_ms for r in results]

    metrics: dict[str, float] = {}
    for k in (1, 3, 5):
        recall = sum(rank is not None and rank <= k for rank in ranks) / n
        mrr = sum(1.0 / rank for rank in ranks if rank is not None and rank <= k) / n
        # Single relevant target => ideal DCG is 1 / log2(2) = 1.0.
        ndcg = (
            sum(
                1.0 / math.log2(rank + 1)
                for rank in ranks
                if rank is not None and rank <= k
            )
            / n
        )
        metrics[f"recall_at_{k}"] = round(recall, 4)
        metrics[f"mrr_at_{k}"] = round(mrr, 4)
        metrics[f"ndcg_at_{k}"] = round(ndcg, 4)

    return {
        "count": n,
        **metrics,
        "latency_ms": {
            "avg": round(sum(latencies) / n, 2),
            "p50": round(_percentile(latencies, 0.50), 2),
            "p95": round(_percentile(latencies, 0.95), 2),
        },
    }


def _group_metrics(
    results: list[QueryResult],
    key_fn,
    order: tuple[str, ...] | None = None,
) -> dict[str, dict[str, Any]]:
    groups: dict[str, list[QueryResult]] = {}
    for item in results:
        groups.setdefault(key_fn(item), []).append(item)
    keys = [k for k in (order or sorted(groups)) if k in groups]
    for k in sorted(groups):
        if k not in keys:
            keys.append(k)
    return {
        k: {
            PRIMARY_METHOD: compute_method_metrics(groups[k], PRIMARY_METHOD),
            BASELINE_FILTERED_METHOD: compute_method_metrics(
                groups[k], BASELINE_FILTERED_METHOD
            ),
        }
        for k in keys
    }


def run_evaluation(
    queries_path: Path, knowledge_dir: Path, top_k: int
) -> dict[str, Any]:
    started = perf_counter()
    cases, corpus_questions = load_cases(queries_path, knowledge_dir)
    db = Database()
    encoder = Jina()

    encode_start = perf_counter()
    vectors = encoder.encode([case.query for case in cases], "query")
    encode_total_ms = (perf_counter() - encode_start) * 1000.0

    results: list[QueryResult] = []
    for case, vector in zip(cases, vectors, strict=True):
        method_runs: dict[MethodId, MethodRun] = {}
        error: str | None = None
        for spec in METHOD_SPECS:
            role = case.role if spec.filtered else None
            competency = case.target_competency if spec.filtered else None
            try:
                t0 = perf_counter()
                hits = _execute_method(db, spec, case, vector, top_k)
                latency_ms = (perf_counter() - t0) * 1000.0
                hit_ids = [h.key for h in hits]
                filter_ok, priv_ok = _check_hits(
                    hits, role=role, competency=competency
                )
            except (DatabaseError, ValueError, RuntimeError) as exc:
                error = f"{spec.method_id}: {type(exc).__name__}: {exc}"
                hit_ids = []
                latency_ms = 0.0
                filter_ok = priv_ok = False
            method_runs[spec.method_id] = MethodRun(
                rank=_find_rank(hit_ids, case.expected_question_id),
                top_ids=hit_ids,
                latency_ms=round(latency_ms, 2),
                filter_compliant=filter_ok,
                private_clean=priv_ok,
            )

        results.append(
            QueryResult(
                query_id=case.query_id,
                query=case.query,
                query_style=case.query_style,
                role=case.role,
                expected_question_id=case.expected_question_id,
                target_competency=case.target_competency,
                target_difficulty=case.target_difficulty,
                target_type=case.target_type,
                methods=method_runs,
                error=error,
            )
        )

    duration_s = round(perf_counter() - started, 3)
    method_rows = [
        {
            "method_id": spec.method_id,
            "label": spec.label,
            "kind": spec.kind,
            "filtered": spec.filtered,
            "metrics": compute_method_metrics(results, spec.method_id),
        }
        for spec in METHOD_SPECS
    ]
    summary_by_method = {row["method_id"]: row["metrics"] for row in method_rows}
    primary = summary_by_method[PRIMARY_METHOD]
    filtered_ids = tuple(spec.method_id for spec in METHOD_SPECS if spec.filtered)

    n = len(results)
    runtime_ok = sum(r.error is None for r in results)
    filter_ok = sum(
        all(r.methods[mid].filter_compliant for mid in filtered_ids) for r in results
    )
    private_ok = sum(
        all(r.methods[spec.method_id].private_clean for spec in METHOD_SPECS)
        for r in results
    )

    recall5 = primary["recall_at_5"]
    mrr5 = primary["mrr_at_5"]
    criteria = [
        CheckOutcome(
            name="1. Tỷ lệ tìm trúng Top-5 (Recall@5 · Hybrid có lọc năng lực)",
            target=f"≥ {_fmt_pct_vi(RECALL5_PASS_THRESHOLD)}",
            measured=_fmt_pct_vi(recall5),
            status="PASS" if recall5 >= RECALL5_PASS_THRESHOLD else "FAIL",
        ),
        CheckOutcome(
            name="2. Chất lượng xếp hạng Top-5 (MRR@5 · Hybrid có lọc năng lực)",
            target=f"≥ {_fmt_dec_vi(MRR5_PASS_THRESHOLD)}",
            measured=_fmt_dec_vi(mrr5),
            status="PASS" if mrr5 >= MRR5_PASS_THRESHOLD else "FAIL",
        ),
        CheckOutcome(
            name="3. Tuân thủ bộ lọc (role, competency) & cách ly dữ liệu private",
            target="100% (0 vi phạm)",
            measured=f"filter={filter_ok}/{n} · private_clean={private_ok}/{n}",
            status="PASS" if filter_ok == n and private_ok == n else "FAIL",
        ),
        CheckOutcome(
            name="4. Độ ổn định thực thi (0 lỗi runtime)",
            target=f"{n}/{n} truy vấn",
            measured=f"{runtime_ok}/{n} thành công",
            status="PASS" if runtime_ok == n else "FAIL",
        ),
    ]
    passed = all(c.status == "PASS" for c in criteria)

    misses = [
        {
            "query_id": r.query_id,
            "role": r.role,
            "query_style": r.query_style,
            "target_competency": r.target_competency,
            "target_difficulty": r.target_difficulty,
            "query": r.query,
            "expected_question_id": r.expected_question_id,
            "hybrid_filtered_rank": r.methods[PRIMARY_METHOD].rank,
            "vector_filtered_rank": r.methods[BASELINE_FILTERED_METHOD].rank,
            "hybrid_filtered_top3": r.methods[PRIMARY_METHOD].top_ids[:3],
            "vector_filtered_top3": r.methods[BASELINE_FILTERED_METHOD].top_ids[:3],
        }
        for r in results
        if r.methods[PRIMARY_METHOD].rank is None
        or r.methods[PRIMARY_METHOD].rank > 5
    ]

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "dataset_path": queries_path.as_posix(),
        "model": MODEL,
        "model_revision": REVISION,
        "corpus_questions": corpus_questions,
        "query_count": n,
        "top_k": top_k,
        "duration_s": duration_s,
        "latency_ms": {
            "encode_total": round(encode_total_ms, 2),
            "encode_avg_per_query": round(encode_total_ms / n, 2) if n else 0.0,
            **{
                spec.method_id: summary_by_method[spec.method_id]["latency_ms"]
                for spec in METHOD_SPECS
            },
        },
        "overall_status": "PASS" if passed else "FAIL",
        "passed": passed,
        "acceptance_criteria": [asdict(c) for c in criteria],
        "method_comparison": method_rows,
        "breakdowns": {
            "by_role": _group_metrics(
                results, lambda r: r.role, ("backend", "frontend")
            ),
            "by_query_style": _group_metrics(
                results, lambda r: r.query_style, QUERY_STYLE_ORDER
            ),
            "by_difficulty": _group_metrics(
                results, lambda r: r.target_difficulty, DIFFICULTY_ORDER
            ),
        },
        "misses_or_outside_top5": misses,
        "query_results": [asdict(r) for r in results],
    }


def _fmt_rank(rank: int | None) -> str:
    return f"#{rank}" if rank is not None else ">10"


def _fmt_pct_vi(value: float) -> str:
    return f"{value * 100:.1f}%".replace(".", ",")


def _fmt_dec_vi(value: float) -> str:
    return f"{value:.3f}".replace(".", ",")


def render_markdown(payload: dict[str, Any], json_path: Path) -> str:
    generated = datetime.fromisoformat(payload["generated_at"]).astimezone()
    ts_str = generated.strftime("%Y-%m-%d %H:%M:%S %Z")
    lat = payload["latency_ms"]
    hyb_lat = lat[PRIMARY_METHOD]
    vec_lat = lat[BASELINE_FILTERED_METHOD]

    lines = [
        "# Báo cáo Đánh giá Retrieval (pgvector + Jina Embeddings)",
        "",
        f"- **Thời gian chạy:** `{ts_str}`",
        f"- **Model embedding:** `{payload['model']}` (`{payload['model_revision'][:12]}`)",
        f"- **Ngân hàng câu hỏi:** `{payload['corpus_questions']}` câu hỏi (`interview.chunks`) · **Tập đánh giá:** `{payload['query_count']}` truy vấn (`{payload['dataset_path']}`, bỏ qua bộ lọc theo từng câu của tập eval)",
        f"- **Thời lượng tổng:** `{payload['duration_s']:.2f}s` · **Encode trung bình:** `{lat['encode_avg_per_query']:.1f} ms/query` · **Hybrid có lọc năng lực:** avg `{hyb_lat['avg']:.2f} ms` (p95 `{hyb_lat['p95']:.2f} ms`) · **Vector Search có lọc năng lực:** avg `{vec_lat['avg']:.2f} ms` (p95 `{vec_lat['p95']:.2f} ms`)",
        f"- **JSON đầu ra:** `{json_path.as_posix()}`",
        f"- **Kết luận tổng thể:** **{payload['overall_status']}**",
        "",
        "## 1. Tiêu chí chấp nhận",
        "",
        "| Tiêu chí | Ngưỡng đạt | Kết quả đo | Trạng thái |",
        "| --- | --- | --- | :---: |",
    ]
    for c in payload["acceptance_criteria"]:
        lines.append(
            f"| {c['name']} | {c['target']} | {c['measured']} | **{c['status']}** |"
        )

    lines.extend(
        [
            "",
            "## 2. So sánh phương pháp (Không lọc trên 545 câu vs Lọc theo `role` + năng lực)",
            "",
            "| Phương pháp | Recall@1 | MRR@1 | nDCG@1 | Recall@3 | MRR@3 | nDCG@3 | Recall@5 | MRR@5 | nDCG@5 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in payload["method_comparison"]:
        m = row["metrics"]
        cells = [
            row["label"],
            _fmt_pct_vi(m["recall_at_1"]),
            _fmt_dec_vi(m["mrr_at_1"]),
            _fmt_dec_vi(m["ndcg_at_1"]),
            _fmt_pct_vi(m["recall_at_3"]),
            _fmt_dec_vi(m["mrr_at_3"]),
            _fmt_dec_vi(m["ndcg_at_3"]),
            _fmt_pct_vi(m["recall_at_5"]),
            _fmt_dec_vi(m["mrr_at_5"]),
            _fmt_dec_vi(m["ndcg_at_5"]),
        ]
        if row["method_id"] == PRIMARY_METHOD:
            cells = [f"**{cell}**" for cell in cells]
        lines.append("| " + " | ".join(cells) + " |")

    def _add_breakdown(title: str, data: dict[str, dict[str, Any]]) -> None:
        lines.extend(
            [
                "",
                f"### {title}",
                "",
                "| Nhóm | Số câu | Hybrid Recall@1 | Hybrid Recall@3 | Hybrid Recall@5 | Hybrid MRR@5 | Hybrid nDCG@5 | Vector Recall@5 | Vector MRR@5 |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for group, metrics in data.items():
            h = metrics[PRIMARY_METHOD]
            v = metrics[BASELINE_FILTERED_METHOD]
            lines.append(
                f"| `{group}` | {h['count']} | {_fmt_pct_vi(h['recall_at_1'])} | "
                f"{_fmt_pct_vi(h['recall_at_3'])} | {_fmt_pct_vi(h['recall_at_5'])} | "
                f"{_fmt_dec_vi(h['mrr_at_5'])} | {_fmt_dec_vi(h['ndcg_at_5'])} | "
                f"{_fmt_pct_vi(v['recall_at_5'])} | {_fmt_dec_vi(v['mrr_at_5'])} |"
            )

    lines.extend(
        [
            "",
            "## 3. Phân tích theo từng chiều dữ liệu (Hybrid có lọc năng lực vs Vector Search có lọc năng lực)",
        ]
    )
    _add_breakdown("3.1 Theo Role", payload["breakdowns"]["by_role"])
    _add_breakdown(
        "3.2 Theo Dạng truy vấn (query_style)", payload["breakdowns"]["by_query_style"]
    )
    _add_breakdown(
        "3.3 Theo Độ khó câu đích (difficulty)", payload["breakdowns"]["by_difficulty"]
    )

    misses = payload["misses_or_outside_top5"]
    lines.extend(["", f"## 4. Các ca ngoài Top-5 (Hybrid có lọc năng lực: {len(misses)} ca)"])
    if not misses:
        lines.extend(
            ["", "Không có truy vấn nào nằm ngoài Top-5 ở cấu hình Hybrid có lọc năng lực."]
        )
    else:
        lines.extend(
            [
                "",
                "| Query ID | Role | Dạng | Năng lực đích | Đích (`expected`) | Rank Hybrid+Lọc | Rank Vector+Lọc | Top-3 Hybrid+Lọc trả về |",
                "| --- | --- | --- | --- | --- | :---: | :---: | --- |",
            ]
        )
        for m in misses:
            top3 = ", ".join(f"`{qid}`" for qid in m["hybrid_filtered_top3"])
            lines.append(
                f"| `{m['query_id']}` | `{m['role']}` | `{m['query_style']}` | "
                f"`{m['target_competency']}` | `{m['expected_question_id']}` | "
                f"{_fmt_rank(m['hybrid_filtered_rank'])} | "
                f"{_fmt_rank(m['vector_filtered_rank'])} | {top3} |"
            )

    lines.extend(
        [
            "",
            "## 5. Chi tiết 50 truy vấn",
            "",
            "| ID | Role | Dạng | Độ khó | Đích | Keyword | Vector | Hybrid | Keyword+Lọc | Vector+Lọc | Hybrid+Lọc |",
            "| --- | --- | --- | :---: | --- | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for r in payload["query_results"]:
        m = r["methods"]
        lines.append(
            f"| `{r['query_id']}` | `{r['role']}` | `{r['query_style']}` | "
            f"`{r['target_difficulty']}` | `{r['expected_question_id']}` | "
            f"{_fmt_rank(m['keyword']['rank'])} | {_fmt_rank(m['vector']['rank'])} | "
            f"{_fmt_rank(m['hybrid']['rank'])} | {_fmt_rank(m['keyword_filtered']['rank'])} | "
            f"{_fmt_rank(m['vector_filtered']['rank'])} | {_fmt_rank(m['hybrid_filtered']['rank'])} |"
        )

    lines.extend(
        [
            "",
            "## 6. Ghi chú phương pháp đánh giá",
            "",
            f"- **Nhóm không lọc (`Keyword`, `Vector Search`, `Hybrid`)**: không áp dụng bất kỳ bộ lọc nào (bỏ cả `role` và trường `filters` trong tập eval), truy vấn trên toàn bộ `{payload['corpus_questions']}` câu hỏi public.",
            "- **Nhóm có lọc năng lực (`Keyword có lọc năng lực`, `Vector Search có lọc năng lực`, `Hybrid có lọc năng lực`)**: lọc theo `role` và `competency` đích của từng truy vấn (bỏ qua trường `filters` riêng lẻ của tập eval).",
            "- **Cách tính chỉ số**: tính theo đúng 1 câu đích `expected_question_id` của mỗi truy vấn ở các mốc `k ∈ {1, 3, 5}` (vì mỗi truy vấn có đúng 1 câu đích nên `Recall@1 = MRR@1 = nDCG@1`).",
            "- **Keyword**: xếp hạng thuần bằng Okapi BM25 (`k1=1.5, b=0.75`, lọc stopword tiếng Việt/Anh, tách `camelCase`/`snake_case`, dùng chung `mocktrics.retrieval.ranking.lexical_scores`).",
            "- **Vector Search**: truy vấn pgvector thuần theo khoảng cách cosine (`embedding <=> query_vector`), không qua bước `rerank`.",
            "- **Hybrid**: kết hợp thứ hạng khoảng cách cosine của pgvector (`w=0.85`) và top-20 BM25 (`w=0.15`) bằng Weighted Reciprocal Rank Fusion (`RRF_K = 15`, `mocktrics.retrieval.ranking.rerank`).",
            "",
        ]
    )
    return "\n".join(lines)


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the 50-query retrieval benchmark against local pgvector."
    )
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES_PATH)
    parser.add_argument("--knowledge-dir", type=Path, default=DEFAULT_KNOWLEDGE_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--json", dest="json_path", type=Path, default=DEFAULT_JSON_PATH)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload = run_evaluation(args.queries, args.knowledge_dir, args.top_k)
    write_json(args.json_path, payload)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        render_markdown(payload, args.json_path), encoding="utf-8"
    )
    summary = {
        row["method_id"]: {
            "recall_at_1": row["metrics"]["recall_at_1"],
            "recall_at_3": row["metrics"]["recall_at_3"],
            "recall_at_5": row["metrics"]["recall_at_5"],
            "mrr_at_5": row["metrics"]["mrr_at_5"],
            "ndcg_at_5": row["metrics"]["ndcg_at_5"],
        }
        for row in payload["method_comparison"]
    }
    print(
        json.dumps(
            {
                "overall_status": payload["overall_status"],
                "methods": summary,
                "json": args.json_path.as_posix(),
                "report": args.report.as_posix(),
            },
            ensure_ascii=False,
        )
    )
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
