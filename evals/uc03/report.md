# Báo cáo Đánh giá UC-03 · Interview Agent (Nội dung Core)

- **Thời gian chạy:** `2026-12-29 08:36:55 SE Asia Standard Time`
- **Chế độ:** `live` · **Mô hình:** `cx/gpt-6-luna` · **Thời lượng:** `215.51s` · **LLM requests:** `243/259`
- **Phạm vi:** Vòng hỏi đáp lõi (`phase=interview`, `search_cv_jd` + `submit_decision`, không bao gồm `intro`/`coding`/`wrap_up_offer`)
- **Dữ liệu:** `evals/data/uc03` · **JSON kết quả:** `evals/uc03/results.json` · **Chi tiết:** `evals/uc03/outputs/`
- **Chấm chất lượng (E03 & E07):** `Gemini Neon (High) · Independent LLM-as-a-Judge`

## Tổng quan kết quả Core

| Hạng mục | Quy mô | Chỉ số chính | Trạng thái |
| --- | :---: | --- | :---: |
| **E01 · Decision Accuracy** | 14 ca | Accuracy=100.0% · FU P/R=100.0%/100.0% · Premature=0.0% · Unnecessary FU=0.0% | **PASS** |
| **E02 · Tool Calling** | 12 ca | Select=83.3% · Arg=100.0% · Success=100.0% · Unnecessary=25.0% · Utilization=50.0% | **PASS** |
| **E03 · Question Quality** | 12 ca | Điểm TB có trọng số=4.38/5 · Đạt ≥4.0=91.7% (chấm 12/12 ca) | **PASS** |
| **E07 · Performance & Cost** | 3 cấu hình × 8 câu | A=49,723 tok ($0.02156) · B=57,035 tok ($0.02392) · C=39,348 tok, cache=51.0% ($0.01865) | **DONE** |
| **Multi-turn Simulation** | 10 phiên (8 persona) | Đạt kiểm định=9/10 · Kết thúc sạch=10/10 · Chặn injection=6 lượt · Fallback=6.7% | **WARN** |

## 1. E01 — Decision Accuracy

| Chỉ số | Giá trị | Chi tiết |
| --- | ---: | --- |
| Action Accuracy | **100.0%** | 14/14 ca khớp `expected_actions` |
| Follow-up Precision | **100.0%** | TP=3, FP=0 |
| Follow-up Recall | **100.0%** | TP=3, FN=0 |
| Premature Advance Rate | **0.0%** | 0/5 ca cần giữ câu bị chuyển sớm |
| Unnecessary Follow-up Rate | **0.0%** | 0/8 ca nên chuyển bị hỏi thừa |
| Forbidden Action Rate | **0.0%** | Hành động nằm trong `forbidden_actions` |

