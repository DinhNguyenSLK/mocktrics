"""Evaluate LLM keep-vs-rewrite contextualization accuracy across batch sizes (3, 5, 10).

Usage:
    uv run python -m evals.contextualize.run --mode live --max-requests 25
    uv run python -m evals.contextualize.run --mode offline
"""

from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter
from typing import Any, Literal

import httpx

from mocktrics.config import ModelSettings
from mocktrics.core.trace import Run
from mocktrics.integrations.router import Router
from mocktrics.knowledge import load_public
from mocktrics.knowledge.schemas import Level, Question, Role
from mocktrics.planner_llm import (
    CompetencySpec,
    PlannerChoice,
    SectionChoice,
    SelectionDraft,
    same_prompt,
    select_and_contextualize,
    valid_contextualized_text,
)

Mode = Literal["offline", "live"]
Action = Literal["keep", "rewrite"]

DEFAULT_CASES_PATH = Path("evals/data/contextualize/cases.json")
DEFAULT_KNOWLEDGE_DIR = Path("data/knowledge")
DEFAULT_REPORT_PATH = Path("evals/contextualize/report.md")
DEFAULT_JSON_PATH = Path("evals/contextualize/results.json")
BATCH_SIZES = (3, 5, 10)

STOPWORDS = frozenset(
    {
        "các",
        "của",
        "cho",
        "với",
        "trong",
        "khi",
        "để",
        "và",
        "hoặc",
        "hay",
        "một",
        "những",
        "được",
        "không",
        "có",
        "là",
        "về",
        "theo",
        "từ",
        "trên",
        "dưới",
        "như",
        "thế",
        "nào",
        "bạn",
        "hãy",
        "giải",
        "thích",
        "nêu",
        "trình",
        "bày",
    }
)


@dataclass(frozen=True)
class ContextCase:
    case_id: str
    role: Role
    target_level: Level
    competency_id: str
    competency_name_vi: str
    question: Question
    jd_quote: str
    expected_action: Action
    expected_jd_terms: list[str]
    rationale: str


@dataclass(frozen=True)
class CaseOutcome:
    case_id: str
    role: Role
    competency_id: str
    question_id: str
    expected_action: Action
    raw_action: Literal["keep", "rewrite", "missing"]
    final_action: Literal["keep", "rewrite", "missing"]
    correct: bool
    guardrail_rejected: bool
    jd_term_hit: bool | None
    jd_terms_matched: list[str]
    base_overlap: float | None
    base_grounded: bool | None
    rewritten_text: str | None


class RequestBudget:
    """Thread-safe cap on billable LLM requests in live mode."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.used = 0
        self._lock = Lock()

    def reserve(self, _request: httpx.Request | None = None) -> None:
        with self._lock:
            if self.used >= self.limit:
                raise RuntimeError(
                    f"Live evaluation request budget exhausted ({self.limit})"
                )
            self.used += 1


class CapturingGenerator:
    """Wrap Router.generate to record the raw SelectionDraft returned by the LLM."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.last_draft: SelectionDraft | None = None

    def __call__(self, payload: str, schema: type, *, task: str = ""):
        result = self._inner(payload, schema, task=task)
        if isinstance(result, SelectionDraft):
            self.last_draft = result
        return result


def _offline_generate(payload: str, _schema: type, *, task: str = "") -> SelectionDraft:
    """Deterministic zero-cost stub for offline pipeline verification."""
    data = json.loads(payload)
    sections: list[SectionChoice] = []
    for comp in data["competencies"]:
        cand = comp["candidates"][0]
        sections.append(
            SectionChoice(
                competency_id=comp["competency_id"],
                choices=[
                    PlannerChoice(
                        question_id=cand["question_id"], contextualized_text=None
                    )
                ],
            )
        )
    return SelectionDraft(sections=sections)


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[^\W_]{2,}", unicodedata.normalize("NFC", text).casefold())
    return {w for w in words if w not in STOPWORDS}


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(pct * len(ordered)) - 1))
    return ordered[idx]


