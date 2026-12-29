"""Offline unit tests for the UC-04 evaluation suite, 10x3 solution oracle and skill contract."""

from pathlib import Path

from evals.uc04.run import (
    CORPUS,
    render_report,
    run_retry_and_skill_contract_suite,
)
from evals.uc04.solutions import load_benchmark_solutions, manual_expected_counts
from mocktrics.coding.grading import hidden_cases
from mocktrics.core.trace import Run
from mocktrics.knowledge import load_public


def test_uc04_benchmark_has_ten_tasks_and_three_distinct_tiers(tmp_path):
    bank = load_public(CORPUS)
    specs = load_benchmark_solutions(CORPUS, bank.coding_tasks)
    assert len(bank.coding_tasks) == 10
    assert len(specs) == 30

    run = Run(tmp_path)
    by_task: dict[str, dict[str, tuple[int, int, int]]] = {}
    for spec in specs:
        task = bank.coding_tasks[spec.task_id]
        hidden = hidden_cases(CORPUS, task, run)
        pub = manual_expected_counts(spec.task_id, spec.kind, task.tests)
        hid = manual_expected_counts(spec.task_id, spec.kind, hidden)
        by_task.setdefault(spec.task_id, {})[spec.kind] = (
            pub.passed + hid.passed,
            pub.failed + hid.failed,
            pub.errors + hid.errors,
        )

    for task_id, tiers in by_task.items():
        assert set(tiers) == {"correct", "partial", "wrong"}, task_id
        correct_pass, correct_fail, correct_err = tiers["correct"]
        partial_pass, partial_fail, partial_err = tiers["partial"]
        wrong_pass, wrong_fail, _ = tiers["wrong"]
        assert correct_fail == 0 and correct_err == 0 and correct_pass >= 32
        assert partial_pass > 0 and (partial_fail + partial_err) > 0, task_id
        assert wrong_pass == 0 and wrong_fail >= 32, task_id


def test_uc04_retry_and_skill_contract_suite_passes():
    bank = load_public(Path("data/knowledge"))
    report = run_retry_and_skill_contract_suite(bank)
    assert report["passed"] is True
    assert report["retry_attempts_on_sandbox_failure"] == 3
    assert report["system_error_not_penalized_ok"] is True
    assert report["skill_contract_complete"] is True
    assert report["results_schema_ok"] is True


def test_uc04_report_renderer_includes_all_criteria():
    sample = {
        "passed": True,
        "benchmark_10x3": {
            "total_tasks": 10,
            "total_solutions": 30,
            "matched_solutions": 30,
            "match_rate": 1.0,
            "passed": True,
            "rows": [],
        },
        "malicious_isolation": {
            "total": 13,
            "blocked": 13,
            "block_rate": 1.0,
            "passed": True,
            "cases": [],
        },
        "minimum_cases": {
            "total": 6,
            "passed_count": 6,
            "passed": True,
            "cases": {},
        },
        "transcript_leak_audit": {
            "sessions_scanned": 4,
            "total_leaks": 0,
            "passed": True,
            "details": [],
        },
        "retry_and_skill_contract": {
            "passed": True,
            "retry_attempts_on_sandbox_failure": 3,
            "results_schema_ok": True,
        },
    }
    md = render_report(sample)
    assert "10 tasks × 3 solutions" in md
    assert "0 leaks" in md
    assert "6/6" in md