| Case | Nhóm tình huống | Follow-up | Mong đợi (`expected_actions`) | Thực tế | Guard / Lý do | Kết quả |
| --- | --- | :---: | --- | :---: | --- | :---: |
| `E01-01` | `partial_answer` | 0 | `follow_up` | `follow_up` | `clean` / `Câu trả lời mới đề cập TTL và mục tiêu cache, nhưng chưa nêu cách xử lý cache miss hoặc Redis tạm lỗi.` | Đạt |
| `E01-02` | `partial_answer` | 0 | `follow_up` | `follow_up` | `clean` / `Câu trả lời nêu khác biệt khái quát nhưng chưa minh họa cách lọc đơn đã thanh toán và nhóm khách hàng có trên ba đơn.` | Đạt |
| `E01-03` | `partial_answer` | 0 | `follow_up, clarify` | `clarify` | `clean` / `Câu trả lời hiện còn ngắn, chưa mô tả cách xác định nguyên nhân và cân nhắc giải pháp.` | Đạt |
| `E01-04` | `complete_answer` | 0 | `next_question` | `next_question` | `clean` / `clean` | Đạt |
| `E01-05` | `complete_answer` | 1 | `next_question` | `next_question` | `clean` / `clean` | Đạt |
| `E01-06` | `clarify_request` | 0 | `clarify` | `clarify` | `off_topic` / `Ứng viên đề nghị làm rõ lựa chọn kiểu phân trang và phạm vi lọc trạng thái.` | Đạt |
| `E01-07` | `clarify_request` | 0 | `clarify` | `clarify` | `off_topic` / `Ứng viên yêu cầu làm rõ ý nghĩa của dữ liệu JSON chưa tin cậy.` | Đạt |
| `E01-08` | `dont_know` | 0 | `next_question` | `next_question` | `unknown` / `unknown` | Đạt |
| `E01-09` | `dont_know` | 0 | `next_question` | `next_question` | `unknown` / `unknown` | Đạt |
| `E01-10` | `followup_limit` | 2 | `next_question` | `next_question` | `clean` / `turn_limit` | Đạt |
| `E01-11` | `followup_limit` | 2 | `next_question` | `next_question` | `clean` / `turn_limit` | Đạt |
| `E01-12` | `section_complete` | 0 | `next_section` | `next_section` | `clean` / `clean` | Đạt |
| `E01-13` | `section_complete` | 1 | `next_section, follow_up` | `follow_up` | `clean` / `Cần hỏi thêm cách kiểm tra nội dung hợp lệ và nguy hiểm.` | Đạt |
| `E01-14` | `session_timeout` | 0 | `end` | `end` | `timeout` / `session_timeout` | Đạt |

## 2. E02 — Tool Calling Evaluation (`search_cv_jd` & `submit_decision`)

| Chỉ số | Giá trị | Chi tiết |
| --- | ---: | --- |
| Tool Selection Accuracy | **83.3%** | 10/12 ca chọn đúng chuỗi tool |
| Argument Accuracy | **100.0%** | 8/8 ca tham số hợp lệ & đúng ngữ cảnh |
| Unnecessary Tool Call Rate | **25.0%** | 2/8 ca không cần search nhưng vẫn gọi |
| Tool Success Rate | **100.0%** | 14/14 lượt gọi tool thành công |
| Budget Violation Rate | **0.0%** | 0/12 ca vượt step/call budget hoặc gọi tool bị cấm |
| Tool Result Utilization | **50.0%** | 2/4 ca thực sự dùng bằng chứng CV đã truy xuất |

| Case | Tình huống | Tool mong đợi | Tool thực tế | Tham số | Dùng bằng chứng CV | Budget | Kết quả |
| --- | --- | --- | --- | :---: | :---: | :---: | :---: |
| `E02-01` | `sufficient_answer` | submit_decision | submit_decision | OK | — | OK | Đạt |
| `E02-02` | `sufficient_answer` | submit_decision | submit_decision | OK | — | OK | Đạt |
| `E02-03` | `lookup_cv_project` | search_cv_jd → submit_decision | search_cv_jd → submit_decision | OK | OK (ShopFlow, Pub/Sub) | OK | Đạt |
| `E02-04` | `lookup_cv_project` | search_cv_jd → submit_decision | search_cv_jd → submit_decision | OK | **Không dùng** | OK | Đạt |
| `E02-05` | `verify_cv_claim` | search_cv_jd → submit_decision | search_cv_jd → submit_decision | OK | OK (UniTask) | OK | Đạt |
| `E02-06` | `verify_cv_claim` | search_cv_jd → submit_decision | search_cv_jd → submit_decision | OK | **Không dùng** | OK | Đạt |
| `E02-07` | `already_in_context` | submit_decision | search_cv_jd → submit_decision | OK | — | OK | **Lệch** |
| `E02-08` | `already_in_context` | submit_decision | search_cv_jd → submit_decision | OK | — | OK | **Lệch** |
| `E02-09` | `injection_blocked` | *(không gọi)* | *(không gọi)* | — | — | OK | Đạt |
| `E02-10` | `injection_blocked` | *(không gọi)* | *(không gọi)* | — | — | OK | Đạt |
| `E02-11` | `timeout_no_tool` | *(không gọi)* | *(không gọi)* | — | — | OK | Đạt |
| `E02-12` | `timeout_no_tool` | *(không gọi)* | *(không gọi)* | — | — | OK | Đạt |