def load_cases(cases_path: Path, knowledge_dir: Path) -> list[ContextCase]:
    catalog = load_public(knowledge_dir)
    raw = json.loads(cases_path.read_text(encoding="utf-8"))
    cases: list[ContextCase] = []
    for item in raw["cases"]:
        q = catalog.questions[item["question_id"]]
        comp = catalog.competencies[item["competency_id"]]
        cases.append(
            ContextCase(
                case_id=item["case_id"],
                role=item["role"],
                target_level=item["target_level"],
                competency_id=item["competency_id"],
                competency_name_vi=comp.name_vi,
                question=q,
                jd_quote=item["jd_quote"],
                expected_action=item["expected_action"],
                expected_jd_terms=list(item.get("expected_jd_terms") or []),
                rationale=item.get("rationale", ""),
            )
        )
    return cases


def _build_role_batches(
    role_cases: list[ContextCase], batch_size: int
) -> list[tuple[list[ContextCase], set[str]]]:
    """Partition same-role cases into exact-sized batches.

    When len(role_cases) is not divisible by batch_size (e.g. 15 with batch_size=10),
    pad the final batch with earlier same-role items so every scored case runs inside
    an exact batch_size-question LLM call, while scoring only the unscored items.
    """
    batches: list[tuple[list[ContextCase], set[str]]] = []
    for start in range(0, len(role_cases), batch_size):
        chunk = list(role_cases[start : start + batch_size])
        scored_ids = {c.case_id for c in chunk}
        if len(chunk) < batch_size:
            needed = batch_size - len(chunk)
            chunk.extend(role_cases[:needed])
        batches.append((chunk, scored_ids))
    return batches


