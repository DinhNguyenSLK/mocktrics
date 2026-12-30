# Báo cáo Đánh giá Quyết định Giữ câu gốc vs Viết lại 1–1 theo JD

- **Thời gian chạy:** `2026-12-28 19:07:03 SE Asia Standard Time`
- **Chế độ:** `live` · **Thời lượng tổng:** `154.66s` · **LLM requests:** `20`
- **Tập dữ liệu:** `30` ca có nhãn (`15 keep` / `15 rewrite`; `15 Backend` / `15 Frontend`) tại `evals/data/contextualize/cases.json`
- **JSON đầu ra:** `evals/contextualize/results.json`

## 1. So sánh độ chính xác theo số câu mỗi lần gọi LLM (3 vs 5 vs 10 câu)

| Kích thước lô | Số lần gọi | Accuracy | Rewrite Precision | Rewrite Recall | Rewrite F1 | Giữ đúng (`keep`) | Khớp từ khóa JD | Bám câu gốc | Tổng thời gian | TB / câu |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **3 câu / lần gọi** | 10 | 76,7% | 1,000 | 0,533 | **0,696** | 100,0% | 100,0% | 100,0% | 49.4s | 1648 ms |
| **5 câu / lần gọi** | 6 | 90,0% | 1,000 | 0,800 | **0,889** | 100,0% | 91,7% | 100,0% | 45.0s | 1500 ms |
| **10 câu / lần gọi** | 4 | 93,3% | 1,000 | 0,867 | **0,929** | 100,0% | 92,3% | 100,0% | 59.6s | 1986 ms |

## 2. Phân rã lỗi quyết định (Confusion Matrix & Guardrail)

| Kích thước lô | Đúng `rewrite` (TP) | Đúng `keep` (TN) | Sửa thừa (FP) | Bỏ sót sửa (FN) | Bỏ sót câu | Guardrail chặn |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 câu / lần gọi | 8 | 15 | 0 | 7 | 0 | 1 |
| 5 câu / lần gọi | 12 | 15 | 0 | 3 | 0 | 1 |
| 10 câu / lần gọi | 13 | 15 | 0 | 2 | 0 | 2 |

## 3. Chi tiết quyết định trên từng ca (30 ca)

| Case | Role | Câu hỏi gốc | Nhãn chuẩn | Lô 3 câu | Lô 5 câu | Lô 10 câu |
| --- | --- | --- | :---: | :---: | :---: | :---: |
| `CTX-01` | `backend` | `BE-PF-INTERN-B01-05-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-02` | `backend` | `BE-PF-INTERN-B01-03-VI` | `rewrite` | `rewrite` (OK) | `rewrite` (OK) | `rewrite` (OK) |
| `CTX-03` | `backend` | `BE-API-INTERN-B01-05-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-04` | `backend` | `BE-API-JUNIOR-B02-04-VI` | `rewrite` | `rewrite` (OK) | `rewrite` (OK) | `rewrite` (OK) |
| `CTX-05` | `backend` | `BE-DB-INTERN-B03-01-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-06` | `backend` | `BE-DB-INTERN-B03-02-VI` | `rewrite` | `rewrite` (OK) | `rewrite` (OK) | `rewrite` (OK) |
| `CTX-07` | `backend` | `BE-AT-INTERN-B01-01-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-08` | `backend` | `BE-AT-INTERN-B02-02-VI` | `rewrite` | `rewrite` (OK) | `rewrite` (OK) | `rewrite` (OK) |
| `CTX-09` | `backend` | `BE-SD-INTERN-B02-01-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-10` | `backend` | `BE-SD-JUNIOR-B02-02-VI` | `rewrite` | `keep` (SAI) | `rewrite` (OK) | `rewrite` (OK) |
| `CTX-11` | `backend` | `BE-SEC-JUNIOR-B02-05-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-12` | `backend` | `BE-SEC-INTERN-B02-02-VI` | `rewrite` | `keep` (SAI) | `rewrite` (OK) | `rewrite` (OK) |
| `CTX-13` | `backend` | `BE-DBG-JUNIOR-B02-05-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-14` | `backend` | `BE-VCR-INTERN-B02-01-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-15` | `backend` | `BE-OPS-JUNIOR-B03-04-VI` | `rewrite` | `rewrite` (OK) | `rewrite` (OK) | `rewrite` (OK) |
| `CTX-16` | `frontend` | `FE-PF-INTERN-B01-01-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-17` | `frontend` | `FE-PF-JUNIOR-B01-03-VI` | `rewrite` | `keep` (SAI) | `keep` (SAI) | `rewrite` (OK) |
| `CTX-18` | `frontend` | `FE-UI-INTERN-B02-01-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-19` | `frontend` | `FE-UI-JUNIOR-B02-01-VI` | `rewrite` | `keep` (SAI) | `rewrite` (OK) | `rewrite` (OK) |
| `CTX-20` | `frontend` | `FE-CD-INTERN-B03-01-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-21` | `frontend` | `FE-CD-JUNIOR-B03-03-VI` | `rewrite` | `keep` (SAI) | `keep` (SAI) | `keep` (SAI) |
| `CTX-22` | `frontend` | `FE-SM-INTERN-B01-01-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-23` | `frontend` | `FE-SM-JUNIOR-B02-04-VI` | `rewrite` | `keep` (SAI) | `rewrite` (OK) | `rewrite` (OK) |
| `CTX-24` | `frontend` | `FE-PO-INTERN-B02-01-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-25` | `frontend` | `FE-PO-JUNIOR-B03-03-VI` | `rewrite` | `rewrite` (OK) | `rewrite` (OK) | `rewrite` (OK) |
| `CTX-26` | `frontend` | `FE-AT-INTERN-B03-03-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-27` | `frontend` | `FE-AT-JUNIOR-B02-04-VI` | `rewrite` | `rewrite` (OK) | `rewrite` (OK) | `rewrite` (OK) |
| `CTX-28` | `frontend` | `FE-SEC-JUNIOR-B01-02-VI` | `keep` | `keep` (OK) | `keep` (OK) | `keep` (OK) |
| `CTX-29` | `frontend` | `FE-TD-JUNIOR-B02-01-VI` | `rewrite` | `keep` (SAI) | `keep` (SAI) | `keep` (SAI) |
| `CTX-30` | `frontend` | `FE-CC-JUNIOR-B01-03-VI` | `rewrite` | `rewrite` (OK) | `rewrite` (OK) | `rewrite` (OK) |