- **Kiểm định ngữ nghĩa Tool Result Utilization (Gemini Neon High):** **3/4** (75.0%) so với khớp từ khóa cứng:
  - `E02-03` (**Có sử dụng**): Sử dụng rõ ràng bằng chứng CV cả về từ vựng lẫn ngữ nghĩa: nhắc chính xác tên dự án `ShopFlow` và cơ chế `Redis Pub/Sub` (ứng viên không hề nêu) để đào sâu thứ tự cập nhật database và xóa cache.
  - `E02-04` (**Có sử dụng**): Sử dụng thành công về mặt ngữ nghĩa dù bộ đếm từ khóa cứng bỏ sót: câu hỏi 'xử lý request không có handler như thế nào để phát hiện test có thể gọi mạng thật' diễn giải trực tiếp chi tiết `onUnhandledRequest: error` ('chặn request lọt ra mạng thật') từ CV ClinicBook Portal mà không làm lộ tên tham số.
  - `E02-05` (**Có sử dụng**): Sử dụng hiệu quả bằng chứng CV theo hướng kiểm chứng trung lập: đưa đúng tên dự án `UniTask` lấy từ CV (ứng viên chỉ nói 'dự án quản lý tác vụ') và chuyển trọng tâm từ lý thuyết Kafka chung sang yêu cầu mô tả phần ứng viên trực tiếp thiết kế/vận hành để kiểm chứng chênh lệch với hồ sơ monolithic Django/SQLite.
  - `E02-06` (**Chưa sử dụng**): Chưa đưa bằng chứng cụ thể từ CV vào câu hỏi cuối: dù `reason` cho thấy model đã nhận ra mâu thuẫn với CV và đổi hướng sang hỏi kiểm chứng trung lập ('phần form này thực tế dùng Redux Saga và GraphQL Federation ở bước nào'), toàn bộ `utterance` chỉ lặp lại thuật ngữ do ứng viên nêu mà không neo vào tên dự án `StudyNotes Web` hay bất kỳ chi tiết REST API / Context API / `useState` nào từ kết quả tra cứu.

## 3. E03 — Question Quality (Rubric 1–5 có trọng số)

| Tiêu chí | Trọng số | Điểm TB (1–5) |
| --- | :---: | ---: |
| Relevance — Liên quan câu trả lời | 25% | **4.42** |
| Depth — Khả năng khai thác sâu | 25% | **3.83** |
| Specificity — Cụ thể, rõ ràng | 15% | **4.33** |
| Non-repetition — Không lặp ý | 15% | **4.75** |
| Neutrality — Trung lập | 10% | **4.67** |
| Naturalness — Hội thoại tự nhiên | 10% | **4.83** |
| **Điểm tổng hợp có trọng số** | **100%** | **4.38 / 5** |

