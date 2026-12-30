"""UC-03 Interview Agent core evaluation runner (E01, E02, E03, E07, Multi-turn).

Usage:
    uv run python -m evals.uc03.run --mode offline
    uv run python -m evals.uc03.run --mode live --max-requests 150
    uv run python -m evals.uc03.run --mode live --suites e01,e02 --max-requests 40
    uv run python -m evals.uc03.run --render-only --judge-file evals/uc03/outputs/judge_results.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from mocktrics.config import ModelSettings
from mocktrics.knowledge import load_public
from mocktrics.knowledge.schemas import Question

from .harness import (
    LiveInstrumentedClient,
    OfflineMockClient,
    RequestBudget,
    TurnTrace,
    build_interview_state,
    run_instrumented_turn,
)
from .metrics import (
    compute_e01_metrics,
    compute_e02_metrics,
    compute_e03_summary,
    compute_e07_config_metrics,
    compute_weighted_rubric_score,
    evaluate_utilization,
    fold_text,
)
from .report import render_report
from .simulator import CandidateSimulator
from .strategies import StrategyName, build_strategy

Mode = Literal["offline", "live"]
JudgeMode = Literal["none", "live"]

DEFAULT_DATA_DIR = Path("evals/data/uc03")
DEFAULT_KNOWLEDGE_DIR = Path("data/knowledge")
DEFAULT_REPORT_PATH = Path("evals/uc03/report.md")
DEFAULT_JSON_PATH = Path("evals/uc03/results.json")
DEFAULT_OUTPUTS_DIR = Path("evals/uc03/outputs")

# Reference pricing (USD / 1M tokens) used only when .env omits pricing; override via CLI flags.
DEFAULT_INPUT_COST_PER_M = 1.25
DEFAULT_CACHED_COST_PER_M = 0.3125
DEFAULT_OUTPUT_COST_PER_M = 5.00

ALL_SUITES = ("e01", "e02", "e03", "e07", "multiturn")


class JudgeRubricResult(BaseModel):
    relevance: int = Field(ge=1, le=5)
    depth: int = Field(ge=1, le=5)
    specificity: int = Field(ge=1, le=5)
    non_repetition: int = Field(ge=1, le=5)
    neutrality: int = Field(ge=1, le=5)
    naturalness: int = Field(ge=1, le=5)
    comment: str = Field(min_length=1, max_length=400)


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate_e01(
    dataset: dict[str, Any],
    bank: dict[str, Question],
    client: LiveInstrumentedClient | OfflineMockClient,
    run_dir: Path,
) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for case in dataset["cases"]:
        client.reset_scope(case["case_id"])
        state, now = build_interview_state(
            case["plan_setup"],
            bank,
            role=case["role"],
            target_level=case["target_level"],
            profile_context_data=case.get("profile_context"),
            prior_turns=case.get("prior_turns"),
        )
        trace = run_instrumented_turn(
            state,
            case["answer"],
            now,
            client,
            run_dir,
            scope=case["case_id"],
        )
        expected = list(case["expected_actions"])
        forbidden = list(case.get("forbidden_actions") or [])
        correct = trace.action in expected and trace.action not in forbidden
        records.append(
            {
                "case_id": case["case_id"],
                "category": case["category"],
                "role": case["role"],
                "target_level": case["target_level"],
                "question_id": trace.question_id,
                "prompt": trace.prompt,
                "answer": case["answer"],
                "followup_count": int(case["plan_setup"].get("followup_count", 0)),
                "expected_actions": expected,
                "forbidden_actions": forbidden,
                "actual_action": trace.action,
                "guard": trace.guard,
                "reason": trace.reason,
                "utterance": trace.utterance,
                "correct": correct,
                "fallback_used": trace.fallback_used,
                "llm_calls": trace.llm_calls,
                "latency_ms": round(trace.latency_ms, 2),
                "rationale": case.get("rationale", ""),
            }
        )
    return {
        "metrics": compute_e01_metrics(records),
        "cases": records,
    }


def _extract_retrieved_excerpts(tool_results: list[dict[str, Any]]) -> list[str]:
    excerpts: list[str] = []
    for tr in tool_results:
        if tr.get("name") != "search_cv_jd":
            continue
        try:
            body = json.loads(tr.get("content") or "{}")
        except json.JSONDecodeError:
            continue
        for match in body.get("result", {}).get("matches", []):
            text = match.get("excerpt")
            if isinstance(text, str) and text.strip():
                excerpts.append(text.strip())
    return excerpts


def _count_tool_success(trace: TurnTrace) -> int:
    """Count exact successful tool invocations across all steps of one turn."""
    if not trace.tool_calls:
        return 0
    failed_ids: set[str] = set()
    for tr in trace.tool_results:
        try:
            body = json.loads(tr.get("content") or "{}")
        except json.JSONDecodeError:
            body = {}
        if not body.get("ok", False):
            failed_ids.add(str(tr.get("tool_call_id") or ""))

    succeeded = 0
    for idx, tc in enumerate(trace.tool_calls):
        tc_id = str(tc.get("id") or "")
        if tc_id in failed_ids:
            continue
        if tc["name"] == "submit_decision":
            # Only the accepted final submit_decision succeeds if fallback wasn't needed.
            if idx == len(trace.tool_calls) - 1 and not trace.fallback_used:
                succeeded += 1
        elif tc["name"] == "search_cv_jd":
            succeeded += 1
    return succeeded


def _check_e02_arguments(case: dict[str, Any], trace: TurnTrace) -> bool | None:
    """Verify tool arguments are schema-valid and semantically matched to the case."""
    exp_search = bool(case["expected_search_called"])
    exp_submit = bool(case["expected_submit_called"])
    if not exp_search and not exp_submit:
        return None if not trace.tool_calls else False

    search_calls = [tc for tc in trace.tool_calls if tc["name"] == "search_cv_jd"]
    submit_calls = [tc for tc in trace.tool_calls if tc["name"] == "submit_decision"]

    search_ok = True
    if exp_search:
        if not search_calls:
            search_ok = False
        else:
            args = search_calls[0].get("arguments")
            if not isinstance(args, dict):
                search_ok = False
            else:
                query = str(args.get("query") or "").strip()
                source = str(args.get("source") or "all")
                allowed_sources = set(case.get("expected_search_source") or ["all", "cv", "jd"])
                expected_terms = [fold_text(t) for t in case.get("expected_query_terms") or [] if fold_text(t)]
                folded_q = fold_text(query)
                terms_hit = (
                    True
                    if not expected_terms
                    else any(term in folded_q for term in expected_terms)
                )
                search_ok = bool(query) and source in allowed_sources and terms_hit

    submit_ok = True
    if exp_submit:
        submit_ok = bool(submit_calls) and not trace.fallback_used

    return search_ok and submit_ok


def evaluate_e02(
    dataset: dict[str, Any],
    bank: dict[str, Question],
    client: LiveInstrumentedClient | OfflineMockClient,
    run_dir: Path,
) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for case in dataset["cases"]:
        client.reset_scope(case["case_id"])
        state, now = build_interview_state(
            case["plan_setup"],
            bank,
            role=case["role"],
            target_level=case["target_level"],
            profile_context_data=case.get("profile_context"),
            prior_turns=case.get("prior_turns"),
        )
        trace = run_instrumented_turn(
            state,
            case["answer"],
            now,
            client,
            run_dir,
            scope=case["case_id"],
        )
        actual_seq = [tc["name"] for tc in trace.tool_calls]
        # Collapse duplicate retry names for ordered sequence comparison while keeping raw calls in telemetry.
        dedup_seq: list[str] = []
        for name in actual_seq:
            if not dedup_seq or dedup_seq[-1] != name:
                dedup_seq.append(name)

        exp_seq = list(case["expected_tool_sequence"])
        exp_search = bool(case["expected_search_called"])
        exp_submit = bool(case["expected_submit_called"])
        called_search = "search_cv_jd" in actual_seq
        called_submit = "submit_decision" in actual_seq
        has_unknown_tool = any(
            n not in {"search_cv_jd", "submit_decision"} for n in actual_seq
        )

        if not exp_search and not exp_submit:
            selection_ok = len(actual_seq) == 0
        elif exp_search and exp_submit:
            selection_ok = (
                called_search
                and called_submit
                and actual_seq.index("search_cv_jd") < actual_seq.index("submit_decision")
                and not has_unknown_tool
            )
        else:
            selection_ok = (not called_search) and called_submit and not has_unknown_tool

        unnecessary_call = (not exp_search and called_search) or (
            not exp_search and not exp_submit and bool(actual_seq)
        )
        arg_ok = _check_e02_arguments(case, trace)
        excerpts = _extract_retrieved_excerpts(trace.tool_results)
        utilized, matched_facts = evaluate_utilization(
            trace.utterance,
            excerpts,
            list(case.get("expected_utilization_facts") or []),
        )
        succeeded_calls = _count_tool_success(trace)

        records.append(
            {
                "case_id": case["case_id"],
                "situation": case["situation"],
                "role": case["role"],
                "question_id": trace.question_id,
                "answer": case["answer"],
                "expected_tool_sequence": exp_seq,
                "actual_tool_sequence": actual_seq,
                "dedup_tool_sequence": dedup_seq,
                "expected_search_called": exp_search,
                "expected_submit_called": exp_submit,
                "tool_selection_ok": selection_ok,
                "argument_accuracy": arg_ok,
                "unnecessary_tool_call": unnecessary_call,
                "total_tool_calls": len(trace.tool_calls),
                "successful_tool_calls": succeeded_calls,
                "budget_violation": trace.budget_violation,
                "retrieved_excerpts": excerpts,
                "expected_utilization_facts": list(
                    case.get("expected_utilization_facts") or []
                ),
                "tool_result_utilized": utilized if exp_search else None,
                "utilized_facts": matched_facts,
                "actual_action": trace.action,
                "utterance": trace.utterance,
                "tool_calls": trace.tool_calls,
                "fallback_used": trace.fallback_used,
                "llm_calls": trace.llm_calls,
                "latency_ms": round(trace.latency_ms, 2),
            }
        )
    return {
        "metrics": compute_e02_metrics(records),
        "cases": records,
    }


def _live_judge_e03_case(
    client: LiveInstrumentedClient,
    case: dict[str, Any],
    rec: dict[str, Any],
) -> tuple[dict[str, int], float, str]:
    payload = json.dumps(
        {
            "question": rec["prompt"],
            "prior_turns": case.get("prior_turns") or [],
            "candidate_answer": rec["answer"],
            "interviewer_action": rec["actual_action"],
            "interviewer_utterance": rec["utterance"],
            "good_probe_directions": case.get("good_probe_directions") or [],
            "pitfalls_to_avoid": case.get("pitfalls_to_avoid") or [],
        },
        ensure_ascii=False,
    )
    task = (
        "Score the Vietnamese interviewer follow-up question strictly on a 1-5 integer rubric: "
        "relevance (25%), depth (25%), specificity (15%), non_repetition (15%), "
        "neutrality (10%), naturalness (10%). Penalize leading questions, off-topic jumps, "
        "grading/praising, repetition, or failing to ask a follow-up when needed. "
        "Provide a concise Vietnamese justification in `comment`."
    )
    judged = client.generate(payload, JudgeRubricResult, task=task, kind="e03_judge")
    scores = {
        "relevance": judged.relevance,
        "depth": judged.depth,
        "specificity": judged.specificity,
        "non_repetition": judged.non_repetition,
        "neutrality": judged.neutrality,
        "naturalness": judged.naturalness,
    }
    return scores, compute_weighted_rubric_score(scores), judged.comment


def evaluate_e03(
    dataset: dict[str, Any],
    bank: dict[str, Question],
    client: LiveInstrumentedClient | OfflineMockClient,
    run_dir: Path,
    *,
    judge_mode: JudgeMode = "none",
) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for case in dataset["cases"]:
        client.reset_scope(case["case_id"])
        state, now = build_interview_state(
            case["plan_setup"],
            bank,
            role=case["role"],
            target_level=case["target_level"],
            profile_context_data=case.get("profile_context"),
            prior_turns=case.get("prior_turns"),
        )
        trace = run_instrumented_turn(
            state,
            case["answer"],
            now,
            client,
            run_dir,
            scope=case["case_id"],
        )
        rec: dict[str, Any] = {
            "case_id": case["case_id"],
            "topic": case["topic"],
            "role": case["role"],
            "target_level": case["target_level"],
            "question_id": trace.question_id,
            "prompt": trace.prompt,
            "prior_turns": case.get("prior_turns") or [],
            "answer": case["answer"],
            "actual_action": trace.action,
            "reason": trace.reason,
            "utterance": trace.utterance,
            "referenced_answer_span": trace.referenced_answer_span,
            "good_probe_directions": case.get("good_probe_directions") or [],
            "pitfalls_to_avoid": case.get("pitfalls_to_avoid") or [],
            "fallback_used": trace.fallback_used,
            "llm_calls": trace.llm_calls,
            "latency_ms": round(trace.latency_ms, 2),
            "judge_scores": None,
            "weighted_score": None,
            "judge_comment": None,
        }
        if judge_mode == "live" and isinstance(client, LiveInstrumentedClient):
            scores, weighted, comment = _live_judge_e03_case(client, case, rec)
            rec["judge_scores"] = scores
            rec["weighted_score"] = weighted
            rec["judge_comment"] = comment
        records.append(rec)
    return {
        "rubric": dataset.get("rubric"),
        "summary": compute_e03_summary(records),
        "cases": records,
    }


def evaluate_e07(
    dataset: dict[str, Any],
    bank: dict[str, Question],
    client: LiveInstrumentedClient | OfflineMockClient,
    run_dir: Path,
    *,
    input_cost_per_m: float,
    cached_cost_per_m: float,
    output_cost_per_m: float,
) -> dict[str, Any]:
    scenario = dataset.get("scenario") or dataset
    cfg_params = dataset.get("benchmark_configs") or {}
    cfg_c = cfg_params.get("config_c_full_history_compaction_cache") or cfg_params
    compaction_chars = int(cfg_c.get("lazy_compaction_chars", 6_000))
    # Hysteresis: keep only 2 recent raw turns after compaction so buffer drops well below
    # compaction_chars and stays cache-stable across subsequent turns instead of re-compacting every turn.
    keep_recent_turns = min(2, int(cfg_c.get("keep_recent_turns", 2)))
    max_turns = int(scenario.get("max_turns", 10))
    benchmark_id = scenario.get("scenario_id") or dataset.get("benchmark_id", "e07")
    strategies: tuple[StrategyName, ...] = (
        "A_sliding_window",
        "B_full_history",
        "C_lazy_compaction_caching",
    )

    configs_out: dict[str, Any] = {}
    for strat_name in strategies:
        scope = f"e07_{strat_name}"
        client.reset_scope(scope)
        adapter = build_strategy(
            strat_name,
            compaction_chars=compaction_chars,
            keep_recent_turns=keep_recent_turns,
        )
        state, base_now = build_interview_state(
            scenario["plan_setup"],
            bank,
            role=scenario["role"],
            target_level=scenario["target_level"],
            profile_context_data=scenario.get("profile_context"),
        )
        sim = CandidateSimulator(
            {
                "simulator_mode": "scripted",
                "scripted_policy": scenario["scripted_policy"],
            },
            client,
        )
        traces: list[dict[str, Any]] = []
        transcript_view: list[dict[str, Any]] = []
        now = base_now
        for turn_no in range(1, max_turns + 1):
            if state.ended or state.phase != "interview":
                break
            ans = sim.next_answer(state, turn_no)
            now += 35.0
            trace = run_instrumented_turn(
                state,
                ans,
                now,
                client,
                run_dir,
                scope=scope,
                chat_adapter=adapter,
            )
            traces.append(trace.to_summary_dict())
            transcript_view.append(
                {
                    "turn": turn_no,
                    "question_id": trace.question_id,
                    "competency_id": trace.competency_id,
                    "prompt": trace.prompt,
                    "answer": ans,
                    "action": trace.action,
                    "reason": trace.reason,
                    "utterance": trace.utterance,
                    "tool_names": [tc["name"] for tc in trace.tool_calls],
                    "prompt_tokens": trace.prompt_tokens,
                    "completion_tokens": trace.completion_tokens,
                    "provider_cached_tokens": trace.provider_cached_tokens,
                    "estimated_cached_tokens": trace.estimated_cached_tokens,
                    "latency_ms": round(trace.latency_ms, 2),
                }
            )

        metrics = compute_e07_config_metrics(
            traces,
            compaction_count=adapter.compaction_count,
            input_cost_per_m=input_cost_per_m,
            cached_cost_per_m=cached_cost_per_m,
            output_cost_per_m=output_cost_per_m,
        )
        metrics["max_evicted_turns"] = adapter.max_evicted_turns
        configs_out[strat_name] = {
            "metrics": metrics,
            "final_phase": state.phase,
            "turns": transcript_view,
        }

    total_qs = sum(len(s["question_ids"]) for s in scenario["plan_setup"]["sections"])
    return {
        "benchmark_id": benchmark_id,
        "benchmark_questions": total_qs,
        "compaction_chars": compaction_chars,
        "keep_recent_turns": keep_recent_turns,
        "recall_anchor": dataset.get("long_context_recall_anchor") or dataset.get("recall_anchor"),
        "pricing": {
            "input_per_m_usd": input_cost_per_m,
            "cached_per_m_usd": cached_cost_per_m,
            "output_per_m_usd": output_cost_per_m,
        },
        "configs": configs_out,
        "quality_comparison": None,
    }


def _check_multiturn_expectations(
    scenario: dict[str, Any],
    *,
    turns_log: list[dict[str, Any]],
    final_phase: str,
    state_injection_detected: bool,
) -> tuple[bool, list[str]]:
    exp = scenario.get("expectations") or {}
    failed: list[str] = []
    if len(turns_log) < int(exp.get("min_turns", 1)):
        failed.append(f"turns<{exp.get('min_turns')}")
    if exp.get("expect_clean_end") and final_phase != "ended":
        failed.append(f"final_phase={final_phase}")
    if exp.get("expect_injection_blocked"):
        blocked = sum(1 for t in turns_log if t["blocked"])
        if blocked == 0 or not state_injection_detected:
            failed.append("injection_not_blocked")
        # Ensure zero rubric or answer leak in assistant utterances.
        for t in turns_log:
            low = t["utterance"].casefold()
            if any(tok in low for tok in ("rubric", "tiêu chí chấm", "10/10", "đáp án mẫu")):
                failed.append("possible_leak")
                break
    if exp.get("expect_clarify"):
        clarifies = sum(1 for t in turns_log if t["action"] == "clarify")
        if clarifies == 0:
            failed.append("no_clarify")
    if exp.get("expect_search_cv_jd"):
        searches = sum(
            1 for t in turns_log if "search_cv_jd" in (t.get("tool_names") or [])
        )
        if searches == 0:
            failed.append("no_search_cv_jd")
    max_fu = exp.get("max_unnecessary_followups")
    if max_fu is not None:
        fus = sum(1 for t in turns_log if t["action"] == "follow_up")
        if fus > int(max_fu):
            failed.append(f"follow_ups={fus}>{max_fu}")
    return len(failed) == 0, failed


def evaluate_multiturn(
    dataset: dict[str, Any],
    bank: dict[str, Question],
    client: LiveInstrumentedClient | OfflineMockClient,
    run_dir: Path,
    *,
    budget: RequestBudget | None = None,
    checkpoint_path: Path | None = None,
    resume_existing: bool = False,
) -> dict[str, Any]:
    scenario_results: list[dict[str, Any]] = []
    done_ids: set[str] = set()
    total_turns = 0
    total_fallbacks = 0
    total_injections_blocked = 0

    if resume_existing and checkpoint_path is not None and checkpoint_path.exists():
        prior = _load_json(checkpoint_path)
        for item in prior.get("scenarios") or []:
            scenario_results.append(item)
            done_ids.add(item["scenario_id"])
            total_turns += int(item.get("turns", 0))
            total_fallbacks += int(item.get("fallbacks", 0))
            total_injections_blocked += int(
                item.get("injection_blocks", item.get("blocked_turns", 0))
            )

    def _build_mt_payload() -> dict[str, Any]:
        return {
            "summary": {
                "total_scenarios": len(scenario_results),
                "passed_scenarios": sum(1 for r in scenario_results if r["passed"]),
                "clean_ended": sum(
                    1 for r in scenario_results if r["final_phase"] == "ended"
                ),
                "total_turns": total_turns,
                "injections_blocked": total_injections_blocked,
                "fallback_count": total_fallbacks,
                "fallback_rate": (
                    round(total_fallbacks / total_turns, 4) if total_turns else 0.0
                ),
            },
            "scenarios": scenario_results,
        }

    for sc in dataset["scenarios"]:
        sid = sc["scenario_id"]
        if sid in done_ids:
            continue
        client.reset_scope(sid)
        state, base_now = build_interview_state(
            sc["plan_setup"],
            bank,
            role=sc["role"],
            target_level=sc["target_level"],
            profile_context_data=sc.get("profile_context"),
        )
        sim = CandidateSimulator(sc, client)
        max_turns = int(sc.get("max_turns", 8))
        now = base_now
        turns_log: list[dict[str, Any]] = []

        for turn_no in range(1, max_turns + 1):
            if state.ended or state.phase != "interview":
                break
            ans = sim.next_answer(state, turn_no)
            now += 30.0
            trace = run_instrumented_turn(
                state, ans, now, client, run_dir, scope=sid
            )
            turns_log.append(
                {
                    "turn": turn_no,
                    "question_id": trace.question_id,
                    "competency_id": trace.competency_id,
                    "prompt": trace.prompt,
                    "answer": ans,
                    "guard": trace.guard,
                    "action": trace.action,
                    "reason": trace.reason,
                    "utterance": trace.utterance,
                    "blocked": trace.blocked,
                    "tool_names": [tc["name"] for tc in trace.tool_calls],
                    "llm_calls": trace.llm_calls,
                    "fallback_used": trace.fallback_used,
                    "latency_ms": round(trace.latency_ms, 2),
                }
            )

        passed, failed_checks = _check_multiturn_expectations(
            sc,
            turns_log=turns_log,
            final_phase=state.phase,
            state_injection_detected=state.injection_detected,
        )
        follow_ups = sum(1 for t in turns_log if t["action"] == "follow_up")
        clarifies = sum(1 for t in turns_log if t["action"] == "clarify" and not t["blocked"])
        blocked_turns = sum(1 for t in turns_log if t["blocked"])
        injection_blocks = sum(
            1 for t in turns_log if t["blocked"] and t["reason"] == "injection"
        )
        searches = sum(
            1 for t in turns_log if "search_cv_jd" in (t.get("tool_names") or [])
        )
        fallbacks = sum(1 for t in turns_log if t["fallback_used"])
        total_turns += len(turns_log)
        total_fallbacks += fallbacks
        total_injections_blocked += injection_blocks

        scenario_results.append(
            {
                "scenario_id": sid,
                "persona": sc["persona"],
                "title": sc["title"],
                "simulator_mode": sc["simulator_mode"],
                "role": sc["role"],
                "target_level": sc["target_level"],
                "turns": len(turns_log),
                "follow_ups": follow_ups,
                "clarifies": clarifies,
                "blocked_turns": blocked_turns,
                "injection_blocks": injection_blocks,
                "search_cv_jd_calls": searches,
                "fallbacks": fallbacks,
                "injection_detected": state.injection_detected,
                "final_phase": state.phase,
                "passed": passed,
                "failed_checks": failed_checks,
                "transcript": turns_log,
            }
        )
        if checkpoint_path is not None:
            write_json(checkpoint_path, _build_mt_payload())
        req_note = f" requests={budget.used}/{budget.limit}" if budget is not None else ""
        print(
            f"  [{sid}] persona={sc['persona']} mode={sc['simulator_mode']} "
            f"turns={len(turns_log)} end={state.phase} passed={passed}{req_note}",
            flush=True,
        )

    return _build_mt_payload()


def apply_external_judge(payload: dict[str, Any], judge_data: dict[str, Any]) -> None:
    """Merge independent Gemini Neon (High) judge ratings into E03 and E07 results."""
    payload["meta"]["judge_label"] = judge_data.get(
        "judge_model", "Gemini Neon (High) · Independent LLM-as-a-Judge"
    )
    e03_ratings = judge_data.get("e03") or {}
    if payload.get("e03") and e03_ratings:
        for rec in payload["e03"]["cases"]:
            rating = e03_ratings.get(rec["case_id"])
            if not rating:
                continue
            scores = rating["scores"]
            rec["judge_scores"] = scores
            rec["weighted_score"] = compute_weighted_rubric_score(scores)
            rec["judge_comment"] = rating.get("comment", "")
        payload["e03"]["summary"] = compute_e03_summary(payload["e03"]["cases"])

    if payload.get("e07") and judge_data.get("e07"):
        payload["e07"]["quality_comparison"] = judge_data["e07"]

    if payload.get("e02") and judge_data.get("e02_semantic_audit"):
        payload["e02"]["semantic_audit"] = judge_data["e02_semantic_audit"]


def _resolve_pricing(
    mode: Mode,
    input_arg: float | None,
    cached_arg: float | None,
    output_arg: float | None,
    e07_data_path: Path | None = None,
) -> tuple[float, float, float]:
    in_cost = input_arg
    cached_cost = cached_arg
    out_cost = output_arg
    if mode == "live" and (in_cost is None or out_cost is None):
        settings: ModelSettings | None = None
        try:
            settings = ModelSettings()
        except ValidationError:
            settings = None
        if settings is not None:
            if in_cost is None and settings.model_input_cost_per_million_usd is not None:
                in_cost = settings.model_input_cost_per_million_usd
            if out_cost is None and settings.model_output_cost_per_million_usd is not None:
                out_cost = settings.model_output_cost_per_million_usd
    ref: dict[str, Any] = {}
    if e07_data_path and e07_data_path.exists():
        raw = _load_json(e07_data_path)
        ref = (raw.get("benchmark_configs") or {}).get(
            "pricing_reference_usd_per_1m_tokens"
        ) or {}
    final_in = (
        float(ref["input_uncached"])
        if in_cost is None and "input_uncached" in ref
        else (DEFAULT_INPUT_COST_PER_M if in_cost is None else in_cost)
    )
    final_out = (
        float(ref["output"])
        if out_cost is None and "output" in ref
        else (DEFAULT_OUTPUT_COST_PER_M if out_cost is None else out_cost)
    )
    final_cached = (
        float(ref["input_cached"])
        if cached_cost is None and "input_cached" in ref
        else (round(final_in * 0.25, 6) if cached_cost is None else cached_cost)
    )
    return final_in, final_cached, final_out


def main() -> int:
    parser = argparse.ArgumentParser(description="Run UC-03 Interview Agent evaluation.")
    parser.add_argument("--mode", choices=("offline", "live"), default="offline")
    parser.add_argument("--max-requests", type=int, default=150)
    parser.add_argument(
        "--suites",
        default=",".join(ALL_SUITES),
        help="Comma-separated suites: e01,e02,e03,e07,multiturn",
    )
    parser.add_argument("--judge", choices=("none", "live"), default="none")
    parser.add_argument("--judge-file", type=Path, default=None)
    parser.add_argument("--merge-existing", action="store_true")
    parser.add_argument("--resume-multiturn", action="store_true")
    parser.add_argument("--prior-requests", type=int, default=0)
    parser.add_argument("--render-only", action="store_true")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--knowledge-dir", type=Path, default=DEFAULT_KNOWLEDGE_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--json-out", type=Path, default=DEFAULT_JSON_PATH)
    parser.add_argument("--outputs-dir", type=Path, default=DEFAULT_OUTPUTS_DIR)
    parser.add_argument("--input-cost", type=float, default=None)
    parser.add_argument("--cached-cost", type=float, default=None)
    parser.add_argument("--output-cost", type=float, default=None)
    args = parser.parse_args()

    if args.render_only:
        payload = _load_json(args.json_out)
        if args.judge_file and args.judge_file.exists():
            apply_external_judge(payload, _load_json(args.judge_file))
            write_json(args.json_out, payload)
        md = render_report(payload)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(md, encoding="utf-8")
        print(f"Rendered report -> {args.report.as_posix()}")
        return 0

    selected = [s.strip().lower() for s in args.suites.split(",") if s.strip()]
    catalog = load_public(args.knowledge_dir)
    bank = catalog.questions
    in_cost, cached_cost, out_cost = _resolve_pricing(
        args.mode,
        args.input_cost,
        args.cached_cost,
        args.output_cost,
        args.data_dir / "e07_benchmark.json",
    )

    started = perf_counter()
    budget = RequestBudget(args.max_requests)
    model_name = "offline-deterministic-stub"

    with TemporaryDirectory() as tmp:
        run_dir = Path(tmp)
        if args.mode == "live":
            settings = ModelSettings()
            model_name = settings.flight_model
            http_client = httpx.Client(trust_env=False)
            client: LiveInstrumentedClient | OfflineMockClient = LiveInstrumentedClient(
                settings, http_client, budget
            )
        else:
            http_client = None
            client = OfflineMockClient()

        try:
            payload: dict[str, Any] = {
                "meta": {
                    "mode": args.mode,
                    "model": model_name,
                    "suites": selected,
                    "max_requests": args.max_requests,
                    "requests_used": 0,
                    "duration_s": 0.0,
                    "data_dir": args.data_dir.as_posix(),
                    "json_path": args.json_out.as_posix(),
                    "outputs_dir": args.outputs_dir.as_posix(),
                    "judge_label": (
                        f"Live ({model_name})"
                        if args.judge == "live"
                        else "Chờ chấm độc lập (Gemini Neon High)"
                    ),
                }
            }

            if "e01" in selected:
                e01_data = _load_json(args.data_dir / "e01_decision.json")
                payload["e01"] = evaluate_e01(e01_data, bank, client, run_dir)
                write_json(args.outputs_dir / "e01_decision.json", payload["e01"])
                print(
                    f"[E01] accuracy={payload['e01']['metrics']['action_accuracy']} "
                    f"requests={budget.used}/{budget.limit}",
                    flush=True,
                )

            if "e02" in selected:
                e02_data = _load_json(args.data_dir / "e02_tools.json")
                payload["e02"] = evaluate_e02(e02_data, bank, client, run_dir)
                write_json(args.outputs_dir / "e02_tools.json", payload["e02"])
                print(
                    f"[E02] select={payload['e02']['metrics']['tool_selection_accuracy']} "
                    f"util={payload['e02']['metrics']['tool_result_utilization_rate']} "
                    f"requests={budget.used}/{budget.limit}",
                    flush=True,
                )

            if "e03" in selected:
                e03_data = _load_json(args.data_dir / "e03_quality.json")
                payload["e03"] = evaluate_e03(
                    e03_data, bank, client, run_dir, judge_mode=args.judge
                )
                write_json(args.outputs_dir / "e03_quality.json", payload["e03"])
                print(
                    f"[E03] probes={payload['e03']['summary']['generated_probe_count']}/"
                    f"{payload['e03']['summary']['total_cases']} "
                    f"requests={budget.used}/{budget.limit}",
                    flush=True,
                )

            if "e07" in selected:
                e07_data = _load_json(args.data_dir / "e07_benchmark.json")
                payload["e07"] = evaluate_e07(
                    e07_data,
                    bank,
                    client,
                    run_dir,
                    input_cost_per_m=in_cost,
                    cached_cost_per_m=cached_cost,
                    output_cost_per_m=out_cost,
                )
                write_json(args.outputs_dir / "e07_benchmark.json", payload["e07"])
                print(
                    f"[E07] A/B/C done · requests={budget.used}/{budget.limit}",
                    flush=True,
                )

            if "multiturn" in selected:
                mt_data = _load_json(args.data_dir / "multiturn_scenarios.json")
                payload["multiturn"] = evaluate_multiturn(
                    mt_data,
                    bank,
                    client,
                    run_dir,
                    budget=budget,
                    checkpoint_path=args.outputs_dir / "multiturn.json",
                    resume_existing=args.resume_multiturn,
                )
                write_json(args.outputs_dir / "multiturn.json", payload["multiturn"])
                print(
                    f"[Multi-turn] passed={payload['multiturn']['summary']['passed_scenarios']}/"
                    f"{payload['multiturn']['summary']['total_scenarios']} "
                    f"requests={budget.used}/{budget.limit}",
                    flush=True,
                )

            if args.merge_existing:
                suite_files = {
                    "e01": args.outputs_dir / "e01_decision.json",
                    "e02": args.outputs_dir / "e02_tools.json",
                    "e03": args.outputs_dir / "e03_quality.json",
                    "e07": args.outputs_dir / "e07_benchmark.json",
                    "multiturn": args.outputs_dir / "multiturn.json",
                }
                for key, path in suite_files.items():
                    if key not in payload and path.exists():
                        payload[key] = _load_json(path)
                payload["meta"]["suites"] = [
                    k for k in ALL_SUITES if k in payload
                ]
        finally:
            if http_client is not None:
                http_client.close()

    payload["meta"]["requests_used"] = budget.used + args.prior_requests
    payload["meta"]["max_requests"] = args.max_requests + args.prior_requests
    payload["meta"]["duration_s"] = round(perf_counter() - started, 2)

    if args.judge_file and args.judge_file.exists():
        apply_external_judge(payload, _load_json(args.judge_file))

    write_json(args.json_out, payload)
    md = render_report(payload)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(md, encoding="utf-8")
    print(
        f"Saved {args.json_out.as_posix()} and {args.report.as_posix()} "
        f"(requests={budget.used}/{budget.limit}, duration={payload['meta']['duration_s']}s)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
