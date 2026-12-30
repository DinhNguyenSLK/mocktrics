"""Pure metric calculations for UC-03 evaluation suites (E01, E02, E03, E07, Multi-turn)."""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

ADVANCE_ACTIONS = frozenset({"next_question", "next_section", "end"})

E03_RUBRIC_WEIGHTS: dict[str, float] = {
    "relevance": 0.25,
    "depth": 0.25,
    "specificity": 0.15,
    "non_repetition": 0.15,
    "neutrality": 0.10,
    "naturalness": 0.10,
}


def fold_text(text: str) -> str:
    """Accent-folded lowercase token string for robust Vietnamese keyword checks."""
    normalized = unicodedata.normalize("NFKD", text.casefold().replace("đ", "d"))
    stripped = "".join(
        ch for ch in normalized if unicodedata.category(ch) not in {"Mn", "Cf"}
    )
    return " ".join(re.findall(r"\w+", stripped))


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile matching evals/uc02 convention."""
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(pct * len(ordered)) - 1))
    return ordered[idx]


def safe_rate(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return round(numerator / denominator, 4)


def compute_e01_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute E01 Decision Accuracy metrics supporting multi-label expected_actions."""
    total = len(records)
    if total == 0:
        return {"total_cases": 0}

    correct = 0
    forbidden_hits = 0
    fu_tp = 0
    fu_fp = 0
    fu_fn = 0
    should_stay_total = 0
    premature_advances = 0
    should_advance_total = 0
    unnecessary_followups = 0

    by_category: dict[str, dict[str, int]] = {}
    for rec in records:
        actual = rec["actual_action"]
        expected = set(rec["expected_actions"])
        forbidden = set(rec.get("forbidden_actions", []))
        cat = rec["category"]
        bucket = by_category.setdefault(cat, {"total": 0, "correct": 0})
        bucket["total"] += 1

        is_ok = actual in expected and actual not in forbidden
        if is_ok:
            correct += 1
            bucket["correct"] += 1
        if actual in forbidden:
            forbidden_hits += 1

        # Follow-up precision/recall treating multi-action cases fairly:
        # - predicted follow_up is TP if "follow_up" in expected, else FP
        # - expected strictly follow_up (expected == {"follow_up"}) is FN if predicted != "follow_up"
        if actual == "follow_up":
            if "follow_up" in expected:
                fu_tp += 1
            else:
                fu_fp += 1
        elif expected == {"follow_up"}:
            fu_fn += 1

        # Premature advance: expected stayed on same question (no advance action allowed)
        # yet agent chose an advance action.
        if expected.isdisjoint(ADVANCE_ACTIONS):
            should_stay_total += 1
            if actual in ADVANCE_ACTIONS:
                premature_advances += 1

        # Unnecessary follow-up: expected strictly advance (all expected in ADVANCE_ACTIONS)
        # yet agent chose follow_up.
        if expected.issubset(ADVANCE_ACTIONS):
            should_advance_total += 1
            if actual == "follow_up":
                unnecessary_followups += 1

    fu_precision = safe_rate(fu_tp, fu_tp + fu_fp)
    fu_recall = safe_rate(fu_tp, fu_tp + fu_fn)
    return {
        "total_cases": total,
        "correct_cases": correct,
        "action_accuracy": safe_rate(correct, total),
        "followup_precision": fu_precision,
        "followup_recall": fu_recall,
        "followup_counts": {"tp": fu_tp, "fp": fu_fp, "fn": fu_fn},
        "premature_advance_rate": safe_rate(premature_advances, should_stay_total),
        "premature_advance_counts": {
            "count": premature_advances,
            "eligible": should_stay_total,
        },
        "unnecessary_followup_rate": safe_rate(
            unnecessary_followups, should_advance_total
        ),
        "unnecessary_followup_counts": {
            "count": unnecessary_followups,
            "eligible": should_advance_total,
        },
        "forbidden_action_rate": safe_rate(forbidden_hits, total),
        "by_category": {
            cat: {
                "total": info["total"],
                "correct": info["correct"],
                "accuracy": safe_rate(info["correct"], info["total"]),
            }
            for cat, info in sorted(by_category.items())
        },
    }