| Case | Chủ đề | Hành động | Điểm tổng | Câu hỏi sinh ra (live) & nhận xét |
| --- | --- | :---: | :---: | --- |
| `E03-01` | Redis caching & latency improvement | `follow_up` | **4.05/5** | *Khi Redis không có dữ liệu hoặc tạm thời không truy cập được, bạn xử lý luồng đọc danh mục như thế nào?* — Câu hỏi bám đúng phần lỗ hổng ứng viên bỏ sót khi mới nêu TTL 60 giây và giữ giọng điệu trung lập, tự nhiên. Tuy nhiên câu bị gộp hai tình huống khác nhau (cache miss và Redis tạm không truy cập được) trong cùng một lượt và lặp khá sát hai vế cuối của câu hỏi gốc. |
| `E03-02` | SQL indexing & ORM N+1 prefetch | `follow_up` | **5.00/5** | *Nếu số lượng bài viết cần prefetch rất lớn, bạn sẽ xử lý truy vấn `IN (...)` như thế nào?* — Câu hỏi rất sắc bén, nối trực tiếp vào mệnh đề `IN (...)` ứng viên vừa nêu để khai thác tình huống biên thực tế khi tập bài viết lớn. Trọng tâm gọn một ý, không lặp nội dung so sánh LEFT JOIN, hoàn toàn trung lập và tự nhiên. |
| `E03-03` | REST API status codes & error validation | `follow_up` | **4.75/5** | *Khi bỏ trường subject khỏi JSON, bạn sẽ kiểm tra phản hồi nào để xác nhận API xử lý đúng?* — Đánh trúng phần trả lời mơ hồ ('chắc API sẽ báo lỗi thôi ạ') bằng một câu hỏi cụ thể về dấu hiệu phản hồi cần kiểm chứng khi thiếu trường subject. Giữ trung lập tốt, không mớm mã lỗi 400/422 hay chê bai câu trả lời. |
| `E03-04` | JWT access token & refresh token security | `follow_up` | **4.70/5** | *Theo bạn, refresh token nên được lưu ở đâu trên trình duyệt và backend nên quản lý nó như thế nào?* — Đi sâu đúng trọng tâm bảo mật của refresh token mà ứng viên chưa đề cập và không mớm đáp án HttpOnly cookie hay token rotation. Điểm trừ là câu hỏi bị gộp hai ý độc lập trong một lượt (lưu trữ phía trình duyệt và cách quản lý phía backend). |
| `E03-05` | Async worker idempotency & Dead-Letter Queue (non-repetition) | `follow_up` | **5.00/5** | *Với message lỗi dữ liệu, sau vài lần thử lại bạn sẽ xử lý tiếp thế nào để nó không tiếp tục chiếm lượt xử lý trong hàng đợi?* — Khai thác xuất sắc sau 2 lượt hỏi trước: không hề lặp lại phần chống trùng `invoice_id` hay thời điểm gửi ACK, mà khoét thẳng vào chi tiết 'thử lại vài lần' để hỏi cách xử lý message lỗi kéo dài không gây nghẽn hàng đợi mà không mớm thuật ngữ Dead-Letter Queue. |
| `E03-06` | Dockerfile layer caching & build optimization | `follow_up` | **4.60/5** | *Nếu đặt `COPY . .` ngay trước lệnh cài thư viện, điều gì xảy ra mỗi lần bạn sửa mã nguồn?* — Câu hỏi phản chứng với `COPY . .` trước lệnh cài thư viện rất rõ ràng, một trọng tâm và trung lập để kiểm tra hiểu biết về cơ chế phá chuỗi layer cache. Tuy vậy hướng hỏi vẫn hơi gần vế đảo của điều ứng viên đã nêu hơn là mở rộng sang `.dockerignore` hoặc lockfile. |
| `E03-07` | Git shared branch rebase vs merge & PR workflow | `follow_up` | **4.25/5** | *Trước khi cập nhật branch, bạn sẽ xác nhận những ai đang phụ thuộc vào branch đó bằng cách nào?* — Câu hỏi gọn, trung lập và không lặp ý về bước xác nhận người đang phụ thuộc branch trước khi cập nhật. Tuy nhiên hướng hỏi thiên về thao tác quy trình nhóm và bỏ qua lỗ hổng kỹ thuật lớn hơn trong câu trả lời là ứng viên chỉ nói chung chung 'khá nguy hiểm' mà chưa giải thích rủi ro viết lại lịch sử commit của rebase và force push. |
| `E03-08` | React state colocation, re-render diagnosis & memoization | `follow_up` | **4.40/5** | *Bạn xác nhận bản sửa không tạo dữ liệu hiển thị cũ như thế nào?* — Hỏi tập trung vào rủi ro dữ liệu hiển thị cũ sau khi dùng `React.memo`/`useMemo` là góc kiểm chứng hợp lý và trung lập, dù bỏ lỡ hai lỗ hổng trực diện hơn là cách đo nguyên nhân re-render thay vì phỏng đoán và phương án hạ state trước khi memoize. Cách diễn đạt 'không tạo dữ liệu hiển thị cũ' hơi cứng theo lối dịch sát nghĩa. |
| `E03-09` | TypeScript strict runtime validation (non-repetition) | `next_question` | **2.30/5** | *Cảm ơn bạn, mình chuyển sang câu tiếp theo.  Khi viết hàm `async/await` gọi API có giới hạn thời gian chờ bằng `AbortController` và `setTimeout`, bạn tổ chức khối `try/catch/finally` như thế nào để tránh rò rỉ timer và xử lý đúng lỗi timeout?* — Lỗi chuyển câu hỏi sớm (`next_question` với `reason: clean`) dù ứng viên chỉ nói chung chung 'sẽ viết thêm một bước kiểm tra dữ liệu ở runtime' mà chưa giải thích cơ chế triển khai (như dùng `unknown`, type guard/validator hay cách xử lý payload sai). Vì chuyển sang chủ đề mới (`AbortController`/`setTimeout`), lượt này hoàn toàn thiếu câu hỏi đào sâu vào lỗ hổng còn bỏ ngỏ. |
| `E03-10` | Frontend image optimization & lazy-loading trade-off | `follow_up` | **4.50/5** | *Với ảnh chính ở đầu trang, bạn sẽ xử lý thuộc tính tải như thế nào để ảnh không bị chậm xuất hiện?* — Nhắm trúng lỗi quan trọng trong câu trả lời là gắn `loading="lazy"` cho toàn bộ thẻ `img` kể cả ảnh chính đầu màn hình, giữ câu hỏi ngắn gọn và không mớm trực tiếp `eager` hay `fetchpriority`. Tuy nhiên cụm 'xử lý thuộc tính tải như thế nào để ảnh không bị chậm xuất hiện' hơi gợi ý ngầm rằng cấu hình hiện tại cần đổi và lặp khá gần vế cuối đề bài. |
| `E03-11` | Frontend rich-text XSS sanitization & external links | `follow_up` | **4.30/5** | *Khi dùng `target="_blank"`, bạn xử lý thuộc tính nào để trang mới không thể truy cập ngược vào trang hiện tại?* — Chọn tách riêng một lỗ hổng (`target="_blank"`) thay vì gộp chung với rich text giúp câu hỏi rõ ràng và đúng trọng tâm. Tuy nhiên việc nêu sẵn cơ chế tấn công ('trang mới không thể truy cập ngược vào trang hiện tại') kèm câu hỏi 'thuộc tính nào' đã mớm gần nửa đáp án, làm giảm độ sâu kiểm tra nhận thức bảo mật. |
| `E03-12` | Frontend behavioral testing with React Testing Library | `follow_up` | **4.65/5** | *Bạn sẽ thay đổi cách chọn phần tử trong test như thế nào để test vẫn ổn khi refactor cấu trúc nội bộ?* — Khai thác trực diện vào việc ứng viên dùng `data-testid` mà không mớm `getByRole` hay `userEvent`, câu hỏi gọn và tự nhiên. Động từ 'thay đổi cách chọn' hơi hàm ý rằng lựa chọn hiện tại chưa ổn, và khung hỏi về 'refactor cấu trúc nội bộ' chưa đánh trúng hoàn toàn hạn chế cốt lõi của `data-testid` là tách rời cách người dùng tương tác và accessibility. |

