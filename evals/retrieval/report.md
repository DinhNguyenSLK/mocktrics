# Báo cáo Đánh giá Retrieval (pgvector + Jina Embeddings)

- **Thời gian chạy:** `2026-12-28 20:06:50 SE Asia Standard Time`
- **Model embedding:** `jinaai/jina-embeddings-v5-text-nano` (`8a7f00aac812`)
- **Ngân hàng câu hỏi:** `545` câu hỏi (`interview.chunks`) · **Tập đánh giá:** `50` truy vấn (`evals/data/retrieval/queries.json`, bỏ qua bộ lọc theo từng câu của tập eval)
- **Thời lượng tổng:** `136.13s` · **Encode trung bình:** `1914.6 ms/query` · **Hybrid có lọc năng lực:** avg `74.18 ms` (p95 `148.17 ms`) · **Vector Search có lọc năng lực:** avg `66.88 ms` (p95 `138.36 ms`)
- **JSON đầu ra:** `evals/retrieval/results.json`
- **Kết luận tổng thể:** **PASS**

## 1. Tiêu chí chấp nhận

| Tiêu chí | Ngưỡng đạt | Kết quả đo | Trạng thái |
| --- | --- | --- | :---: |
| 1. Tỷ lệ tìm trúng Top-5 (Recall@5 · Hybrid có lọc năng lực) | ≥ 80,0% | 100,0% | **PASS** |
| 2. Chất lượng xếp hạng Top-5 (MRR@5 · Hybrid có lọc năng lực) | ≥ 0,650 | 0,943 | **PASS** |
| 3. Tuân thủ bộ lọc (role, competency) & cách ly dữ liệu private | 100% (0 vi phạm) | filter=50/50 · private_clean=50/50 | **PASS** |
| 4. Độ ổn định thực thi (0 lỗi runtime) | 50/50 truy vấn | 50/50 thành công | **PASS** |

## 2. So sánh phương pháp (Không lọc trên 545 câu vs Lọc theo `role` + năng lực)

| Phương pháp | Recall@1 | MRR@1 | nDCG@1 | Recall@3 | MRR@3 | nDCG@3 | Recall@5 | MRR@5 | nDCG@5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Keyword | 72,0% | 0,720 | 0,720 | 88,0% | 0,790 | 0,813 | 88,0% | 0,790 | 0,813 |
| Vector Search | 82,0% | 0,820 | 0,820 | 96,0% | 0,887 | 0,906 | 96,0% | 0,887 | 0,906 |
| Hybrid | 82,0% | 0,820 | 0,820 | 94,0% | 0,877 | 0,893 | 96,0% | 0,882 | 0,902 |
| Keyword có lọc năng lực | 76,0% | 0,760 | 0,760 | 90,0% | 0,820 | 0,841 | 92,0% | 0,825 | 0,849 |
| Vector Search có lọc năng lực | 92,0% | 0,920 | 0,920 | 100,0% | 0,960 | 0,971 | 100,0% | 0,960 | 0,971 |
| **Hybrid có lọc năng lực** | **90,0%** | **0,900** | **0,900** | **100,0%** | **0,943** | **0,958** | **100,0%** | **0,943** | **0,958** |

## 3. Phân tích theo từng chiều dữ liệu (Hybrid có lọc năng lực vs Vector Search có lọc năng lực)

### 3.1 Theo Role

| Nhóm | Số câu | Hybrid Recall@1 | Hybrid Recall@3 | Hybrid Recall@5 | Hybrid MRR@5 | Hybrid nDCG@5 | Vector Recall@5 | Vector MRR@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `backend` | 25 | 92,0% | 100,0% | 100,0% | 0,953 | 0,965 | 100,0% | 0,980 |
| `frontend` | 25 | 88,0% | 100,0% | 100,0% | 0,933 | 0,951 | 100,0% | 0,940 |

### 3.2 Theo Dạng truy vấn (query_style)

| Nhóm | Số câu | Hybrid Recall@1 | Hybrid Recall@3 | Hybrid Recall@5 | Hybrid MRR@5 | Hybrid nDCG@5 | Vector Recall@5 | Vector MRR@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `clear` | 10 | 100,0% | 100,0% | 100,0% | 1,000 | 1,000 | 100,0% | 1,000 |
| `vague` | 10 | 80,0% | 100,0% | 100,0% | 0,867 | 0,900 | 100,0% | 0,950 |
| `jd_like` | 10 | 80,0% | 100,0% | 100,0% | 0,900 | 0,926 | 100,0% | 0,900 |
| `scenario` | 10 | 100,0% | 100,0% | 100,0% | 1,000 | 1,000 | 100,0% | 1,000 |
| `short_keyword` | 10 | 90,0% | 100,0% | 100,0% | 0,950 | 0,963 | 100,0% | 0,950 |

