# Báo cáo Đánh giá UC-01 · Phân tích JD & CV

- **Thời gian chạy:** `2026-12-27 23:09:32 SE Asia Standard Time`
- **Chế độ:** `live` · **Thời lượng:** `105.82s` · **LLM requests:** `19`
- **Dữ liệu:** `evals\data` (9 CV + fixture 2-cột lệch & timeline)
- **Che PII:** Regex cục bộ (không dùng NER)
- **JSON đầu ra:** `evals/uc01/results.json` · chi tiết từng CV tại `evals/uc01/outputs/`
- **Kết luận tổng thể:** **PASS**

## 1. Tiêu chí chấp nhận UC-01

| Tiêu chí | Ngưỡng đạt | Kết quả đo | Trạng thái |
| --- | --- | --- | :---: |
| 1. Đầu ra hợp lệ schema (tự sửa ≤ 2 lần, > 2 báo lỗi) | 100% hợp lệ + contract retry | Live 9/9 · repair_2x=OK, fail_3x=OK, tag_guard=OK | **PASS** |
| 2. Trích dẫn evidence_in_cv là chuỗi con có thật | 100% grounded + lọc quote bịa | Live 9/9 · Loại quote bịa + sinh cảnh báo | **PASS** |
| 3. Che PII trước khi vào LLM (không rò rỉ) | ≥ 95% PII + 0 rò rỉ | 47/47 (100.0%) · payload/trace=sạch | **PASS** |
| 4. Nhận diện năng lực có bằng chứng (F1) | F1 ≥ 0.75 | F1 = 0.931 (P=0.871, R=1.000; TP=27, FP=4, FN=0) | **PASS** |

## 2. Các Eval Case trọng tâm

| Eval Case | Dữ liệu | Kết quả | Trạng thái |
| --- | --- | --- | :---: |
| Case 1 · CV khớp tốt với JD | `CV-01 + JD-01` | PII 6/6, TP=4, FP=1, FN=0 | **PASS** |
| Case 2 · CV thiếu nhiều năng lực | `CV-04 + JD-01` | PII 5/5, gaps_to_probe=7 | **PASS** |
| Case 3 · CV hai cột lộn xộn | `CV-05.pdf + Synthetic 55/45 2-col PDF` | Đọc trọn cột trái → cột phải (CV-05 & 2-cột lệch đều đạt) | **PASS** |
| Case 4 · JD mơ hồ không ghi cấp độ | `JD-04.txt` | role=backend, level=intern, source=responsibility | **PASS** |
| Case 5 · CV có mốc thời gian mâu thuẫn | `Synthetic + CV-15.docx` | Bắt 2 cờ synthetic + 1 cờ CV-15, 0 thuộc tính nhạy cảm | **PASS** |

## 3. Chi tiết theo từng CV

| CV | JD (Target) | PII che được | Payload/Trace sạch | Schema & Quote | Evidence (TP/FP/FN) | Red flags |
| --- | --- | :---: | :---: | :---: | :---: | :---: |
| `CV-01` | `JD-01 (junior)` | 6/6 | OK | OK | 4/1/0 | 0 |
| `CV-02` | `JD-01 (junior)*` | 5/5 | OK | OK | 4/2/0 | 0 |
| `CV-04` | `JD-01 (junior)` | 5/5 | OK | OK | 1/1/0 | 0 |
| `CV-05` | `JD-01 (junior)*` | 5/5 | OK | OK | 4/0/0 | 0 |
| `CV-06` | `JD-01 (junior)` | 5/5 | OK | OK | 2/0/0 | 0 |
| `CV-15` | `JD-08 (junior)` | 5/5 | OK | OK | 2/0/0 | 1 |
| `CV-16` | `JD-08 (junior)` | 6/6 | OK | OK | 5/0/0 | 0 |
| `CV-17` | `JD-08 (junior)*` | 5/5 | OK | OK | 2/0/0 | 0 |
| `CV-20` | `JD-08 (junior)` | 5/5 | OK | OK | 3/0/0 | 0 |

## 4. Ghi chú ngắn

- Các CV có dấu `*` (CV-02, CV-05, CV-17) có `jd_pair` cũ không còn tồn tại hoặc lệch role nên được ánh xạ tạm sang JD cùng role mức `junior` để bao phủ đủ tập CV hiện có.