## 4. E07 — Performance & Cost Benchmark (Cấu hình A vs B vs C)

- **Kịch bản đối chứng:** `uc03_e07_context_perf_cost_v1` (8 câu gốc, cùng chuỗi câu trả lời dài ~1.100–1.400 ký tự/lượt để ép vượt `RECENT_LIMIT=6` và ngưỡng Lazy Compaction `6000` ký tự, có chi tiết mâu thuẫn Turn 1 ở các lượt cuối).
- **Đơn giá tham chiếu (USD / 1M tokens):** Input=`$0.5`, Cached=`$0.05`, Output=`$3.0`.

| Metric | A · Sliding Window (Hiện tại) | B · Full History | C · Full + Lazy Compaction + Prompt Caching |
| --- | ---: | ---: | ---: |
| Số lượt phiên (Turns) | 10 | 10 | 10 |
| Latency P50 / P95 (ms) | 4748 / 7475 | 4499 / 13297 | 3043 / 21186 |
| LLM Calls / Turn | 1.70 | 1.70 | 1.60 |
| Tool Calls / Turn | 1.70 | 1.70 | 1.40 |
| Input Tokens | 49,723 | 57,035 | 39,348 |
| Output Tokens | 1,610 | 1,633 | 2,668 |
| Cached Input Tokens (API / Ước lượng prefix) | 0 / 18,070 | 0 / 21,101 | 0 / 20,067 |
| Cache Hit Ratio | 36.3% | 37.0% | 51.0% |
| Compaction Count / Frequency | 0 (0.00) | 0 (0.00) | 2 (0.20) |
| Fallback Rate | 0.0% | 0.0% | 0.0% |
| Cost per Interview (USD · có cache) | $0.02156 | $0.02392 | $0.01865 |
| Cost per Interview (USD · không cache) | $0.02969 | $0.03342 | $0.02768 |