## 4. Đánh giá live mức độ liên quan tới JD trên toàn bộ 15 ca `rewrite` (Gemini Neon High)

- **Thời gian chạy live:** `2026-12-28 21:11:41 SE Asia Standard Time` · **Thời lượng:** `22,08s` · **LLM requests:** `4`
- **Cơ chế chạy live:** gọi trực tiếp `select_and_contextualize()` trong `src/mocktrics/planner_llm.py` (`MAX_COMPETENCIES_PER_CALL = 4`, `2` lô Backend: 4 + 3 câu; `2` lô Frontend: 4 + 4 câu) qua `Router` (`flight_model = cx/gpt-6-luna`), yêu cầu viết lại 1–1 toàn bộ 15/15 câu `rewrite` và hậu kiểm bằng `valid_contextualized_text()` (sau khi sửa lỗi chặn nhầm cụm từ kế thừa từ câu gốc như `"Bạn đặt"` ở `CTX-29` và `"đánh giá"` ở `CTX-21`).
- **File lưu output live:** `evals/contextualize/rewrite_live_results.json`
- **Mô hình chấm (LLM-as-a-Judge):** `Gemini Neon (High)` đối chiếu `jd_quote`, câu hỏi gốc và câu mới sinh trực tiếp từ lần chạy live.
- **Thang điểm liên quan JD (1–5):**
  - `5`: Lồng ghép tự nhiên cả bối cảnh nghiệp vụ lẫn công nghệ/công cụ trọng tâm từ JD.
  - `4`: Lồng ghép rõ ràng yếu tố chính của JD (nghiệp vụ hoặc công nghệ), chỉ thiếu chi tiết phụ.
  - `3`: Có gắn một phần ngữ cảnh JD nhưng còn thiếu công cụ/nghiệp vụ chính khác trong JD.
  - `1–2`: Gắn JD mờ nhạt hoặc gượng ép.
  - `0`: Không sinh được câu viết lại hoặc bị guardrail chặn.

### 4.1 Tổng hợp kết quả chạy live và chấm liên quan JD (15/15 câu)

| Phạm vi đánh giá | Số ca | Sinh hợp lệ (sau guardrail) | Guardrail chặn | Liên quan JD (≥ 3/5) | Đạt tốt (4–5/5) | Đạt tối đa 5/5 | Điểm TB liên quan JD | Bảo toàn mục tiêu 1–1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Toàn bộ 15 ca `rewrite`** | **15** | **15 / 15 (100,0%)** | **0** | **15/15 (100,0%)** | **15/15 (100,0%)** | **12/15 (80,0%)** | **4,80 / 5** | **15/15 (100,0%)** |
| — Backend (`rewrite`) | 7 | 7 / 7 (100,0%) | 0 | 7/7 (100,0%) | 7/7 (100,0%) | 5/7 (71,4%) | 4,71 / 5 | 7/7 (100,0%) |
| — Frontend (`rewrite`) | 8 | 8 / 8 (100,0%) | 0 | 8/8 (100,0%) | 8/8 (100,0%) | 7/8 (87,5%) | 4,88 / 5 | 8/8 (100,0%) |