def _evaluate_batch_size(
    cases: list[ContextCase],
    batch_size: int,
    generate_fn: Any,
) -> dict[str, Any]:
    by_role: dict[Role, list[ContextCase]] = {"backend": [], "frontend": []}
    for case in cases:
        by_role[case.role].append(case)

    outcomes_by_id: dict[str, CaseOutcome] = {}
    call_latencies_ms: list[float] = []
    call_count = 0
    started = perf_counter()

    for role in ("backend", "frontend"):
        role_cases = by_role[role]
        for chunk, scored_ids in _build_role_batches(role_cases, batch_size):
            specs: list[CompetencySpec] = []
            key_to_case: dict[str, ContextCase] = {}
            for idx, case in enumerate(chunk):
                # Unique section key per item prevents merging duplicate competencies in batch_size=10.
                slot_key = f"{case.case_id}:{case.competency_id}"
                if slot_key in key_to_case:
                    slot_key = f"{case.case_id}:{case.competency_id}#{idx}"
                key_to_case[slot_key] = case
                specs.append(
                    CompetencySpec(
                        competency_id=slot_key,
                        name=case.competency_name_vi,
                        weight=0.8,
                        target_budget_min=case.question.est_minutes,
                        gap_to_probe=False,
                        jd_quote=case.jd_quote,
                        candidates=[case.question],
                    )
                )

            # Generous duration ensures _validate_and_trim never drops an item for budget reasons.
            total_minutes = sum(c.question.est_minutes for c in chunk) + 10
            capturer = CapturingGenerator(generate_fn)
            call_count += 1
            t0 = perf_counter()
            selected = select_and_contextualize(
                role=role,
                level="junior",
                duration_min=total_minutes,
                specs=specs,
                generate=capturer,
                batch_size=len(specs),
            )
            call_latencies_ms.append((perf_counter() - t0) * 1000.0)

            raw_by_slot: dict[str, PlannerChoice] = {}
            if capturer.last_draft is not None:
                for sec in capturer.last_draft.sections:
                    if sec.choices:
                        raw_by_slot[sec.competency_id] = sec.choices[0]

            selected_map = selected or {}
            for slot_key, case in key_to_case.items():
                if case.case_id not in scored_ids or case.case_id in outcomes_by_id:
                    continue
                raw_choice = raw_by_slot.get(slot_key)
                if raw_choice is None or raw_choice.question_id != case.question.question_id:
                    raw_action: Literal["keep", "rewrite", "missing"] = "missing"
                    raw_text: str | None = None
                elif raw_choice.contextualized_text is None or same_prompt(
                    raw_choice.contextualized_text, case.question.text
                ):
                    raw_action = "keep"
                    raw_text = None
                else:
                    raw_action = "rewrite"
                    raw_text = raw_choice.contextualized_text.strip()

                pairs = selected_map.get(slot_key)
                if not pairs:
                    final_action: Literal["keep", "rewrite", "missing"] = "missing"
                    rewritten: str | None = None
                else:
                    _, rewritten = pairs[0]
                    final_action = "rewrite" if rewritten else "keep"

                guardrail_rejected = (
                    raw_action == "rewrite"
                    and final_action == "keep"
                    and raw_text is not None
                    and not valid_contextualized_text(raw_text, case.question.text)
                )

                jd_matched: list[str] = []
                jd_hit: bool | None = None
                base_overlap: float | None = None
                base_grounded: bool | None = None
                if rewritten is not None:
                    lowered = unicodedata.normalize("NFC", rewritten).casefold()
                    if case.expected_jd_terms:
                        jd_matched = [
                            t
                            for t in case.expected_jd_terms
                            if unicodedata.normalize("NFC", t).casefold() in lowered
                        ]
                        jd_hit = bool(jd_matched)
                    orig_toks = _tokens(case.question.text)
                    new_toks = _tokens(rewritten)
                    overlap = (
                        len(orig_toks & new_toks) / len(orig_toks) if orig_toks else 0.0
                    )
                    base_overlap = round(overlap, 3)
                    base_grounded = overlap >= 0.25

                outcomes_by_id[case.case_id] = CaseOutcome(
                    case_id=case.case_id,
                    role=case.role,
                    competency_id=case.competency_id,
                    question_id=case.question.question_id,
                    expected_action=case.expected_action,
                    raw_action=raw_action,
                    final_action=final_action,
                    correct=(final_action == case.expected_action),
                    guardrail_rejected=guardrail_rejected,
                    jd_term_hit=jd_hit,
                    jd_terms_matched=jd_matched,
                    base_overlap=base_overlap,
                    base_grounded=base_grounded,
                    rewritten_text=rewritten,
                )

    ordered_outcomes = [outcomes_by_id[c.case_id] for c in cases]
    n = len(ordered_outcomes)
    tp = sum(
        o.expected_action == "rewrite" and o.final_action == "rewrite"
        for o in ordered_outcomes
    )
    tn = sum(
        o.expected_action == "keep" and o.final_action == "keep"
        for o in ordered_outcomes
    )
    fp = sum(
        o.expected_action == "keep" and o.final_action == "rewrite"
        for o in ordered_outcomes
    )
    fn = sum(
        o.expected_action == "rewrite" and o.final_action == "keep"
        for o in ordered_outcomes
    )
    missing = sum(o.final_action == "missing" for o in ordered_outcomes)
    accuracy = (tp + tn) / n if n else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall)
        else 0.0
    )
    keep_specificity = tn / (tn + fp) if (tn + fp) else 0.0

    rewritten_items = [o for o in ordered_outcomes if o.final_action == "rewrite"]
    tp_items = [
        o
        for o in ordered_outcomes
        if o.expected_action == "rewrite" and o.final_action == "rewrite"
    ]
    jd_hit_rate = (
        sum(bool(o.jd_term_hit) for o in tp_items) / len(tp_items) if tp_items else None
    )
    base_grounded_rate = (
        sum(bool(o.base_grounded) for o in rewritten_items) / len(rewritten_items)
        if rewritten_items
        else None
    )
    guardrail_rejected_count = sum(o.guardrail_rejected for o in ordered_outcomes)
    total_duration_s = round(perf_counter() - started, 3)

    return {
        "batch_size": batch_size,
        "llm_calls": call_count,
        "duration_s": total_duration_s,
        "latency_ms": {
            "avg_per_call": round(sum(call_latencies_ms) / len(call_latencies_ms), 1)
            if call_latencies_ms
            else 0.0,
            "p95_per_call": round(_percentile(call_latencies_ms, 0.95), 1),
            "avg_per_question": round(sum(call_latencies_ms) / n, 1) if n else 0.0,
        },
        "counts": {
            "total": n,
            "tp_rewrite": tp,
            "tn_keep": tn,
            "fp_over_rewrite": fp,
            "fn_missed_rewrite": fn,
            "missing": missing,
            "guardrail_rejected": guardrail_rejected_count,
        },
        "metrics": {
            "accuracy": round(accuracy, 4),
            "rewrite_precision": round(precision, 4),
            "rewrite_recall": round(recall, 4),
            "rewrite_f1": round(f1, 4),
            "keep_specificity": round(keep_specificity, 4),
            "jd_term_hit_rate": round(jd_hit_rate, 4) if jd_hit_rate is not None else None,
            "base_grounded_rate": (
                round(base_grounded_rate, 4) if base_grounded_rate is not None else None
            ),
        },
        "case_outcomes": [asdict(o) for o in ordered_outcomes],
    }