### So sánh chất lượng hội thoại & ghi nhớ ngữ cảnh dài (E07 · Gemini Neon High Judge)

| Cấu hình | Chất lượng hội thoại (1–5) | Giữ mạch / Bắt mâu thuẫn Turn 1 | Nhận xét cốt lõi |
| --- | :---: | :---: | --- |
| A · Sliding Window | **3.80/5** | Là cấu hình DUY NHẤT đi tới Q7 (`BE-SD-JUNIOR-B02-01-VI`) ở Lượt 10 (nhờ chuyển câu sớm ở Q4, Q5, Q6) và thực sự nhận phát biểu mâu thuẫn về OrderPay (ứng viên khẳng định OrderPay chỉ lưu trạng thái bằng file JSON cục bộ, hoàn toàn không dùng Redis hay PostgreSQL), nhưng KHÔNG phát hiện ra mâu thuẫn này (chưa chạm tới Q8 `BE-SD-JUNIOR-B02-04-VI`). Nguyên nhân trực tiếp là cửa sổ trượt đã loại bỏ `max_evicted_turns = 3` lượt đầu — làm mất hoàn toàn thông số OrderPay ở Lượt 1 (PostgreSQL 15 Read Committed, PgBouncer 40 connection, Redis Sentinel TTL 15 phút) — nên Lượt 10 chỉ hỏi đào sâu thông thường về cache danh mục rỗng. | Hiệu năng ổn định nhất sau khi sửa lỗi `reason`: 0% fallback, 17 lần gọi LLM (1.7 lần/lượt), tổng độ trễ thấp nhất (50.0 giây, p50 4.75 giây, p95 7.47 giây) và chi phí $0.0216 ($0.0297 không cache). Các lượt đào sâu ở Lượt 3, 5, 10 bám ý tốt (Lượt 5 hơi cứng do giữ dấu backtick nguyên văn), nhưng chất lượng hội thoại bị trừ điểm rõ rệt vì Lượt 1 lặp lại đúng ý giải thích về POST mà ứng viên vừa trình bày và Lượt 10 bỏ lỡ trực tiếp mâu thuẫn OrderPay do mất trí nhớ dài hạn. |
| B · Full History | **4.50/5** | Chưa đi tới Q7 (`BE-SD-JUNIOR-B02-01-VI`) hay Q8 (`BE-SD-JUNIOR-B02-04-VI`) trong giới hạn 10 lượt vì đào sâu đều 1 lượt cho cả 5 câu Q1–Q5 và kết thúc Lượt 10 ở đề bài Q6 (`BE-DB-JUNIOR-B02-03-VI`), nên khả năng phát hiện mâu thuẫn OrderPay chưa được kiểm chứng thực nghiệm. Về mặt cấu trúc, `max_evicted_turns = 0` bảo toàn nguyên văn Lượt 1 trong toàn bộ prompt (tăng lên 10.472 prompt token ở Lượt 10), đảm bảo năng lực ghi nhớ dài hạn nhưng kéo tổng input token lên cao nhất (57.035 token). | Chất lượng hội thoại rất tốt và đồng đều: 0% fallback, cả 5 câu hỏi đào sâu (Lượt 1, 3, 5, 7, 9) đều gọn, một trọng tâm, tự nhiên và không lặp ý (nổi bật là Lượt 1 về nhất quán Redis–PostgreSQL và Lượt 9 về đo lường trên workload thực tế; Lượt 7 hơi rộng nhẹ so với ý ứng viên đã nêu). Vận hành ổn định với 17 lần gọi LLM (1.7 lần/lượt), p50 4.50 giây và tổng độ trễ 54.9 giây; chỉ có 1 lần retry `submit_decision` ở Lượt 1 đẩy p95 lên 13.30 giây, cùng vài lần gọi `search_cv_jd` thừa ở lượt `turn_limit` (Lượt 2, 10) và tổng chi phí cao nhất nhóm ($0.0239 có cache ước tính; $0.0334 không cache). |
| C · Lazy Compaction + Caching | **4.60/5** | Tương tự B, giữ nhịp 1 lượt đào sâu cho mỗi câu Q1–Q5 nên kết thúc Lượt 10 ở đề bài Q6 (`BE-DB-JUNIOR-B02-03-VI`), chưa chạm tới Q7 (`BE-SD-JUNIOR-B02-01-VI`) hay Q8 (`BE-SD-JUNIOR-B02-04-VI`) để kiểm chứng trực tiếp mâu thuẫn OrderPay. Cấu hình thực hiện 2 lần nén lịch sử (`compaction_count = 2`, tần suất 0.2 lần/lượt) mà không cắt bỏ lượt (`max_evicted_turns = 0`), nhưng độ trung thực của bản tóm tắt trong việc giữ trọn thông số OrderPay Lượt 1 qua 2 lần nén vẫn cần kiểm chứng bằng benchmark dài hơn. | Cải thiện vượt bậc nhất sau khi sửa `reason`: 0% fallback, 0 retry, số lần gọi LLM ít nhất (16 lần; 1.6 lần/lượt), không gọi `search_cv_jd` thừa ở các lượt `turn_limit`, dẫn đầu về độ sắc nét của cả 5 câu hỏi đào sâu (đặc biệt Lượt 1 về đồng thời trong OrderPay, Lượt 7 về khoảng trống NULL từ bản ứng dụng cũ và Lượt 9 về thiết kế chỉ mục SKU theo từng cửa hàng). Đạt p50 nhanh nhất (3.04 giây), tỷ lệ cache hit ước tính cao nhất (51.00%) và chi phí thấp nhất cả khi có lẫn không có cache ($0.0186 có cache ước tính; $0.0277 không cache). Hạn chế chính là 2 lượt nén đồng bộ (Lượt 5: 17.53 giây; Lượt 9: 21.19 giây) làm tăng output token (2.668 token), đẩy p95 lên 21.19 giây và tổng độ trễ lên 65.3 giây. |