### 3.3 Theo Độ khó câu đích (difficulty)

| Nhóm | Số câu | Hybrid Recall@1 | Hybrid Recall@3 | Hybrid Recall@5 | Hybrid MRR@5 | Hybrid nDCG@5 | Vector Recall@5 | Vector MRR@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `easy` | 21 | 90,5% | 100,0% | 100,0% | 0,952 | 0,965 | 100,0% | 0,952 |
| `medium` | 22 | 90,9% | 100,0% | 100,0% | 0,947 | 0,961 | 100,0% | 0,955 |
| `hard` | 7 | 85,7% | 100,0% | 100,0% | 0,905 | 0,929 | 100,0% | 1,000 |

## 4. Các ca ngoài Top-5 (Hybrid có lọc năng lực: 0 ca)

Không có truy vấn nào nằm ngoài Top-5 ở cấu hình Hybrid có lọc năng lực.

## 5. Chi tiết 50 truy vấn

| ID | Role | Dạng | Độ khó | Đích | Keyword | Vector | Hybrid | Keyword+Lọc | Vector+Lọc | Hybrid+Lọc |
| --- | --- | --- | :---: | --- | :---: | :---: | :---: | :---: | :---: | :---: |
| `RQ-01` | `backend` | `clear` | `easy` | `BE-PF-INTERN-B01-06-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-02` | `frontend` | `clear` | `easy` | `FE-PF-INTERN-B01-01-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-03` | `backend` | `vague` | `medium` | `BE-PF-JUNIOR-B02-07-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-04` | `frontend` | `vague` | `easy` | `FE-PF-INTERN-B02-03-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-05` | `backend` | `jd_like` | `hard` | `BE-PF-JUNIOR-B03-04-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-06` | `frontend` | `jd_like` | `medium` | `FE-PF-JUNIOR-B03-04-VI` | #2 | #1 | #1 | #2 | #1 | #1 |
| `RQ-07` | `backend` | `scenario` | `easy` | `BE-API-INTERN-B01-02-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-08` | `frontend` | `scenario` | `easy` | `FE-UI-INTERN-B01-03-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-09` | `backend` | `short_keyword` | `medium` | `BE-API-JUNIOR-B02-06-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-10` | `frontend` | `short_keyword` | `medium` | `FE-UI-JUNIOR-B01-01-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-11` | `backend` | `vague` | `hard` | `BE-API-JUNIOR-B03-01-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-12` | `frontend` | `vague` | `medium` | `FE-UI-JUNIOR-B02-03-VI` | #3 | #1 | #1 | #3 | #1 | #1 |
| `RQ-13` | `backend` | `jd_like` | `easy` | `BE-DB-INTERN-B01-05-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-14` | `frontend` | `jd_like` | `easy` | `FE-CD-INTERN-B03-01-VI` | #2 | #2 | #2 | #1 | #2 | #2 |
| `RQ-15` | `backend` | `scenario` | `medium` | `BE-DB-JUNIOR-B02-03-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-16` | `frontend` | `scenario` | `easy` | `FE-CD-INTERN-B01-02-VI` | #1 | #1 | #1 | #2 | #1 | #1 |
| `RQ-17` | `backend` | `short_keyword` | `hard` | `BE-DB-JUNIOR-B01-01-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-18` | `frontend` | `short_keyword` | `medium` | `FE-CD-JUNIOR-B02-03-VI` | #2 | #2 | #2 | #3 | #2 | #2 |
| `RQ-19` | `backend` | `clear` | `easy` | `BE-SD-INTERN-B01-03-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-20` | `frontend` | `clear` | `easy` | `FE-SM-INTERN-B01-02-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-21` | `backend` | `jd_like` | `medium` | `BE-SD-INTERN-B03-02-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-22` | `frontend` | `jd_like` | `medium` | `FE-SM-JUNIOR-B03-01-VI` | #2 | #1 | #1 | #2 | #1 | #1 |
| `RQ-23` | `backend` | `scenario` | `hard` | `BE-SD-JUNIOR-B01-02-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-24` | `frontend` | `scenario` | `medium` | `FE-SM-JUNIOR-B02-03-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-25` | `backend` | `short_keyword` | `easy` | `BE-SEC-INTERN-B01-04-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-26` | `frontend` | `short_keyword` | `easy` | `FE-PO-INTERN-B02-01-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-27` | `backend` | `clear` | `medium` | `BE-SEC-JUNIOR-B02-05-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-28` | `frontend` | `clear` | `easy` | `FE-PO-INTERN-B01-04-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-29` | `backend` | `vague` | `hard` | `BE-SEC-JUNIOR-B03-02-VI` | >10 | #2 | #4 | >10 | #1 | #3 |
| `RQ-30` | `frontend` | `vague` | `medium` | `FE-PO-JUNIOR-B03-02-VI` | #7 | #1 | #1 | #1 | #1 | #1 |
| `RQ-31` | `backend` | `scenario` | `easy` | `BE-AT-INTERN-B01-05-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-32` | `frontend` | `scenario` | `easy` | `FE-AT-INTERN-B01-04-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-33` | `backend` | `short_keyword` | `medium` | `BE-AT-INTERN-B02-02-VI` | >10 | #2 | #2 | #4 | #1 | #1 |
| `RQ-34` | `frontend` | `short_keyword` | `medium` | `FE-AT-JUNIOR-B02-01-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-35` | `backend` | `clear` | `easy` | `BE-DBG-INTERN-B01-01-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-36` | `frontend` | `clear` | `medium` | `FE-AT-JUNIOR-B03-03-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-37` | `backend` | `vague` | `hard` | `BE-DBG-JUNIOR-B03-01-VI` | >10 | #2 | #2 | #8 | #1 | #1 |
| `RQ-38` | `frontend` | `vague` | `easy` | `FE-SEC-INTERN-B01-02-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-39` | `backend` | `jd_like` | `easy` | `BE-VCR-INTERN-B01-04-VI` | #2 | #2 | #2 | #1 | #1 | #1 |
| `RQ-40` | `frontend` | `jd_like` | `medium` | `FE-SEC-JUNIOR-B03-01-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-41` | `backend` | `short_keyword` | `medium` | `BE-VCR-JUNIOR-B02-05-VI` | #8 | #1 | #1 | #6 | #1 | #1 |
| `RQ-42` | `frontend` | `short_keyword` | `medium` | `FE-SEC-JUNIOR-B02-02-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-43` | `backend` | `clear` | `medium` | `BE-OPS-JUNIOR-B02-05-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-44` | `frontend` | `clear` | `easy` | `FE-TD-INTERN-B01-03-VI` | #1 | #1 | #1 | #2 | #1 | #1 |
| `RQ-45` | `backend` | `vague` | `hard` | `BE-OPS-JUNIOR-B01-02-VI` | #1 | >10 | >10 | #1 | #1 | #1 |
| `RQ-46` | `frontend` | `vague` | `medium` | `FE-TD-JUNIOR-B01-01-VI` | >10 | #10 | >10 | #8 | #2 | #3 |
| `RQ-47` | `backend` | `jd_like` | `easy` | `BE-COM-INTERN-B01-03-VI` | #3 | #3 | #3 | #3 | #2 | #2 |
| `RQ-48` | `frontend` | `jd_like` | `easy` | `FE-CC-INTERN-B03-01-VI` | #3 | #1 | #1 | #1 | #1 | #1 |
| `RQ-49` | `backend` | `scenario` | `medium` | `BE-COM-INTERN-B03-02-VI` | #1 | #1 | #1 | #1 | #1 | #1 |
| `RQ-50` | `frontend` | `scenario` | `medium` | `FE-CC-JUNIOR-B01-02-VI` | #1 | #1 | #1 | #1 | #1 | #1 |

