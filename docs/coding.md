# UC-04 coding assessment

Use an active [text interview](interview.md) with the same authenticated session
and configured origin. The owner must have consent to store the final source
and explanations. Use synthetic inputs. Keep credentials and personal data
out of submissions. The final code is saved verbatim.

## Host requirements

Run the API on a dedicated host with a local Linux Docker daemon, Docker CLI,
and the approved knowledge trees. Preload `python:3.12-slim-bookworm` and
`node:22-bookworm-slim`. The runner never pulls images. The ordinary public-only
deployment lacks these privileges.
Keep the Docker socket, knowledge files and host credentials outside candidate
containers. Docker access is privileged. Use a separate disposable worker host
before exposing this service to untrusted external users.

Each test starts a clean, non-root, read-only container with no host mounts,
no external network, no added capabilities, one CPU, 64 PIDs and a temporary
16 MiB working directory. The current catalog specifies 256 MiB and ten seconds
per case. Output collection is capped at 64 KiB. Wall time includes Docker
startup. Memory-limit kills (OOM) are classified as `errors`, while per-test
time expirations are classified as `timeout`. The harness runs alongside
candidate code, so behavior checks are evidence for human review and cannot
certify tamper resistance.

## Owner API

All paths below are relative to `/api/interviews/{session_id}/coding`.

| Method and suffix | Input | Result |
| --- | --- | --- |
| GET | None | Eligible metadata before assignment, then the selected public exercise, progress and evaluation |
| POST | `{"task_id":"<id from GET>"}` (optional) | Statement, starter, public tests and limits |
| POST /run | `{"code":"<UTF-8 source>"}` | Public results only, repeatable before final submission |
| POST /submit | Same source shape | One final submission, **public results only**, and adaptive Question 1/3 referencing a concrete code line |
| POST /explain | `{"index":1,"answer":"<explanation>"}` | Adaptive next question (2/3, 3/3) grounded in submitted code + prior answers, polite chat refusal on hidden-test probes, or `completed=true` after the third answer |
| POST /evaluate | None (ended session only) | Runs or retries end-of-session hidden tests + `coding-assessment` SKILL evaluation |

Coding tasks are role-independent and grouped by difficulty (`easy`: 5 min default, `medium`: 10 min, `hard`: 15 min). Administrators can adjust task difficulty and time budgets via `/coding` (`GET/PUT /api/admin/coding-tasks`). When enabled in practice setup, the coding time budget is reserved inside the session's total `duration_min`.

The bundled catalog contains seven Easy and three Medium exercises. Eight use
Python and two use JavaScript. Each has 30 hidden cases. During live
interviews, `/submit` executes only the 2–3 public tests so live chat stays
responsive and hidden tests stay untouched. When the interview ends and the
owner triggers `/grading` or `/council` (or retries `/coding/evaluate`), the
backend executes the 30 private hidden cases via audited `Tool.HIDDEN_TESTS`
and grades code quality plus all three explanation answers using
[skills/coding-assessment/SKILL.md](../skills/coding-assessment/SKILL.md).

Submit at most 64 KiB of nonblank UTF-8 code. Use the Python function or
CommonJS export in the starter. Each explanation accepts up to 4,000 characters.
Render all returned source excerpts as untrusted plain text.

Execution via `run_code_in_sandbox` reports `passed`, `failed`, `errors`,
`timeout`, `stdout_truncated` and `runtime_ms`. Each test receives only source,
entrypoint, arguments and an optional behavior check. Expected outputs stay
on the host. No hidden test IDs, arguments, per-case verdicts or raw output
are included in API responses, chat, transcripts, or model prompts. A sandbox
launch failure is retried twice (3 attempts total). At `/submit`, HTTP 503
leaves the submission available. At end-of-session evaluation, oral grading is
preserved and the coding section records `status="sandbox_unavailable"` as a
system error (never counted against the candidate) with retry support via
`POST /coding/evaluate`. Execution is serialized per API process.

The global interview clock continues during coding. The oral question and
section clock resume after all three explanations (or transition to wrap-up
recovery when oral questions are complete). UC-07 pause freezes both.
Version conflicts, duplicate submissions and disallowed transitions return
409. Refresh the interview after a conflict. Deleting the session or reaching
retention also removes its coding evidence. Operational audit metadata is separate.

## Verification

Run `uv run pytest tests/test_coding.py tests/test_interview.py` offline.
Set `MOCKTRICS_TEST_DOCKER=1` for real synthetic container tests with both
images. With the same flag, `uv run pytest tests/test_coding.py -k catalog`
checks all bundled reference solutions against public and private cases using
the production sandbox and a temporary audit directory, and
`uv run python -m evals.uc04.run` executes the full UC-04 evaluation suite
(10 × 3 solutions, malicious isolation probes, 6 minimum eval cases,
automated transcript hidden-leak checks, and retry handling).
The [coding workflow](../skills/coding-assessment/SKILL.md) describes
the interviewer and grading contract.
