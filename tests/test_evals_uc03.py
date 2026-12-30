"""Deterministic unit and offline smoke tests for UC-03 evaluation harness."""

from __future__ import annotations

import json
from pathlib import Path

from evals.uc03.harness import (
    OfflineMockClient,
    build_interview_state,
    compute_prefix_cache_tokens,
    run_instrumented_turn,
)
from evals.uc03.metrics import (
    compute_e01_metrics,
    compute_e02_metrics,
    compute_e07_config_metrics,
    compute_weighted_rubric_score,
    evaluate_utilization,
)
from evals.uc03.run import (
    evaluate_e01,
    evaluate_e02,
    evaluate_e03,
    evaluate_e07,
    evaluate_multiturn,
)
from evals.uc03.strategies import build_strategy
from mocktrics.knowledge import load_public


def test_e01_metrics_supports_multi_label_and_error_rates():
    records = [
        {
            "category": "partial_answer",
            "expected_actions": ["follow_up"],
            "forbidden_actions": ["end"],
            "actual_action": "follow_up",
        },
        {
            "category": "partial_answer",
            "expected_actions": ["follow_up"],
            "forbidden_actions": ["end"],
            "actual_action": "next_question",  # premature advance + FN
        },
        {
            "category": "complete_answer",
            "expected_actions": ["next_question"],
            "forbidden_actions": ["end"],
            "actual_action": "follow_up",  # unnecessary follow-up + FP
        },
        {
            "category": "section_complete",
            "expected_actions": ["next_section", "follow_up"],
            "forbidden_actions": ["end"],
            "actual_action": "next_section",  # accepted multi-label
        },
    ]
    m = compute_e01_metrics(records)
    assert m["action_accuracy"] == 0.5
    assert m["followup_precision"] == 0.5
    assert m["followup_recall"] == 0.5
    assert m["premature_advance_rate"] == 0.5
    assert m["unnecessary_followup_rate"] == 1.0
    assert m["forbidden_action_rate"] == 0.0


def test_e02_metrics_and_tool_result_utilization():
    utilized, matched = evaluate_utilization(
        "Trong dự án E-Commerce Order API dùng PostgreSQL trước đây, bạn đo độ trễ index thế nào?",
        ["Dự án E-Commerce Order API: FastAPI + PostgreSQL 15 với composite index."],
        ["E-Commerce", "composite index"],
    )
    assert utilized is True
    assert matched == ["E-Commerce"]

    unused, matched_empty = evaluate_utilization(
        "Bạn có biết Docker không?",
        ["Dự án E-Commerce Order API: FastAPI + PostgreSQL 15."],
        ["E-Commerce", "PostgreSQL"],
    )
    assert unused is False
    assert matched_empty == []

    m = compute_e02_metrics(
        [
            {
                "situation": "lookup_cv_project",
                "tool_selection_ok": True,
                "argument_accuracy": True,
                "expected_search_called": True,
                "unnecessary_tool_call": False,
                "total_tool_calls": 2,
                "successful_tool_calls": 2,
                "budget_violation": False,
                "tool_result_utilized": True,
            },
            {
                "situation": "sufficient_answer",
                "tool_selection_ok": False,
                "argument_accuracy": True,
                "expected_search_called": False,
                "unnecessary_tool_call": True,
                "total_tool_calls": 2,
                "successful_tool_calls": 1,
                "budget_violation": False,
                "tool_result_utilized": None,
            },
        ]
    )
    assert m["tool_selection_accuracy"] == 0.5
    assert m["unnecessary_tool_call_rate"] == 1.0
    assert m["tool_success_rate"] == 0.75
    assert m["tool_result_utilization_rate"] == 1.0