## 6. Ghi chú phương pháp đánh giá

- **Nhóm không lọc (`Keyword`, `Vector Search`, `Hybrid`)**: không áp dụng bất kỳ bộ lọc nào (bỏ cả `role` và trường `filters` trong tập eval), truy vấn trên toàn bộ `545` câu hỏi public.
- **Nhóm có lọc năng lực (`Keyword có lọc năng lực`, `Vector Search có lọc năng lực`, `Hybrid có lọc năng lực`)**: lọc theo `role` và `competency` đích của từng truy vấn (bỏ qua trường `filters` riêng lẻ của tập eval).
- **Cách tính chỉ số**: tính theo đúng 1 câu đích `expected_question_id` của mỗi truy vấn ở các mốc `k ∈ {1, 3, 5}` (vì mỗi truy vấn có đúng 1 câu đích nên `Recall@1 = MRR@1 = nDCG@1`).
- **Keyword**: xếp hạng thuần bằng Okapi BM25 (`k1=1.5, b=0.75`, lọc stopword tiếng Việt/Anh, tách `camelCase`/`snake_case`, dùng chung `mocktrics.retrieval.ranking.lexical_scores`).
- **Vector Search**: truy vấn pgvector thuần theo khoảng cách cosine (`embedding <=> query_vector`), không qua bước `rerank`.
- **Hybrid**: kết hợp thứ hạng khoảng cách cosine của pgvector (`w=0.85`) và top-20 BM25 (`w=0.15`) bằng Weighted Reciprocal Rank Fusion (`RRF_K = 15`, `mocktrics.retrieval.ranking.rerank`).