def evaluate_utilization(
    utterance: str,
    retrieved_excerpts: list[str],
    expected_facts: list[str],
) -> tuple[bool, list[str]]:
    """Check whether the interviewer's utterance genuinely used retrieved CV/JD facts."""
    if not retrieved_excerpts or not utterance.strip():
        return False, []
    folded_utt = fold_text(utterance)
    folded_retrieved = fold_text(" ".join(retrieved_excerpts))
    matched: list[str] = []
    for fact in expected_facts:
        f_fact = fold_text(fact)
        if not f_fact:
            continue
        if f_fact in folded_retrieved and f_fact in folded_utt:
            matched.append(fact)
    return bool(matched), matched


def compute_e02_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute E02 Tool Calling Evaluation metrics."""
    total = len(records)
    if total == 0:
        return {"total_cases": 0}

    selection_ok = sum(bool(r["tool_selection_ok"]) for r in records)

    arg_checked = [r for r in records if r["argument_accuracy"] is not None]
    arg_ok = sum(bool(r["argument_accuracy"]) for r in arg_checked)

    no_search_cases = [r for r in records if not r["expected_search_called"]]
    unnecessary_tool_calls = sum(
        1 for r in no_search_cases if r["unnecessary_tool_call"]
    )

    total_tool_invocations = sum(r["total_tool_calls"] for r in records)
    successful_tool_invocations = sum(r["successful_tool_calls"] for r in records)

    budget_violations = sum(bool(r["budget_violation"]) for r in records)

    util_eligible = [r for r in records if r["expected_search_called"]]
    util_hits = sum(bool(r["tool_result_utilized"]) for r in util_eligible)

    by_situation: dict[str, dict[str, int]] = {}
    for rec in records:
        sit = rec["situation"]
        bucket = by_situation.setdefault(
            sit, {"total": 0, "selection_ok": 0, "utilized": 0}
        )
        bucket["total"] += 1
        bucket["selection_ok"] += int(bool(rec["tool_selection_ok"]))
        bucket["utilized"] += int(bool(rec["tool_result_utilized"]))

    return {
        "total_cases": total,
        "tool_selection_accuracy": safe_rate(selection_ok, total),
        "argument_accuracy": safe_rate(arg_ok, len(arg_checked)),
        "unnecessary_tool_call_rate": safe_rate(
            unnecessary_tool_calls, len(no_search_cases)
        ),
        "tool_success_rate": safe_rate(
            successful_tool_invocations, total_tool_invocations
        ),
        "budget_violation_rate": safe_rate(budget_violations, total),
        "tool_result_utilization_rate": safe_rate(util_hits, len(util_eligible)),
        "counts": {
            "selection_ok": selection_ok,
            "argument_ok": arg_ok,
            "argument_checked": len(arg_checked),
            "unnecessary_tool_calls": unnecessary_tool_calls,
            "no_search_eligible": len(no_search_cases),
            "successful_tool_calls": successful_tool_invocations,
            "total_tool_calls": total_tool_invocations,
            "budget_violations": budget_violations,
            "utilized": util_hits,
            "utilization_eligible": len(util_eligible),
        },
        "by_situation": by_situation,
    }


def compute_weighted_rubric_score(scores: dict[str, float]) -> float:
    """Compute weighted 1-5 score using E03 rubric weights."""
    total = 0.0
    for key, weight in E03_RUBRIC_WEIGHTS.items():
        total += float(scores[key]) * weight
    return round(total, 3)


def compute_e03_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate E03 Question Quality rubric scores when judge ratings exist."""
    total = len(records)
    generated_probes = [
        r for r in records if r["actual_action"] in {"follow_up", "clarify"}
    ]
    judged = [r for r in records if r.get("judge_scores")]
    if not judged:
        return {
            "total_cases": total,
            "generated_probe_count": len(generated_probes),
            "judged_count": 0,
            "weighted_avg": None,
            "criteria_avg": None,
        }

    criteria_avg: dict[str, float] = {}
    for key in E03_RUBRIC_WEIGHTS:
        vals = [float(r["judge_scores"][key]) for r in judged if key in r["judge_scores"]]
        criteria_avg[key] = round(sum(vals) / len(vals), 3) if vals else 0.0
    weighted_vals = [float(r["weighted_score"]) for r in judged]
    return {
        "total_cases": total,
        "generated_probe_count": len(generated_probes),
        "judged_count": len(judged),
        "weighted_avg": round(sum(weighted_vals) / len(weighted_vals), 3),
        "good_rate_ge_4": safe_rate(
            sum(1 for v in weighted_vals if v >= 4.0), len(weighted_vals)
        ),
        "criteria_avg": criteria_avg,
    }