### 4.2 Chi tiết 15 câu mới sinh (live) và kết quả chấm liên quan tới JD

| Case | Role | Câu hỏi gốc | Trạng thái | Điểm JD | Bảo toàn 1–1 | Kết luận | Câu mới sinh (live) & nhận xét liên quan tới JD |
| --- | --- | --- | :---: | :---: | :---: | :---: | --- |
| `CTX-02` | `backend` | `BE-PF-INTERN-B01-03-VI` | `rewrite` | **5/5** | Đạt | **Đạt tốt** | *"Trong dịch vụ đặt vé viết bằng Python và FastAPI, request gửi số lượng ghế là chuỗi "12", nhưng chức năng tính tiền cần số nguyên. Bạn chuyển đổi và xác thực giá trị này thế nào để từ chối chuỗi "abc"?"* — Đủ trọn `Python`, `FastAPI`, `dịch vụ đặt vé`, `số lượng ghế`, giữ đúng mục tiêu ép kiểu & validation. |
| `CTX-04` | `backend` | `BE-API-JUNIOR-B02-04-VI` | `rewrite` | **5/5** | Đạt | **Đạt tốt** | *"Trong hợp đồng REST API của cổng thanh toán ví điện tử xây dựng bằng Spring Boot, vì sao phản hồi lỗi giao dịch nên tách mã lỗi ổn định (error_code) khỏi thông điệp mô tả (message), thay vì chỉ trả về một chuỗi thông báo?"* — Đủ cả `REST API`, `Spring Boot`, `cổng thanh toán ví điện tử`, `lỗi giao dịch`, rất tự nhiên. |
| `CTX-06` | `backend` | `BE-DB-INTERN-B03-02-VI` | `rewrite` | **5/5** | Đạt | **Đạt tốt** | *"Trên nền tảng du lịch trực tuyến, cấu hình tiện ích phòng có thể khác nhau theo loại, còn dữ liệu đối soát đặt phòng có quan hệ và ràng buộc rõ. Bạn giải thích khi nào dùng MongoDB dạng document và khi nào dùng PostgreSQL cho hai phần này?"* — Chuyển 1–1 trọn vẹn cả 2 nghiệp vụ và 2 CSDL theo đúng JD. |
| `CTX-08` | `backend` | `BE-AT-INTERN-B02-02-VI` | `rewrite` | **4/5** | Đạt | **Đạt tốt** | *"Kể một lần bạn chạy Pytest cho dịch vụ quản lý kho vận trước khi gửi thay đổi và gặp test thất bại, có thể trong đồ án. Bạn kiểm tra gì và báo kết quả cho người review trên pull request thế nào?"* — Có `Pytest`, `dịch vụ quản lý kho vận`, `pull request`; chỉ thiếu `GitHub Actions` (và cụm *"có thể trong đồ án"* hơi nhẹ dư khi đã gắn kho vận). |
| `CTX-10` | `backend` | `BE-SD-JUNIOR-B02-02-VI` | `rewrite` | **5/5** | Đạt | **Đạt tốt** | *"Khi học viên đăng ký tài khoản trên nền tảng học trực tuyến, bạn sẽ dùng RabbitMQ để xử lý nền việc gửi thông báo xác nhận và kích hoạt tài khoản như thế nào, đồng thời cho học viên biết kết quả đăng ký ra sao?"* — Đủ `học viên`, `nền tảng học trực tuyến`, `RabbitMQ`, `xác nhận và kích hoạt tài khoản`, câu tiếng Việt rất mượt. |
| `CTX-12` | `backend` | `BE-SEC-INTERN-B02-02-VI` | `rewrite` | **4/5** | Đạt | **Đạt tốt** | *"Hai tài khoản thử nghiệm trong dịch vụ xác thực ngân hàng số dùng chung mật khẩu nhưng dữ liệu mật khẩu lưu bằng Argon2 lại có hash khác nhau. Đồng nghiệp cho rằng hệ thống bị lỗi. Bạn giải thích và kiểm tra hiện tượng này thế nào?"* — Rất sát `dịch vụ xác thực ngân hàng số` và `Argon2`, chỉ thiếu tên ngôn ngữ `Golang`. |
| `CTX-15` | `backend` | `BE-OPS-JUNIOR-B03-04-VI` | `rewrite` | **5/5** | Đạt | **Đạt tốt** | *"Trong hệ thống đặt lịch khám viết bằng NestJS, để mọi dòng log JSON từ controller, service và repository của cùng một request tự động có `request_id` và được đẩy về Grafana Loki mà không cần truyền thêm tham số vào từng hàm, bạn áp dụng cơ chế gắn ngữ cảnh log nào?"* — Đủ `đặt lịch khám`, `NestJS`, `Grafana Loki`. |
| `CTX-17` | `frontend` | `FE-PF-JUNIOR-B01-03-VI` | `rewrite` | **4/5** | Đạt | **Đạt tốt** | *"Bạn cần viết một hàm TypeScript dùng chung để chuyển dữ liệu vận đơn, kho hàng và tài xế từ nhiều endpoint thành các bảng tra cứu theo trường `id`. Bạn thiết kế generic constraint như thế nào để khi trả về, kiểu dữ liệu đầy đủ của từng entity vẫn được giữ nguyên?"* — Đủ `TypeScript` và trọn bộ thực thể `vận đơn, kho hàng, tài xế`; chỉ thiếu `TanStack Query` / `logistics`. |
| `CTX-19` | `frontend` | `FE-UI-JUNIOR-B02-01-VI` | `rewrite` | **5/5** | Đạt | **Đạt tốt** | *"Trong biểu mẫu đăng ký hồ sơ bệnh nhân của cổng đặt lịch khám, các trường chỉ dùng placeholder làm nhãn, lỗi chỉ được báo bằng màu đỏ và không thấy vị trí focus. Bạn sẽ sửa và kiểm chứng khả năng tiếp cận theo WCAG 2.1 AA như thế nào?"* — Bám sát `biểu mẫu đăng ký hồ sơ bệnh nhân`, `cổng đặt lịch khám` và chuẩn `WCAG 2.1 AA` (chỉ thiếu `Tailwind CSS`). |
| `CTX-21` | `frontend` | `FE-CD-JUNIOR-B03-03-VI` | `rewrite` | **5/5** | Đạt | **Đạt tốt** | *"Sau khi tách trang quản lý hợp đồng bảo hiểm bằng React và Radix UI thành 6 component con, mỗi component vẫn phải nhận hơn 10 props và mỗi lần sửa tính năng lại phải mở cả 6 file. Bạn đánh giá ranh giới component hiện tại và tái tổ chức như thế nào để tránh truyền props xuyên tầng?"* — Đủ `hợp đồng bảo hiểm`, `React`, `Radix UI` và `prop drilling`; qua guardrail an toàn sau bản sửa. |
| `CTX-23` | `frontend` | `FE-SM-JUNIOR-B02-04-VI` | `rewrite` | **5/5** | Đạt | **Đạt tốt** | *"Trên trang tìm kiếm khách sạn dùng Next.js App Router, khi đồng bộ bộ lọc giá phòng, ngày nhận phòng hoặc tiện ích lên URL query params, trong trường hợp nào bạn nên dùng `replace` thay vì `push` để không làm hỏng trải nghiệm nút Back của trình duyệt?"* — Khớp hoàn hảo tất cả yếu tố JD (`khách sạn`, `Next.js App Router`, `giá phòng`, `ngày nhận phòng`, `tiện ích`). |
| `CTX-25` | `frontend` | `FE-PO-JUNIOR-B03-03-VI` | `rewrite` | **5/5** | Đạt | **Đạt tốt** | *"Để hiển thị ảnh tin đăng bất động sản qua Cloudflare Images bằng AVIF/WebP mà vẫn hỗ trợ trình duyệt cũ và hạn chế nhảy bố cục, bạn sẽ kết hợp thẻ `<picture>` và `<img>` ra sao, đồng thời lưu ý điều gì để cải thiện CLS và LCP trên thiết bị di động?"* — Đủ `tin đăng bất động sản`, `Cloudflare Images`, `CLS`, `LCP`, `thiết bị di động` (hơi mở rộng nhẹ ý hỏi CLS/LCP ở cuối câu nhưng vẫn bám sát cốt lõi). |
| `CTX-27` | `frontend` | `FE-AT-JUNIOR-B02-04-VI` | `rewrite` | **5/5** | Đạt | **Đạt tốt** | *"Khi dùng MSW giả lập API cho màn hình sao kê giao dịch ví điện tử trong bộ kiểm thử tích hợp với Vitest và React Testing Library chạy trên GitHub Actions, bạn sẽ thiết kế dữ liệu biên như thế nào để tránh việc kiểm thử luôn thành công với dữ liệu thuận lợi nhưng lại lỗi khi gặp dữ liệu thực tế?"* — Đủ trọn `MSW`, `sao kê giao dịch ví điện tử`, `Vitest`, `React Testing Library`, `GitHub Actions`. |
| `CTX-29` | `frontend` | `FE-TD-JUNIOR-B02-01-VI` | `rewrite` | **5/5** | Đạt | **Đạt tốt** | *"Trong ứng dụng học trực tuyến dùng React và Vite, nếu lỗi render làm trắng màn hình khi học viên đang làm bài thi, bạn sẽ đặt Error Boundary và thiết kế màn hình dự phòng ra sao? Những lỗi nào cần được xử lý bằng cơ chế khác, chẳng hạn ghi nhận runtime qua Sentry?"* — Đủ trọn `học trực tuyến`, `React`, `Vite`, `làm bài thi`, `Sentry`; đã qua guardrail sau khi sửa lỗi chặn nhầm `"Bạn đặt"`. |
| `CTX-30` | `frontend` | `FE-CC-JUNIOR-B01-03-VI` | `rewrite` | **5/5** | Đạt | **Đạt tốt** | *"Trước khi lập trình màn hình lọc hồ sơ ứng viên trong hệ thống ATS từ bản Figma chỉ có trạng thái mặc định, bạn sẽ chủ động kiểm tra và thống nhất với Product Owner và UI/UX Designer những trạng thái giao diện nào để hạn chế phải sửa lại khi nghiệm thu?"* — Đủ `màn hình lọc hồ sơ ứng viên`, `hệ thống ATS`, `Figma`, `Product Owner`, `UI/UX Designer`. |