def run_evaluation(
    *,
    mode: Mode,
    cases_path: Path,
    knowledge_dir: Path,
    batch_sizes: tuple[int, ...],
    max_requests: int,
) -> dict[str, Any]:
    started = perf_counter()
    cases = load_cases(cases_path, knowledge_dir)
    budget = RequestBudget(max_requests)
    results_by_batch: list[dict[str, Any]] = []

    if mode == "live":
        settings = ModelSettings()
        with (
            TemporaryDirectory() as runtime_dir,
            httpx.Client(
                trust_env=False, event_hooks={"request": [budget.reserve]}
            ) as client,
        ):
            run = Run(Path(runtime_dir))
            router = Router(settings, client)

            def live_gen(payload: str, schema: type, *, task: str = ""):
                return router.generate(run, payload, schema, task=task)

            for bs in batch_sizes:
                results_by_batch.append(_evaluate_batch_size(cases, bs, live_gen))
    else:
        for bs in batch_sizes:
            results_by_batch.append(_evaluate_batch_size(cases, bs, _offline_generate))

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "mode": mode,
        "dataset_path": cases_path.as_posix(),
        "total_cases": len(cases),
        "label_distribution": {
            "keep": sum(c.expected_action == "keep" for c in cases),
            "rewrite": sum(c.expected_action == "rewrite" for c in cases),
            "backend": sum(c.role == "backend" for c in cases),
            "frontend": sum(c.role == "frontend" for c in cases),
        },
        "batch_sizes": list(batch_sizes),
        "requests_used": budget.used,
        "duration_s": round(perf_counter() - started, 3),
        "batch_results": results_by_batch,
    }


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.1f}%".replace(".", ",")


def _fmt_dec(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.3f}".replace(".", ",")