def compute_e07_config_metrics(
    turn_traces: list[dict[str, Any]],
    *,
    compaction_count: int,
    input_cost_per_m: float,
    cached_cost_per_m: float,
    output_cost_per_m: float,
) -> dict[str, Any]:
    """Compute E07 Performance & Cost metrics for one history strategy config."""
    turns = len(turn_traces)
    if turns == 0:
        return {"turns": 0}

    latencies = [float(t["latency_ms"]) for t in turn_traces]
    llm_calls = sum(int(t["llm_calls"]) for t in turn_traces)
    tool_calls = sum(int(t["tool_calls_count"]) for t in turn_traces)
    input_tokens = sum(int(t["prompt_tokens"]) for t in turn_traces)
    output_tokens = sum(int(t["completion_tokens"]) for t in turn_traces)

    provider_cached_reported = any(bool(t["provider_cached_reported"]) for t in turn_traces)
    provider_cached_tokens = sum(int(t["provider_cached_tokens"]) for t in turn_traces)
    estimated_cached_tokens = sum(int(t["estimated_cached_tokens"]) for t in turn_traces)

    effective_cached = (
        provider_cached_tokens if provider_cached_reported else estimated_cached_tokens
    )
    uncached_input = max(0, input_tokens - effective_cached)
    est_cost_usd = (
        uncached_input * input_cost_per_m
        + effective_cached * cached_cost_per_m
        + output_tokens * output_cost_per_m
    ) / 1_000_000.0
    uncached_cost_usd = (
        input_tokens * input_cost_per_m + output_tokens * output_cost_per_m
    ) / 1_000_000.0

    fallbacks = sum(int(bool(t["fallback_used"])) for t in turn_traces)
    return {
        "turns": turns,
        "latency_p50_ms": round(percentile(latencies, 0.50), 2),
        "latency_p95_ms": round(percentile(latencies, 0.95), 2),
        "latency_total_ms": round(sum(latencies), 2),
        "llm_calls_total": llm_calls,
        "llm_calls_per_turn": round(llm_calls / turns, 3),
        "tool_calls_total": tool_calls,
        "tool_calls_per_turn": round(tool_calls / turns, 3),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "provider_cached_reported": provider_cached_reported,
        "provider_cached_tokens": provider_cached_tokens,
        "estimated_cached_tokens": estimated_cached_tokens,
        "effective_cached_tokens": effective_cached,
        "cache_hit_ratio": safe_rate(effective_cached, input_tokens),
        "provider_cache_hit_ratio": (
            safe_rate(provider_cached_tokens, input_tokens)
            if provider_cached_reported
            else None
        ),
        "compaction_count": compaction_count,
        "compaction_frequency": round(compaction_count / turns, 3),
        "fallback_count": fallbacks,
        "fallback_rate": safe_rate(fallbacks, turns),
        "cost_per_interview_usd": round(est_cost_usd, 6),
        "cost_without_cache_usd": round(uncached_cost_usd, 6),
        "pricing_reference": {
            "input_per_m_usd": input_cost_per_m,
            "cached_per_m_usd": cached_cost_per_m,
            "output_per_m_usd": output_cost_per_m,
        },
    }