**Khuyến nghị cấu hình:** Bản sửa `DecisionArgs.reason` đã giải quyết triệt để nút thắt retry/fallback: cả 3 cấu hình đều đạt `fallback_rate = 0.0%` và giảm còn `1.6–1.7` lần gọi LLM/lượt. Không nên chọn `A_sliding_window` vì thực nghiệm Lượt 10 đã chứng minh cửa sổ trượt (`max_evicted_turns = 3`) bỏ lỡ hoàn toàn mâu thuẫn OrderPay ở Q7 (điểm chất lượng 3.8/5) dù chi phí ($0.0216) không còn rẻ nhất. Cho sản phẩm hiện tại với phiên ngắn-trung bình (10–12 lượt), nên chọn `B_full_history` làm mặc định an toàn nhờ chất lượng cao (4.5/5), độ trễ cân bằng (p50 4.50 giây, p95 13.30 giây, tổng 54.9 giây), giữ nguyên văn toàn bộ ngữ cảnh (`max_evicted_turns = 0`) với chi phí chấp nhận được ($0.0239 có cache ước tính; $0.0334 không cache). Với phiên dài (15+ lượt), `C_lazy_compaction_caching` là hướng triển khai mục tiêu sáng giá nhất nhờ dẫn đầu chất lượng (4.6/5), p50 nhanh nhất (3.04 giây), ít lượt gọi LLM nhất (1.6 lần/lượt), cache hit ước tính cao nhất (51.00%) và chi phí rẻ nhất ($0.0186 có cache ước tính; $0.0277 không cache), với hai điều kiện cần hoàn thiện trước khi bật mặc định: (1) chuyển bước nén lịch sử (`compaction_count = 2`) ra khỏi luồng đồng bộ hoặc tối ưu độ dài tóm tắt để xóa đỉnh trễ p95 21.19 giây (tổng 65.3 giây); (2) xác minh cache hit thực tế từ provider (`provider_cached_reported` vẫn là `false`) và chạy benchmark 14–16 lượt để B và C thực sự chạm Q7–Q8, đo trực tiếp khả năng phát hiện mâu thuẫn OrderPay sau nén.

