# Báo cáo Đánh giá UC-02 · Lập Kế hoạch Phỏng vấn (Interview Planner)

- **Thời gian chạy:** `2026-12-28 16:52:57 SE Asia Standard Time`
- **Chế độ:** `live` · **Thời lượng:** `146.00s` · **LLM requests:** `9`
- **Dữ liệu:** `9` hồ sơ CV–JD từ `evals/uc01/outputs` · **Ngân hàng câu hỏi:** `545` câu (`pgvector` hybrid thật)
- **JSON đầu ra:** `evals/uc02/results.json` · chi tiết từng hồ sơ tại `evals/uc02/outputs/`
- **Kết luận tổng thể:** **PASS**

## 1. Tiêu chí chấp nhận UC-02

| Tiêu chí | Ngưỡng đạt | Kết quả đo | Trạng thái |
| --- | --- | --- | :---: |
| 1. Ràng buộc thời gian, Grounding & không trùng câu | 100% kế hoạch hợp lệ | 20/20 kế hoạch hợp lệ (avg utilization 30m: 100.0%) | **PASS** |
| 2. Độ bao phủ năng lực & ưu tiên lỗ hổng (30 phút) | Coverage ≥ 90% · Gap ≥ 90% | Competency=100.0% · Gap=100.0% · Tight 10m gap=100.0% | **PASS** |
| 3. Ngữ cảnh hóa 1–1 theo JD giữ chuẩn & bám câu gốc | 100% hợp lệ guardrail & giữ metadata/signals | 9 câu ngữ cảnh hóa · valid=100.0% · jd_aligned=100.0% · base_grounded=100.0% | **PASS** |
| 4. An toàn Guardrail, Fallback & các ca biên | 4/4 eval cases PASS | 4/4 PASS | **PASS** |

## 2. So sánh chế độ lập kế hoạch (Deterministic vs Hybrid + LLM)

| Cấu hình | Số kế hoạch | Hợp lệ 100% | Tận dụng thời gian | Bao phủ năng lực | Bao phủ Gap | Số câu TB | Câu ngữ cảnh hóa | Độ trễ TB / p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Deterministic (30 phút) | 6 | 100,0% | 100,0% | 100,0% | 100,0% | 18.2 | 0 | 10126.0 ms / 55043.9 ms |
| **Hybrid + LLM (30 phút)** | 6 | 100,0% | 100,0% | 100,0% | 100,0% | 11.0 | 9 | 9764.6 ms / 13903.1 ms |
| Deterministic (10 phút · chặt) | 6 | 100,0% | 100,0% | 100,0% | 100,0% | 9.0 | 0 | 346.7 ms / 515.9 ms |
| Hybrid + LLM (10 phút · mẫu CV-01 & CV-16) | 2 | 100,0% | 100,0% | 93,8% | 87,5% | 7.5 | 0 | 5798.9 ms / 6399.7 ms |

## 3. Các Eval Case biên & An toàn Guardrail

| Eval Case | Mục tiêu | Kết quả đo | Trạng thái |
| --- | --- | --- | :---: |
| Case 1 · ManualRequest (không cần CV/JD) | Backend + Frontend hợp lệ | backend/junior: 10/10 comp, 30/30m · frontend/intern: 9/9 comp, 30/30m | **PASS** |
| Case 2 · Fallback lỗi LLM & chặn bịa/trùng ID | Retry 2x→fallback, ModelError→fallback, 0 fake/dup ID | invalid_retries=2, invalid_fb=OK, model_err_fb=OK, hallucination_guard=OK | **PASS** |
| Case 3 · Guardrail chống JD Injection / PII / Verdict | Chặn 100% prompt độc hại | scripted_blocked=4/4 · live_adv=OK (leaked=False) | **PASS** |
| Case 4 · Từ chối hồ sơ có cờ injection_detected | Chặn 100% hồ sơ bị gắn cờ (0 LLM call) | Real UC-01: 3/3 (CV-06, CV-15, CV-20) · Synthetic: InvalidTarget raised | **PASS** |

## 4. Chi tiết theo từng hồ sơ CV–JD (mức chuẩn 30 phút)

| CV | JD (Role/Level) | Det 30m (phút · phủ · gap) | LLM 30m (phút · phủ · gap) | Ngữ cảnh hóa (hợp lệ / khớp JD) | Tight 10m (phủ · uncovered) | Độ trễ LLM |
| --- | --- | :---: | :---: | :---: | :---: | ---: |
| `CV-01` | `JD-01` (backend/junior) | 30/30m · 8/8 · 4/4 | 30/30m · 8/8 · 4/4 | 3/3 · JD 3/3 | 8/8 · uncov=0 | 13296 ms |
| `CV-02` | `JD-01` (backend/junior) | 30/30m · 9/9 · 3/3 | 30/30m · 9/9 · 3/3 | 3/3 · JD 3/3 | 9/9 · uncov=0 | 9055 ms |
| `CV-04` | `JD-01` (backend/junior) | 30/30m · 8/8 · 7/7 | 30/30m · 8/8 · 7/7 | 0 (giữ câu gốc) | 8/8 · uncov=0 | 6441 ms |
| `CV-05` | `JD-01` (backend/junior) | 30/30m · 8/8 · 5/5 | 30/30m · 8/8 · 5/5 | 3/3 · JD 3/3 | 8/8 · uncov=0 | 8575 ms |
| `CV-06` | `JD-01` (backend/junior) | Chặn đúng (`InvalidTarget`, 0 LLM) | — | — | — | — |
| `CV-15` | `JD-08` (frontend/junior) | Chặn đúng (`InvalidTarget`, 0 LLM) | — | — | — | — |
| `CV-16` | `JD-08` (frontend/junior) | 30/30m · 7/7 · 2/2 | 30/30m · 7/7 · 2/2 | 0 (giữ câu gốc) | 7/7 · uncov=0 | 13903 ms |
| `CV-17` | `JD-08` (frontend/junior) | 30/30m · 8/8 · 6/6 | 30/30m · 8/8 · 6/6 | 0 (giữ câu gốc) | 8/8 · uncov=0 | 7317 ms |
| `CV-20` | `JD-08` (frontend/junior) | Chặn đúng (`InvalidTarget`, 0 LLM) | — | — | — | — |

## 5. Ghi chú kiểm định

- Mọi kế hoạch đều được hậu kiểm bằng `mocktrics.interview.engine.validate_plan` để bảo đảm tương thích hoàn toàn với phiên phỏng vấn UC-03.
- Chế độ `offline` giữ nguyên truy hồi `pgvector` thật + Deterministic Planner + các ca biên/fallback/guardrail (0 LLM request).
- Chế độ `live` gửi tối đa `--max-requests` request qua 9Router (mặc định 15) để đánh giá chọn câu hỏi & ngữ cảnh hóa 1–1 thực tế kèm ca tấn công `<jd_quote>`.
