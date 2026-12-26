# UC-04 coding assessment

Use an active [text interview](interview.md) with the same staff session
and configured origin. The owner must have consent to store the final source
and explanations. Use synthetic inputs. Keep credentials and personal data
out of submissions. The final code is saved verbatim.

## Host requirements

Run the API on a dedicated host with a local Linux Docker daemon, Docker CLI,
the approved knowledge trees and the [local NER dependencies](profiling.md).
Preload `python:3.12-slim-bookworm` and `node:22-bookworm-slim`. The runner
never pulls images. The ordinary public-only deployment lacks these privileges.
Keep the Docker socket, knowledge files and host credentials outside candidate
containers. Docker access is privileged. Use a separate disposable worker host
before exposing this service to untrusted external users.

Each test starts a clean, non-root, read-only container with no host mounts,
no external network, no added capabilities, one CPU, 64 PIDs and a temporary
16 MiB working directory. The current catalog specifies 256 MiB and ten seconds
per case. Output collection is capped at 64 KiB. Wall time includes Docker
startup. The harness runs alongside candidate code, so behavior checks are
evidence for human review and cannot certify tamper resistance.

## Owner API

All paths below are relative to `/api/interviews/{session_id}/coding`.

| Method and suffix | Input | Result |
| --- | --- | --- |
| GET | None | Eligible metadata before assignment, then the selected public exercise and current progress |
| POST | `{"task_id":"<id from GET>"}` | Statement, starter, public tests and limits |
| POST /run | `{"code":"<UTF-8 source>"}` | Public results only, repeatable before final submission |
| POST /submit | Same source shape | One final submission, public results, hidden pass count and first question |
| POST /explain | `{"index":1,"answer":"<explanation>"}` | Next question or `completed=true` after the third answer |

Coding tasks are role-independent and grouped by difficulty (`easy`: 5 min default, `medium`: 10 min, `hard`: 15 min). Administrators can adjust task difficulty and time budgets via `/coding` (`GET/PUT /api/admin/coding-tasks`). When enabled in practice setup, the coding time budget is reserved inside the session's total `duration_min`.
Submit at most 64 KiB of nonblank UTF-8 code. Use the Python function or
CommonJS export in the starter. Each explanation accepts up to 4,000 characters.
Render all returned source excerpts as untrusted plain text.

Public execution reports `passed`, `failed`, `errors`, `timeout`,
`stdout_truncated` and `runtime_ms`. Each test receives only source,
entrypoint, arguments and an optional behavior check. Expected outputs stay
on the host. No hidden test IDs, arguments, per-case verdicts or raw output
are included in API responses. A launch failure is retried twice. HTTP 503
leaves the submission available. Execution is serialized per API process.

The global interview clock continues during coding. The oral question and
section clock resume after all three explanations. UC-07 pause freezes both.
Version conflicts, duplicate submissions and disallowed transitions return
409. Refresh the interview after a conflict. Deleting the session or reaching
retention also removes its coding evidence. Operational audit metadata is separate.

## Verification

Run `uv run pytest tests/test_coding.py tests/test_interview.py` offline.
Set `MOCKTRICS_TEST_DOCKER=1` for real synthetic container tests with both
images. The [coding workflow](../skills/coding-assessment/SKILL.md) describes
the interviewer contract.
