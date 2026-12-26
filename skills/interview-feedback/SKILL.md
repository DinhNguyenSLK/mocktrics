---
name: interview-feedback
description: Generate grounded per-answer interview coaching feedback (verified answer quotes, expected-signal gaps, STAR model answers for behavioral questions, and an improvement plan) and maintain privacy-safe long-term candidate practice memory. Excludes recruitment decisions and raw CV storage.
---

# Interview feedback and candidate practice memory

## Instructions

Use this skill immediately after an oral practice interview ends and rubric or
council grading completes for the authenticated candidate owner. Produce
actionable Vietnamese coaching for every answered question, build a concise
improvement plan and update the candidate's structured long-term memory so the
next practice session automatically focuses on recorded weak competencies.

## Inputs and outputs

### Inputs

- `session_id`: UUID of an ended candidate practice interview.
- `plan`: Approved `InterviewPlan` with question types and competencies.
- `transcript`: Masked oral `Turn` records for the session.
- `grading` / `council`: Verified `CompetencyScore` records containing verbatim
  `evidence`, `signals_found`, and `signals_missing`.
- `question_keys`: Approved `QuestionKey` records (obtained only via the
  audited grading reader or published edition lookup) supplying
  `expected_signals`.
- `memory` (optional): Existing `CandidateMemory` record for `candidate_id`.

### Outputs

- `CoachingFeedback`:
  - `answers[]`: Per-question feedback containing `strengths[]` (each with a
    verbatim `quote` from `turn.answer`), `missing[]` (each referencing an
    approved `signal_id` and `signal_text` from `expected_signals`),
    `sample_answer`, and `star_sample` (`situation`, `task`, `action`, `result`)
    for every `behavioral` question.
  - `improvement_plan[]`: Sanitized, concrete next actions targeting weak
    competencies.
  - `weak_competencies[]`: Competency IDs scoring below 4.0 for the role.
- `CandidateMemory`:
  - Structured record `{candidate_id, target_role, weak_competencies[], sessions[{session_id, date, role, scores}], improvement_plan[], retention_until, updated_at}`.
  - Readable, editable, and deletable by the candidate owner; expires per the
    configured retention policy (default 90 days in `data_retention.yaml`).

## Procedure

1. Verify that the session belongs to the authenticated candidate, has status
   `ended`, and has completed rubric or council grading.
2. Load each planned question's `QuestionKey` via the authorized grading reader
   or archived edition lookup.
3. For each planned question:
   - Collect `strengths` strictly from verified grading evidence items whose
     `quote` appears verbatim in the corresponding stored `turn.answer`.
   - Collect `missing` strictly from `expected_signals` of that question whose
     `signal_id` was not matched in `signals_found` (core signals first).
   - Draft a better model answer (`sample_answer`). When `question.type` is
     `behavioral`, populate all four STAR sections (`situation`, `task`,
     `action`, `result`). Use 9Router when configured; fall back to the
     deterministic structured builder offline without breaking grounding.
4. Derive `weak_competencies` (competencies scored below 4.0) and build a
   concise, PII-free `improvement_plan`.
5. Sanitize the updated `CandidateMemory` through `redact_fields` and
   `redact_pii`, reject or scrub any PII or protected attribute, and persist it
   with an explicit `retention_until` deadline.
6. On the candidate's next practice session for the same `target_role`,
   automatically prioritize `weak_competencies` from memory so at least 60% of
   planned questions target weak competencies without requiring the candidate to
   re-enter them.
7. When the candidate edits `target_role`, drop stale weak competencies from the
   previous role. When the candidate deletes memory, purge the record completely
   so subsequent sessions retain zero trace of prior memory.
8. Optional tool `schedule_practice` (not enabled by default): when enabled,
   export a PII-free `.ics` practice reminder for weak competencies.

## Constraints

- **100% quote grounding**: Never output a "done well" (`strengths`) comment
  without an exact verbatim `quote` verified in the candidate's stored answer.
- **100% signal grounding**: Never output a "missing point X" (`missing`) item
  unless X belongs to that question's `expected_signals`.
- **STAR requirement**: Every `behavioral` question must include a complete
  Situation, Task, Action, and Result sample answer.
- **Zero PII in memory**: `CandidateMemory` must contain no PII field other than
  `candidate_id`. Never store candidate names, emails, phone numbers, IDs,
  addresses, protected attributes (age, gender, marital status, ethnicity,
  religion, health, birthplace), raw answers, or raw CV text.
- **Retention & user control**: Respect the retention period in section 1.5
  (`data_retention.yaml`), purge expired records on access, and always honor
  candidate view, edit, and delete requests.
- **No hiring decisions**: Coaching is strictly formative for candidate
  practice; never output hiring verdicts or disclose private rubrics verbatim.

## Example

### Behavioral question feedback (STAR)

- Question (`behavioral`): *"Kể về một lần bạn xử lý xung đột kỹ thuật trong nhóm khi chốt thiết kế API."*
- Candidate answer (Turn 1): *"Tôi đề xuất viết tài liệu so sánh hai phương án REST và GraphQL rồi họp 30 phút với cả nhóm để thống nhất."*
- Output:
  - `strengths`: `[{"turn_id": 1, "quote": "viết tài liệu so sánh hai phương án REST và GraphQL", "note": "Đã chủ động chuẩn bị dữ liệu khách quan để trao đổi."}]`
  - `missing`: `[{"signal_id": "sig_result", "signal_text": "Nêu rõ kết quả đo lường được sau quyết định và bài học rút ra", "weight": "core"}]`
  - `star_sample`:
    - `situation`: Bối cảnh dự án phát sinh tranh luận giữa hai phương án thiết kế API trước hạn bàn giao.
    - `task`: Cần thống nhất một phương án khả thi, đảm bảo tiến độ và sự đồng thuận của nhóm.
    - `action`: Soạn bảng so sánh đánh đổi rõ ràng, tổ chức thảo luận dựa trên tiêu chí kỹ thuật và phân công thử nghiệm ngắn.
    - `result`: Nhóm chốt phương án trong một buổi họp, hoàn thành đúng tiến độ và ghi lại bài học quy trình cho sprint sau.

### Memory update

```json
{
  "candidate_id": "00000000-0000-0000-0000-000000000001",
  "target_role": "backend",
  "weak_competencies": ["backend.api_design", "backend.database"],
  "sessions": [
    {
      "session_id": "11111111-1111-1111-1111-111111111111",
      "date": "2026-12-26",
      "role": "backend",
      "scores": {"backend.api_design": 2.0, "backend.database": 2.5}
    }
  ],
  "improvement_plan": [
    "Ôn tập Thiết kế và Phát triển API: bổ sung xử lý idempotency và mã lỗi chuẩn.",
    "Luyện Thiết kế và Tối ưu Cơ sở dữ liệu: phân tích kế hoạch thực thi truy vấn."
  ]
}
```

## Final check

Before returning coaching feedback or saving memory, confirm all items pass:

1. Every `strengths` entry has a non-empty `quote` that is a verbatim substring
   of its referenced `turn.answer`.
2. Every `missing` entry has `(signal_id, signal_text)` matching an entry in
   that question's `expected_signals`.
3. Every `behavioral` question includes all four non-empty STAR fields.
4. Serialized `CandidateMemory` passes automated PII and protected-attribute
   checks (only `candidate_id` identifies the user; no raw CV or answer text).
5. `retention_until` is set from the retention policy and `updated_at` is
   updated.
6. Next-session planning allocates at least 60% of questions to
   `weak_competencies` when memory exists for the same `target_role`, and zero
   old preferences remain after deletion or role switch.