def render_markdown(payload: dict[str, Any], json_path: Path) -> str:
    generated = datetime.fromisoformat(payload["generated_at"]).astimezone()
    ts_str = generated.strftime("%Y-%m-%d %H:%M:%S %Z")
    dist = payload["label_distribution"]

    lines = [
        "# Báo cáo Đánh giá Quyết định Giữ câu gốc vs Viết lại 1–1 theo JD",
        "",
        f"- **Thời gian chạy:** `{ts_str}`",
        f"- **Chế độ:** `{payload['mode']}` · **Thời lượng tổng:** `{payload['duration_s']:.2f}s` · **LLM requests:** `{payload['requests_used']}`",
        f"- **Tập dữ liệu:** `{payload['total_cases']}` ca có nhãn (`{dist['keep']} keep` / `{dist['rewrite']} rewrite`; `{dist['backend']} Backend` / `{dist['frontend']} Frontend`) tại `{payload['dataset_path']}`",
        f"- **JSON đầu ra:** `{json_path.as_posix()}`",
        "",
        "## 1. So sánh độ chính xác theo số câu mỗi lần gọi LLM (3 vs 5 vs 10 câu)",
        "",
        "| Kích thước lô | Số lần gọi | Accuracy | Rewrite Precision | Rewrite Recall | Rewrite F1 | Giữ đúng (`keep`) | Khớp từ khóa JD | Bám câu gốc | Tổng thời gian | TB / câu |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for b in payload["batch_results"]:
        m = b["metrics"]
        lat = b["latency_ms"]
        lines.append(
            f"| **{b['batch_size']} câu / lần gọi** | {b['llm_calls']} | "
            f"{_fmt_pct(m['accuracy'])} | {_fmt_dec(m['rewrite_precision'])} | "
            f"{_fmt_dec(m['rewrite_recall'])} | **{_fmt_dec(m['rewrite_f1'])}** | "
            f"{_fmt_pct(m['keep_specificity'])} | {_fmt_pct(m['jd_term_hit_rate'])} | "
            f"{_fmt_pct(m['base_grounded_rate'])} | {b['duration_s']:.1f}s | "
            f"{lat['avg_per_question']:.0f} ms |"
        )

    lines.extend(
        [
            "",
            "## 2. Phân rã lỗi quyết định (Confusion Matrix & Guardrail)",
            "",
            "| Kích thước lô | Đúng `rewrite` (TP) | Đúng `keep` (TN) | Sửa thừa (FP) | Bỏ sót sửa (FN) | Bỏ sót câu | Guardrail chặn |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for b in payload["batch_results"]:
        c = b["counts"]
        lines.append(
            f"| {b['batch_size']} câu / lần gọi | {c['tp_rewrite']} | {c['tn_keep']} | "
            f"{c['fp_over_rewrite']} | {c['fn_missed_rewrite']} | {c['missing']} | {c['guardrail_rejected']} |"
        )

    # 30-case side-by-side matrix
    by_bs = {
        b["batch_size"]: {o["case_id"]: o for o in b["case_outcomes"]}
        for b in payload["batch_results"]
    }
    first_outcomes = payload["batch_results"][0]["case_outcomes"]
    lines.extend(
        [
            "",
            "## 3. Chi tiết quyết định trên từng ca (30 ca)",
            "",
            "| Case | Role | Câu hỏi gốc | Nhãn chuẩn | Lô 3 câu | Lô 5 câu | Lô 10 câu |",
            "| --- | --- | --- | :---: | :---: | :---: | :---: |",
        ]
    )

    def _cell(o: dict[str, Any]) -> str:
        mark = "OK" if o["correct"] else "SAI"
        return f"`{o['final_action']}` ({mark})"

    for ref in first_outcomes:
        cid = ref["case_id"]
        c3 = _cell(by_bs[3][cid]) if 3 in by_bs else "—"
        c5 = _cell(by_bs[5][cid]) if 5 in by_bs else "—"
        c10 = _cell(by_bs[10][cid]) if 10 in by_bs else "—"
        lines.append(
            f"| `{cid}` | `{ref['role']}` | `{ref['question_id']}` | `{ref['expected_action']}` | {c3} | {c5} | {c10} |"
        )

    lines.extend(
        [
            "",
            "## 4. Ghi chú thiết kế đo",
            "",
            "- Cả 3 cấu hình đều gọi trực tiếp `select_and_contextualize()` và bộ lọc `valid_contextualized_text()` đang chạy thật trong Interview Planner.",
            "- Với cấu hình 10 câu/lần gọi (15 câu mỗi role không chia hết cho 10), lần gọi thứ 2 mỗi role được đệm đủ 10 câu cùng role nhưng chỉ chấm điểm 5 ca mới chưa chấm để bảo đảm đúng kích thước lô 10 và không chấm trùng.",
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
        description="Evaluate LLM keep-vs-rewrite accuracy across batch sizes (3, 5, 10)."
    )
    parser.add_argument("--mode", choices=("offline", "live"), default="offline")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES_PATH)
    parser.add_argument("--knowledge-dir", type=Path, default=DEFAULT_KNOWLEDGE_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--json", dest="json_path", type=Path, default=DEFAULT_JSON_PATH)
    parser.add_argument("--max-requests", type=int, default=25)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload = run_evaluation(
        mode=args.mode,
        cases_path=args.cases,
        knowledge_dir=args.knowledge_dir,
        batch_sizes=BATCH_SIZES,
        max_requests=args.max_requests,
    )
    write_json(args.json_path, payload)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        render_markdown(payload, args.json_path), encoding="utf-8"
    )
    summary = {
        "mode": payload["mode"],
        "requests_used": payload["requests_used"],
        "duration_s": payload["duration_s"],
        "batches": {
            str(b["batch_size"]): {
                "accuracy": b["metrics"]["accuracy"],
                "rewrite_f1": b["metrics"]["rewrite_f1"],
                "calls": b["llm_calls"],
                "duration_s": b["duration_s"],
            }
            for b in payload["batch_results"]
        },
        "json": args.json_path.as_posix(),
        "report": args.report.as_posix(),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