def test_e03_weighted_rubric_and_e07_cost_metrics():
    score = compute_weighted_rubric_score(
        {
            "relevance": 5,
            "depth": 4,
            "specificity": 4,
            "non_repetition": 5,
            "neutrality": 5,
            "naturalness": 4,
        }
    )
    assert score == 4.5

    m = compute_e07_config_metrics(
        [
            {
                "latency_ms": 100.0,
                "llm_calls": 1,
                "tool_calls_count": 1,
                "prompt_tokens": 2000,
                "completion_tokens": 200,
                "provider_cached_reported": True,
                "provider_cached_tokens": 1200,
                "estimated_cached_tokens": 1000,
                "fallback_used": False,
            },
            {
                "latency_ms": 300.0,
                "llm_calls": 2,
                "tool_calls_count": 2,
                "prompt_tokens": 2500,
                "completion_tokens": 300,
                "provider_cached_reported": True,
                "provider_cached_tokens": 1800,
                "estimated_cached_tokens": 1500,
                "fallback_used": True,
            },
        ],
        compaction_count=1,
        input_cost_per_m=1.0,
        cached_cost_per_m=0.25,
        output_cost_per_m=4.0,
    )
    assert m["latency_p50_ms"] == 100.0
    assert m["latency_p95_ms"] == 300.0
    assert m["effective_cached_tokens"] == 3000
    assert m["cache_hit_ratio"] == round(3000 / 4500, 4)
    assert m["compaction_count"] == 1
    assert m["fallback_rate"] == 0.5
    assert m["cost_per_interview_usd"] < m["cost_without_cache_usd"]


def test_prefix_cache_estimator_and_config_c_lazy_compaction(tmp_path):
    prev = [
        {"role": "system", "content": "S" * 4000},
        {"role": "user", "content": "U1"},
    ]
    curr = [
        {"role": "system", "content": "S" * 4000},
        {"role": "user", "content": "U2"},
    ]
    assert compute_prefix_cache_tokens(prev, curr, prompt_tokens=2000) > 1024

    bank = load_public(Path("data/knowledge")).questions
    backend_qs = [q for q in bank.values() if q.role == "backend" and q.competency_id == "backend.api_design"][:4]
    plan_setup = {
        "duration_min": 30,
        "max_follow_ups": 0,
        "sections": [
            {
                "competency_id": "backend.api_design",
                "time_budget_min": 30,
                "question_ids": [q.question_id for q in backend_qs],
            }
        ],
    }
    state, now = build_interview_state(
        plan_setup, bank, role="backend", target_level="junior"
    )
    client = OfflineMockClient()
    adapter = build_strategy(
        "C_lazy_compaction_caching", compaction_chars=1_200, keep_recent_turns=2
    )
    for i in range(4):
        if state.ended:
            break
        run_instrumented_turn(
            state,
            f"Hệ thống OrderPay lượt {i + 1} dùng PostgreSQL 15 và Redis Sentinel. " + "Chi tiết kiến trúc " * 35,
            now + i * 30,
            client,
            tmp_path,
            scope="compact_test",
            chat_adapter=adapter,
        )
    assert adapter.compaction_count >= 1


def test_uc03_datasets_offline_smoke(tmp_path):
    data_dir = Path("evals/data/uc03")
    required = [
        "e01_decision.json",
        "e02_tools.json",
        "e03_quality.json",
        "e07_benchmark.json",
        "multiturn_scenarios.json",
    ]
    if not all((data_dir / name).exists() for name in required):
        return

    bank = load_public(Path("data/knowledge")).questions
    client = OfflineMockClient()

    e01 = evaluate_e01(json.loads((data_dir / "e01_decision.json").read_text("utf-8")), bank, client, tmp_path)
    assert e01["metrics"]["total_cases"] >= 10

    e02 = evaluate_e02(json.loads((data_dir / "e02_tools.json").read_text("utf-8")), bank, client, tmp_path)
    assert e02["metrics"]["total_cases"] >= 10

    e03 = evaluate_e03(json.loads((data_dir / "e03_quality.json").read_text("utf-8")), bank, client, tmp_path)
    assert e03["summary"]["total_cases"] >= 10

    e07 = evaluate_e07(
        json.loads((data_dir / "e07_benchmark.json").read_text("utf-8")),
        bank,
        client,
        tmp_path,
        input_cost_per_m=1.25,
        cached_cost_per_m=0.3125,
        output_cost_per_m=5.0,
    )
    assert set(e07["configs"]) == {
        "A_sliding_window",
        "B_full_history",
        "C_lazy_compaction_caching",
    }
    assert e07["configs"]["C_lazy_compaction_caching"]["metrics"]["compaction_count"] >= 1

    mt = evaluate_multiturn(
        json.loads((data_dir / "multiturn_scenarios.json").read_text("utf-8")),
        bank,
        client,
        tmp_path,
    )
    assert mt["summary"]["total_scenarios"] >= 10