### 4.3 Nhận xét tổng hợp từ đợt chạy live 15/15 câu

- **Tỷ lệ liên quan JD đạt 15/15 (100,0%) với điểm trung bình 4,80/5:** Toàn bộ 15 câu đều được lồng ghép ngữ cảnh nghiệp vụ và/hoặc công nghệ từ JD một cách tự nhiên (`12/15` câu đạt tuyệt đối `5/5`, `3/15` câu đạt `4/5` do chỉ lược 1 chi tiết phụ như `GitHub Actions` ở `CTX-08`, `Golang` ở `CTX-12`, `TanStack Query` ở `CTX-17`).
- **Bảo toàn mục tiêu 1–1 đạt 15/15 (100,0%):** Mọi câu viết lại đều giữ nguyên câu hỏi cốt lõi, độ khó và cơ sở chấm điểm của câu gốc (chỉ có 1 lưu ý nhỏ ở `CTX-25` thêm vế ngắn về `CLS`/`LCP` trên di động nhưng vẫn gắn trực tiếp với thẻ `<picture>`/`<img>`).
- **Sửa lỗi guardrail `valid_contextualized_text()` thành công (`0/15` bị chặn nhầm):** Sau khi cập nhật `_has_new_verdict()` trong `src/mocktrics/planner_llm.py` để chỉ chặn các cụm từ nhận xét/chấm điểm **mới phát sinh** so với câu gốc, cả `CTX-29` (cụm `"Bạn đặt"`) và `CTX-21` (cụm `"đánh giá"`) đều vượt qua guardrail và đạt `5/5`, trong khi các ca chèn nhận xét/chấm điểm giả mạo vẫn bị chặn như cũ.

## 5. Ghi chú thiết kế đo

- Cả 3 cấu hình ở Mục 1–3 và đợt chạy live Mục 4 đều gọi trực tiếp `select_and_contextualize()` và bộ lọc `valid_contextualized_text()` đang chạy thật trong Interview Planner.
- Với cấu hình 10 câu/lần gọi ở Mục 1–3 (15 câu mỗi role không chia hết cho 10), lần gọi thứ 2 mỗi role được đệm đủ 10 câu cùng role nhưng chỉ chấm điểm 5 ca mới chưa chấm để bảo đảm đúng kích thước lô 10 và không chấm trùng.
- Mục 4 chạy live riêng 15 ca `rewrite` với yêu cầu bắt buộc viết lại cả 15/15 câu qua `select_and_contextualize()` (`MAX_COMPETENCIES_PER_CALL = 4`, lưu tại `evals/contextualize/rewrite_live_results.json`) và chấm mức độ liên quan tới JD bằng `Gemini Neon (High)`.
