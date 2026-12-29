# UC-03 text interviews

Use the [practice API](workspace.md) with the configured origin and a signed-in
session cookie. Follow the [profiling setup](profiling.md) for local privacy
redaction and 9Router. Keep the RAG extra enabled on the API host. Protect
`MOCKTRICS_RUNTIME_DIR` with filesystem permissions.

## Run an interview

1. Obtain an [InterviewPlan](architecture.md#phase-5-interview-planning).
   Review coverage warnings. The plan needs at least one section.
2. Obtain the candidate's consent for recording, processing masked answers with
   the model provider and retaining the transcript. The authenticated owner
   attests to consent by sending JSON to `POST /api/interviews` with
   `consent` set to true and the complete plan under `plan`. False returns 403
   before storage. A modified question or invalid budget returns 422.
3. Read the 201 response. Present `decision.utterance` and keep `session_id`
   and `turn`. Send JSON to `POST /api/interviews/{session_id}/answers`.

   ```json
   {"turn":1,"answer":"Tôi dùng bộ nhớ đệm để giảm độ trễ truy vấn."}
   ```

4. Repeat with the returned turn while `status` is `active`. A completed session
   has status `ended`. Answers accept up to 4,000 characters. A stale turn or a completed
   session returns 409. Refresh via `GET /api/interviews/{session_id}`.
   Missing, expired and other owners' sessions return 404.

The owner receives the current question ID, consent timestamp, remaining
session and section seconds, follow-up count and structured transcript.
Each entry includes the prompt, source question ID, competency, masked answer,
guard classification, timestamp and decision. Timeout entries have null answers.
Timestamps use Unix seconds. No score or hiring recommendation is produced.

## Runtime behavior

- Live sessions run as a continuous chatbot controlled by a bounded 6-node
  LangGraph agent loop (`guard` → `compact_context` → `agent_reason` ⇄
  `agent_tools` → `fallback_decide` → `finalize`, capped at `MAX_AGENT_STEPS = 4`).
- Sessions begin with an interactive `intro` greeting before transitioning into
  `interview` Q&A. During live (`active`/`paused`) sessions, question counts,
  section roadmaps, and manual section switching (`POST /section` returns `403`)
  are hidden so candidates interact strictly with the interviewer stream.
- The local guard blocks empty inputs and prompt injections (including
  Base64-encoded payloads) without writing blocked turns to the grading
  `transcript`; three consecutive blocked attempts on the same question
  auto-advance cleanly.
- Candidate messages are wrapped in `<candidate_response>` delimiters. When a
  personalized session has a `ProfileContext` (server-re-sanitized redacted CV
  text, cleaned JD text, UC-01 evidence, and gaps), the interviewer binds
  `search_cv_jd` and `submit_decision` via `ToolRunner` (`Role.INTERVIEWER`,
  strictly denying confidential rubric/hidden-test tools). Invalid decisions
  return structured error codes in `ToolMessage` for bounded self-correction.
  Exhausted steps or tool-calling failures fall back to `Router.generate`
  structured JSON and then to deterministic hints/progression.
- When coding is enabled, completing the main oral plan enters `phase="coding"`
  and posts an interactive **Bài tập code** card in chat. Submitting code closes
  the modal and runs the three explanation prompts directly inside the chat
  stream. Afterward, if at least 2 minutes remain and a skipped competency has
  unused `easy` questions in the pinned bank revision, the interviewer offers
  one optional recovery round via `Tool.SEARCH` and appends approved `easy`
  questions to `state.plan.sections` so grading/council/coaching remain intact.
- The server checks deadlines on reads, before accepting answers and after
  model processing. A late turn is discarded. A section timeout advances to the
  next section, and the session deadline ends the interview.
- SQLite stores the verified plan, live chat timeline, and masked transcript in
  `interviews.sqlite3`. The public retention policy currently allows 90 days
  from consent. Expired rows are purged on the next store operation. Concurrent
  updates use optimistic `version` and `turn` checks.

Run `uv run pytest tests/test_interview.py` with deterministic model doubles.
See `evals/uc03/report.md` for live agent decision, tool-calling, question-quality,
and multi-turn benchmark results.

## UC-07 session controls

Only the authenticated account that created the session can read,
answer, pause, resume or delete it. No anonymous link is issued. Keep the
session ID to reopen it after a restart. Read the latest snapshot with
`GET /api/interviews/{session_id}` before changing state.

| Operation | Request | Effect |
| --- | --- | --- |
| Pause | `POST /api/interviews/{session_id}/pause` | Freezes both clocks and sets `resume_until` |
| Resume | `POST /api/interviews/{session_id}/resume` | Restores the pending question, follow-up count and remaining time |
| End early | `POST /api/interviews/{session_id}/end` | Marks an active or paused session as `ended` while preserving the transcript for grading |
| Delete | `DELETE /api/interviews/{session_id}` | Returns 204 and removes the checkpoint and transcript |

All three POST requests take the latest `version` in JSON, for example
`{"version":5}`. The version changes on each committed update including
pause, resume and early end. Answer requests still use `turn`. Refresh on 409. Only
committed turns survive process termination. The active clock keeps running
through disconnections unless a pause was committed.

While paused, `turn` is null. Resume is allowed for 24 hours per pause,
capped by the original retention deadline. After that, status is `expired`
and resume returns 410. The owner can still read or delete the transcript.
At 90 days from consent, the entire row becomes unavailable and the API
returns 404. Store access purges expired rows. To clean up during idle periods,
run `uv run mocktrics purge-interviews` periodically with the API's runtime
directory. The command prints only the deletion count. Scheduling is external.
Separate operational logs and backups have their own lifecycle.

### Context and evidence

The interviewer receives a local summary of the objective, competency coverage
with evidence and unresolved turn numbers, pending question ID, constraints and
next action. History includes up to six complete recent turns and verbatim
older probe spans when space allows. The 12,000-character limit applies to
serialized history only. The current prompt, hints and latest masked answer
are separate. A history summary too large to fit stays local.

Use the complete masked transcript for grading. Resolve evidence by session ID
and one-based turn number, then check the competency and source question ID.
Coverage identifies candidate evidence for review and makes no scoring claim.
Run `uv run pytest tests/test_interview.py` for restart, conflict, context
budget, ownership and deletion checks.