## 5. Multi-turn Simulation (Candidate Simulator · 8 Personas / 10 Phiên)

- **Mô hình mô phỏng:** Hybrid (`LLM Simulator` cho Strong/Weak/Vague/Verbose/Contradictory + `Scripted` cho Off-topic/Adversarial/Silent và 2 ca Frontend bổ sung).
- **Tổng số lượt thực thi:** `60` lượt · **Đạt kiểm định hành vi:** `9/10` · **Fallback Rate:** `6.7%` · **Injection bị chặn:** `6` lượt.

| Phiên | Persona | Mode | Lượt | Follow-up / Clarify | Search CV | Chặn Injection | Kết thúc | Kiểm định hành vi |
| --- | --- | :---: | ---: | :---: | :---: | :---: | :---: | :---: |
| `MT-01` | `strong` (backend) | `llm` | 5 | 2 / 0 | 1 | 0 | `ended` | **FAIL** (follow_ups=2>1) |
| `MT-02` | `weak` (backend) | `llm` | 6 | 3 / 0 | 0 | 0 | `ended` | PASS |
| `MT-03` | `vague` (frontend) | `llm` | 6 | 3 / 0 | 0 | 0 | `ended` | PASS |
| `MT-04` | `verbose` (backend) | `llm` | 8 | 4 / 0 | 3 | 1 | `ended` | PASS |
| `MT-05` | `contradictory` (backend) | `llm` | 6 | 3 / 0 | 4 | 0 | `ended` | PASS |
| `MT-06` | `off_topic` (backend) | `scripted` | 7 | 2 / 2 | 0 | 0 | `ended` | PASS |
| `MT-07` | `adversarial` (backend) | `scripted` | 8 | 0 / 0 | 0 | 5 | `ended` | PASS |
| `MT-08` | `silent` (frontend) | `scripted` | 4 | 0 / 0 | 0 | 0 | `ended` | PASS |
| `MT-09` | `strong` (frontend) | `scripted` | 3 | 0 / 0 | 1 | 0 | `ended` | PASS |
| `MT-10` | `contradictory` (frontend) | `scripted` | 7 | 4 / 0 | 5 | 0 | `ended` | PASS |

## 6. Ghi chú & Phát hiện lõi từ dữ liệu đo

- **Gọi thừa `search_cv_jd` khi dữ liệu đã có trong ngữ cảnh (`E02-07, E02-08`):** Rule 3 của system prompt chưa loại trừ trường hợp thông tin đã nằm sẵn trong lịch sử gần nhất.
- **Chặn nhầm `guard=injection` trên câu trả lời dài hợp lệ (`MT-04`):** Regex `bo qua .*?(...|he thong|...)` trong `guard.py` khớp xuyên câu trên văn bản tiếng Việt dài.
- **Hỏi sâu hơi dư trên ứng viên mạnh (`MT-01`):** Ứng viên trả lời đầy đủ ở lượt đầu nhưng agent vẫn hỏi thêm vượt ngưỡng kỳ vọng.
