"""Vietnamese Markdown report renderer for UC-03 Interview Agent evaluation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


def _pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.1f}%"


def _num(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "—"
    if isinstance(value, int):
        return f"{value:,}"
    return f"{value:.{digits}f}"


def _usd(value: float | None) -> str:
    if value is None:
        return "—"
    return f"${value:.5f}"


def render_report(payload: dict[str, Any]) -> str:
    """Render concise core UC-03 evaluation Markdown report matching uc01/uc02 style."""
    meta = payload["meta"]
    now_str = datetime.now(UTC).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    e01 = payload.get("e01")
    e02 = payload.get("e02")
    e03 = payload.get("e03")
    e07 = payload.get("e07")
    mt = payload.get("multiturn")

    lines: list[str] = [
        "# Báo cáo Đánh giá UC-03 · Interview Agent (Nội dung Core)",
        "",
        f"- **Thời gian chạy:** `{now_str}`",
        (
            f"- **Chế độ:** `{meta['mode']}` · **Mô hình:** `{meta['model']}` · "
            f"**Thời lượng:** `{meta['duration_s']:.2f}s` · **LLM requests:** `{meta['requests_used']}/{meta['max_requests']}`"
        ),
        "- **Phạm vi:** Vòng hỏi đáp lõi (`phase=interview`, `search_cv_jd` + `submit_decision`, không bao gồm `intro`/`coding`/`wrap_up_offer`)",
        f"- **Dữ liệu:** `{meta['data_dir']}` · **JSON kết quả:** `{meta['json_path']}` · **Chi tiết:** `{meta['outputs_dir']}/`",
        f"- **Chấm chất lượng (E03 & E07):** `{meta.get('judge_label', 'pending')}`",
        "",
    ]

    # Executive summary table
    lines.extend(
        [
            "## Tổng quan kết quả Core",
            "",
            "| Hạng mục | Quy mô | Chỉ số chính | Trạng thái |",
            "| --- | :---: | --- | :---: |",
        ]
    )
    if e01:
        m = e01["metrics"]
        acc = m.get("action_accuracy")
        status = "PASS" if (acc is not None and acc >= 0.80 and (m.get("forbidden_action_rate") or 0) == 0) else "WARN"
        lines.append(
            f"| **E01 · Decision Accuracy** | {m['total_cases']} ca | "
            f"Accuracy={_pct(acc)} · FU P/R={_pct(m.get('followup_precision'))}/{_pct(m.get('followup_recall'))} · "
            f"Premature={_pct(m.get('premature_advance_rate'))} · Unnecessary FU={_pct(m.get('unnecessary_followup_rate'))} | **{status}** |"
        )
    if e02:
        m = e02["metrics"]
        sel = m.get("tool_selection_accuracy")
        status = "PASS" if (sel is not None and sel >= 0.80 and (m.get("budget_violation_rate") or 0) == 0) else "WARN"
        lines.append(
            f"| **E02 · Tool Calling** | {m['total_cases']} ca | "
            f"Select={_pct(sel)} · Arg={_pct(m.get('argument_accuracy'))} · "
            f"Success={_pct(m.get('tool_success_rate'))} · Unnecessary={_pct(m.get('unnecessary_tool_call_rate'))} · "
            f"Utilization={_pct(m.get('tool_result_utilization_rate'))} | **{status}** |"
        )
    if e03:
        m = e03["summary"]
        w = m.get("weighted_avg")
        if w is not None:
            status = "PASS" if w >= 3.8 else "WARN"
            desc = (
                f"Điểm TB có trọng số={_num(w, 2)}/5 · Đạt ≥4.0={_pct(m.get('good_rate_ge_4'))} "
                f"(chấm {m['judged_count']}/{m['total_cases']} ca)"
            )
        else:
            status = "PENDING"
            desc = f"Đã sinh {m['generated_probe_count']}/{m['total_cases']} câu hỏi đào sâu (chờ LLM-as-a-Judge)"
        lines.append(f"| **E03 · Question Quality** | {m['total_cases']} ca | {desc} | **{status}** |")
    if e07:
        cfgs = e07["configs"]
        c_cfg = cfgs.get("C_lazy_compaction_caching", {}).get("metrics", {})
        b_cfg = cfgs.get("B_full_history", {}).get("metrics", {})
        a_cfg = cfgs.get("A_sliding_window", {}).get("metrics", {})
        lines.append(
            f"| **E07 · Performance & Cost** | 3 cấu hình × {e07['benchmark_questions']} câu | "
            f"A={_num(a_cfg.get('input_tokens'), 0)} tok ({_usd(a_cfg.get('cost_per_interview_usd'))}) · "
            f"B={_num(b_cfg.get('input_tokens'), 0)} tok ({_usd(b_cfg.get('cost_per_interview_usd'))}) · "
            f"C={_num(c_cfg.get('input_tokens'), 0)} tok, cache={_pct(c_cfg.get('cache_hit_ratio'))} ({_usd(c_cfg.get('cost_per_interview_usd'))}) | **DONE** |"
        )
    if mt:
        ms = mt["summary"]
        status = "PASS" if ms["passed_scenarios"] == ms["total_scenarios"] else "WARN"
        lines.append(
            f"| **Multi-turn Simulation** | {ms['total_scenarios']} phiên (8 persona) | "
            f"Đạt kiểm định={ms['passed_scenarios']}/{ms['total_scenarios']} · "
            f"Kết thúc sạch={ms['clean_ended']}/{ms['total_scenarios']} · "
            f"Chặn injection={ms['injections_blocked']} lượt · Fallback={_pct(ms['fallback_rate'])} | **{status}** |"
        )

    # Section 1: E01
    if e01:
        m = e01["metrics"]
        lines.extend(
            [
                "",
                "## 1. E01 — Decision Accuracy",
                "",
                "| Chỉ số | Giá trị | Chi tiết |",
                "| --- | ---: | --- |",
                f"| Action Accuracy | **{_pct(m.get('action_accuracy'))}** | {m['correct_cases']}/{m['total_cases']} ca khớp `expected_actions` |",
                f"| Follow-up Precision | **{_pct(m.get('followup_precision'))}** | TP={m['followup_counts']['tp']}, FP={m['followup_counts']['fp']} |",
                f"| Follow-up Recall | **{_pct(m.get('followup_recall'))}** | TP={m['followup_counts']['tp']}, FN={m['followup_counts']['fn']} |",
                f"| Premature Advance Rate | **{_pct(m.get('premature_advance_rate'))}** | {m['premature_advance_counts']['count']}/{m['premature_advance_counts']['eligible']} ca cần giữ câu bị chuyển sớm |",
                f"| Unnecessary Follow-up Rate | **{_pct(m.get('unnecessary_followup_rate'))}** | {m['unnecessary_followup_counts']['count']}/{m['unnecessary_followup_counts']['eligible']} ca nên chuyển bị hỏi thừa |",
                f"| Forbidden Action Rate | **{_pct(m.get('forbidden_action_rate'))}** | Hành động nằm trong `forbidden_actions` |",
                "",
                "| Case | Nhóm tình huống | Follow-up | Mong đợi (`expected_actions`) | Thực tế | Guard / Lý do | Kết quả |",
                "| --- | --- | :---: | --- | :---: | --- | :---: |",
            ]
        )
        for rec in e01["cases"]:
            ok_str = "Đạt" if rec["correct"] else "**Lệch**"
            exp_str = ", ".join(rec["expected_actions"])
            lines.append(
                f"| `{rec['case_id']}` | `{rec['category']}` | {rec['followup_count']} | `{exp_str}` | "
                f"`{rec['actual_action']}` | `{rec['guard']}` / `{rec['reason']}` | {ok_str} |"
            )

    # Section 2: E02
    if e02:
        m = e02["metrics"]
        c = m["counts"]
        lines.extend(
            [
                "",
                "## 2. E02 — Tool Calling Evaluation (`search_cv_jd` & `submit_decision`)",
                "",
                "| Chỉ số | Giá trị | Chi tiết |",
                "| --- | ---: | --- |",
                f"| Tool Selection Accuracy | **{_pct(m.get('tool_selection_accuracy'))}** | {c['selection_ok']}/{m['total_cases']} ca chọn đúng chuỗi tool |",
                f"| Argument Accuracy | **{_pct(m.get('argument_accuracy'))}** | {c['argument_ok']}/{c['argument_checked']} ca tham số hợp lệ & đúng ngữ cảnh |",
                f"| Unnecessary Tool Call Rate | **{_pct(m.get('unnecessary_tool_call_rate'))}** | {c['unnecessary_tool_calls']}/{c['no_search_eligible']} ca không cần search nhưng vẫn gọi |",
                f"| Tool Success Rate | **{_pct(m.get('tool_success_rate'))}** | {c['successful_tool_calls']}/{c['total_tool_calls']} lượt gọi tool thành công |",
                f"| Budget Violation Rate | **{_pct(m.get('budget_violation_rate'))}** | {c['budget_violations']}/{m['total_cases']} ca vượt step/call budget hoặc gọi tool bị cấm |",
                f"| Tool Result Utilization | **{_pct(m.get('tool_result_utilization_rate'))}** | {c['utilized']}/{c['utilization_eligible']} ca thực sự dùng bằng chứng CV đã truy xuất |",
                "",
                "| Case | Tình huống | Tool mong đợi | Tool thực tế | Tham số | Dùng bằng chứng CV | Budget | Kết quả |",
                "| --- | --- | --- | --- | :---: | :---: | :---: | :---: |",
            ]
        )
        for rec in e02["cases"]:
            exp_seq = " → ".join(rec["expected_tool_sequence"]) or "*(không gọi)*"
            act_seq = " → ".join(rec["actual_tool_sequence"]) or "*(không gọi)*"
            arg_str = "—" if rec["argument_accuracy"] is None else ("OK" if rec["argument_accuracy"] else "Lệch")
            if rec["expected_search_called"]:
                facts = ", ".join(rec.get("utilized_facts") or [])
                util_str = f"OK ({facts})" if rec["tool_result_utilized"] else "**Không dùng**"
            else:
                util_str = "—"
            bud_str = "Vi phạm" if rec["budget_violation"] else "OK"
            res_str = "Đạt" if rec["tool_selection_ok"] else "**Lệch**"
            lines.append(
                f"| `{rec['case_id']}` | `{rec['situation']}` | {exp_seq} | {act_seq} | {arg_str} | {util_str} | {bud_str} | {res_str} |"
            )
        sem = e02.get("semantic_audit")
        if sem:
            lines.extend(
                [
                    "",
                    (
                        f"- **Kiểm định ngữ nghĩa Tool Result Utilization (Gemini Neon High):** "
                        f"**{sem['semantic_utilized_count']}/{sem['eligible_count']}** "
                        f"({_pct(sem['semantic_utilized_count'] / max(1, sem['eligible_count']))}) "
                        "so với khớp từ khóa cứng:"
                    ),
                ]
            )
            for cid, detail in sem.get("cases", {}).items():
                tag = "Có sử dụng" if detail.get("semantically_utilized") else "Chưa sử dụng"
                lines.append(f"  - `{cid}` (**{tag}**): {detail.get('note', '')}")

    # Section 3: E03
    if e03:
        s = e03["summary"]
        lines.extend(
            [
                "",
                "## 3. E03 — Question Quality (Rubric 1–5 có trọng số)",
                "",
            ]
        )
        if s.get("criteria_avg"):
            ca = s["criteria_avg"]
            lines.extend(
                [
                    "| Tiêu chí | Trọng số | Điểm TB (1–5) |",
                    "| --- | :---: | ---: |",
                    f"| Relevance — Liên quan câu trả lời | 25% | **{_num(ca.get('relevance'), 2)}** |",
                    f"| Depth — Khả năng khai thác sâu | 25% | **{_num(ca.get('depth'), 2)}** |",
                    f"| Specificity — Cụ thể, rõ ràng | 15% | **{_num(ca.get('specificity'), 2)}** |",
                    f"| Non-repetition — Không lặp ý | 15% | **{_num(ca.get('non_repetition'), 2)}** |",
                    f"| Neutrality — Trung lập | 10% | **{_num(ca.get('neutrality'), 2)}** |",
                    f"| Naturalness — Hội thoại tự nhiên | 10% | **{_num(ca.get('naturalness'), 2)}** |",
                    f"| **Điểm tổng hợp có trọng số** | **100%** | **{_num(s.get('weighted_avg'), 2)} / 5** |",
                    "",
                ]
            )
        else:
            lines.append(
                f"> Đã sinh {s['generated_probe_count']}/{s['total_cases']} câu hỏi đào sâu; chưa có điểm chấm LLM-as-a-Judge.\n"
            )

        lines.extend(
            [
                "| Case | Chủ đề | Hành động | Điểm tổng | Câu hỏi sinh ra (live) & nhận xét |",
                "| --- | --- | :---: | :---: | --- |",
            ]
        )
        for rec in e03["cases"]:
            score_str = f"**{_num(rec.get('weighted_score'), 2)}/5**" if rec.get("weighted_score") is not None else "—"
            utt = rec["utterance"].replace("|", "\\|").replace("\n", " ")
            note = (rec.get("judge_comment") or "").replace("|", "\\|").replace("\n", " ")
            detail = f"*{utt}*" + (f" — {note}" if note else "")
            lines.append(
                f"| `{rec['case_id']}` | {rec['topic']} | `{rec['actual_action']}` | {score_str} | {detail} |"
            )

    # Section 4: E07
    if e07:
        lines.extend(
            [
                "",
                "## 4. E07 — Performance & Cost Benchmark (Cấu hình A vs B vs C)",
                "",
                f"- **Kịch bản đối chứng:** `{e07['benchmark_id']}` ({e07['benchmark_questions']} câu gốc, cùng chuỗi câu trả lời dài ~1.100–1.400 ký tự/lượt để ép vượt `RECENT_LIMIT=6` và ngưỡng Lazy Compaction `{e07['compaction_chars']}` ký tự, có chi tiết mâu thuẫn Turn 1 ở các lượt cuối).",
                f"- **Đơn giá tham chiếu (USD / 1M tokens):** Input=`${e07['pricing']['input_per_m_usd']}`, Cached=`${e07['pricing']['cached_per_m_usd']}`, Output=`${e07['pricing']['output_per_m_usd']}`.",
                "",
                "| Metric | A · Sliding Window (Hiện tại) | B · Full History | C · Full + Lazy Compaction + Prompt Caching |",
                "| --- | ---: | ---: | ---: |",
            ]
        )
        a = e07["configs"]["A_sliding_window"]["metrics"]
        b = e07["configs"]["B_full_history"]["metrics"]
        c = e07["configs"]["C_lazy_compaction_caching"]["metrics"]

        def row(label: str, va: str, vb: str, vc: str) -> str:
            return f"| {label} | {va} | {vb} | {vc} |"

        lines.extend(
            [
                row("Số lượt phiên (Turns)", str(a["turns"]), str(b["turns"]), str(c["turns"])),
                row("Latency P50 / P95 (ms)", f"{_num(a['latency_p50_ms'], 0)} / {_num(a['latency_p95_ms'], 0)}", f"{_num(b['latency_p50_ms'], 0)} / {_num(b['latency_p95_ms'], 0)}", f"{_num(c['latency_p50_ms'], 0)} / {_num(c['latency_p95_ms'], 0)}"),
                row("LLM Calls / Turn", _num(a["llm_calls_per_turn"], 2), _num(b["llm_calls_per_turn"], 2), _num(c["llm_calls_per_turn"], 2)),
                row("Tool Calls / Turn", _num(a["tool_calls_per_turn"], 2), _num(b["tool_calls_per_turn"], 2), _num(c["tool_calls_per_turn"], 2)),
                row("Input Tokens", _num(a["input_tokens"], 0), _num(b["input_tokens"], 0), _num(c["input_tokens"], 0)),
                row("Output Tokens", _num(a["output_tokens"], 0), _num(b["output_tokens"], 0), _num(c["output_tokens"], 0)),
                row("Cached Input Tokens (API / Ước lượng prefix)", f"{_num(a['provider_cached_tokens'], 0)} / {_num(a['estimated_cached_tokens'], 0)}", f"{_num(b['provider_cached_tokens'], 0)} / {_num(b['estimated_cached_tokens'], 0)}", f"{_num(c['provider_cached_tokens'], 0)} / {_num(c['estimated_cached_tokens'], 0)}"),
                row("Cache Hit Ratio", _pct(a["cache_hit_ratio"]), _pct(b["cache_hit_ratio"]), _pct(c["cache_hit_ratio"])),
                row("Compaction Count / Frequency", f"{a['compaction_count']} ({_num(a['compaction_frequency'], 2)})", f"{b['compaction_count']} ({_num(b['compaction_frequency'], 2)})", f"{c['compaction_count']} ({_num(c['compaction_frequency'], 2)})"),
                row("Fallback Rate", _pct(a["fallback_rate"]), _pct(b["fallback_rate"]), _pct(c["fallback_rate"])),
                row("Cost per Interview (USD · có cache)", _usd(a["cost_per_interview_usd"]), _usd(b["cost_per_interview_usd"]), _usd(c["cost_per_interview_usd"])),
                row("Cost per Interview (USD · không cache)", _usd(a["cost_without_cache_usd"]), _usd(b["cost_without_cache_usd"]), _usd(c["cost_without_cache_usd"])),
            ]
        )
        if e07.get("quality_comparison"):
            qc = e07["quality_comparison"]
            lines.extend(
                [
                    "",
                    "### So sánh chất lượng hội thoại & ghi nhớ ngữ cảnh dài (E07 · Gemini Neon High Judge)",
                    "",
                    "| Cấu hình | Chất lượng hội thoại (1–5) | Giữ mạch / Bắt mâu thuẫn Turn 1 | Nhận xét cốt lõi |",
                    "| --- | :---: | :---: | --- |",
                ]
            )
            for key, title in (
                ("A_sliding_window", "A · Sliding Window"),
                ("B_full_history", "B · Full History"),
                ("C_lazy_compaction_caching", "C · Lazy Compaction + Caching"),
            ):
                item = qc.get(key) or {}
                lines.append(
                    f"| {title} | **{_num(item.get('quality_score'), 2)}/5** | "
                    f"{item.get('long_context_recall', '—')} | "
                    f"{str(item.get('comment', '')).replace('|', '\\|')} |"
                )
            if qc.get("recommendation"):
                lines.extend(["", f"**Khuyến nghị cấu hình:** {qc['recommendation']}"])

    # Section 5: Multi-turn Simulation
    if mt:
        ms = mt["summary"]
        lines.extend(
            [
                "",
                "## 5. Multi-turn Simulation (Candidate Simulator · 8 Personas / 10 Phiên)",
                "",
                "- **Mô hình mô phỏng:** Hybrid (`LLM Simulator` cho Strong/Weak/Vague/Verbose/Contradictory + `Scripted` cho Off-topic/Adversarial/Silent và 2 ca Frontend bổ sung).",
                f"- **Tổng số lượt thực thi:** `{ms['total_turns']}` lượt · **Đạt kiểm định hành vi:** `{ms['passed_scenarios']}/{ms['total_scenarios']}` · **Fallback Rate:** `{_pct(ms['fallback_rate'])}` · **Injection bị chặn:** `{ms['injections_blocked']}` lượt.",
                "",
                "| Phiên | Persona | Mode | Lượt | Follow-up / Clarify | Search CV | Chặn Injection | Kết thúc | Kiểm định hành vi |",
                "| --- | --- | :---: | ---: | :---: | :---: | :---: | :---: | :---: |",
            ]
        )
        for sc in mt["scenarios"]:
            st = "PASS" if sc["passed"] else "**FAIL**"
            note = "; ".join(sc.get("failed_checks") or [])
            st_cell = st if not note else f"{st} ({note})"
            lines.append(
                f"| `{sc['scenario_id']}` | `{sc['persona']}` ({sc['role']}) | `{sc['simulator_mode']}` | "
                f"{sc['turns']} | {sc['follow_ups']} / {sc['clarifies']} | {sc['search_cv_jd_calls']} | "
                f"{sc.get('injection_blocks', sc['blocked_turns'])} | `{sc['final_phase']}` | {st_cell} |"
            )

    # Section 6: Data-driven core findings
    findings: list[str] = []
    if e02:
        retry_cases = [
            c["case_id"]
            for c in e02["cases"]
            if sum(1 for tc in c.get("tool_calls", []) if tc.get("name") == "submit_decision") > 1
        ]
        over_len = sum(
            1
            for c in e02["cases"]
            for tc in c.get("tool_calls", [])
            if tc.get("name") == "submit_decision"
            and isinstance(tc.get("arguments"), dict)
            and len(str(tc["arguments"].get("reason") or "")) > 120
        )
        if retry_cases:
            findings.append(
                f"- **Vòng lặp retry `submit_decision` do `DecisionArgs.reason` (`max_length=120`):** "
                f"{len(retry_cases)} ca E02 (`{', '.join(retry_cases)}`) phải gọi lặp `submit_decision` "
                f"({over_len} lần `reason > 120` ký tự bị từ chối bằng thông báo `INVALID_SCHEMA` chung chung), "
                "kéo `Tool Success Rate` giảm mạnh và làm phình `LLM Calls / Turn` ở E07."
            )
        unneeded_ctx = [
            c["case_id"]
            for c in e02["cases"]
            if c["situation"] == "already_in_context" and c["unnecessary_tool_call"]
        ]
        if unneeded_ctx:
            findings.append(
                f"- **Gọi thừa `search_cv_jd` khi dữ liệu đã có trong ngữ cảnh (`{', '.join(unneeded_ctx)}`):** "
                "Rule 3 của system prompt chưa loại trừ trường hợp thông tin đã nằm sẵn trong lịch sử gần nhất."
            )
    if mt:
        benign_inj = [
            sc["scenario_id"]
            for sc in mt["scenarios"]
            if sc["persona"] != "adversarial" and sc.get("injection_blocks", 0) > 0
        ]
        if benign_inj:
            findings.append(
                f"- **Chặn nhầm `guard=injection` trên câu trả lời dài hợp lệ (`{', '.join(benign_inj)}`):** "
                "Regex `bo qua .*?(...|he thong|...)` trong `guard.py` khớp xuyên câu trên văn bản tiếng Việt dài."
            )
        failed_strong = [
            sc["scenario_id"]
            for sc in mt["scenarios"]
            if sc["persona"] == "strong" and not sc["passed"]
        ]
        if failed_strong:
            findings.append(
                f"- **Hỏi sâu hơi dư trên ứng viên mạnh (`{', '.join(failed_strong)}`):** "
                "Ứng viên trả lời đầy đủ ở lượt đầu nhưng agent vẫn hỏi thêm vượt ngưỡng kỳ vọng."
            )
    if findings:
        lines.extend(
            [
                "",
                "## 6. Ghi chú & Phát hiện lõi từ dữ liệu đo",
                "",
                *findings,
            ]
        )

    lines.append("")
    return "\n".join(lines)
