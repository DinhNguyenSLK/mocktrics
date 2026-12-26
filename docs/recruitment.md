# Phase 11 recruitment and human review

Historical reference only. Recruitment routes and recruiter access are disabled. Existing records are retained. Follow [practice setup](workspace.md) for the current product.

Follow [workspace setup](workspace.md) and run the account migration before upgrading the API. Configure [retrieval](retrieval.md), interview privacy resources and the private [grading reader](grading.md). The public-only API container needs the explicit grading and model configuration described in workspace setup to grade substantive answers. Keep a persistent runtime directory. Use a reachable HTTPS origin for remote invitations.

## Workflow

1. Admin manages Recruiter accounts and inherits all Recruiter permissions. Both active Admin and Recruiter accounts share the same jobs, candidate applications, reports and history under `/recruitment`. Anonymous visitors cannot access this workspace.
2. Create a posting with title, description, role, level and duration. The server pins an approved UC-02 plan by role, level and duration. Create a new posting for a different plan. Closing a job stops intake and new invitations. Existing invitations and sessions continue.
3. Register a candidate once per job and email. Choose a future local start deadline. Copy the invitation privately. There is no email delivery. Reissuing before consent replaces the old link. The deadline governs starting the interview, independently of its duration.
4. The candidate opens `/assessment`. The page removes the fragment, prompts for consent, then exchanges the invitation for a tab-scoped credential. Reload in the same tab. Closing the tab can lose access. Only credential digests are stored on the server. The candidate sees the current prompt and timing, never the report or a decision.
5. Refresh after the interview. Choose [single grading](grading.md) or [council review](council.md). Model calls can incur costs. Each score references validated transcript turns and available rubric versions. A missing score yields insufficient evidence. Otherwise the average is strong at 4 or higher, weak at 2 or lower and moderate in between. The model field identifies the configured model, not a verified provider revision.
6. Grading stops at `awaiting_human_decision`. Only an authenticated Admin or Recruiter can submit an explicit choice and nonblank note to `POST /api/applications/{key}/decision`. No agent receives this operation. The UI requires confirmation and has no preset choice. The service locks the live account and session. One append-only decision event per application records actor, timestamp, note and disagreement. For audit comparison only, advance aligns with strong, reject with weak and hold with moderate or insufficient. Concurrent or repeated submissions receive 409. Invalid staff access to a valid decision request returns 403 and records a denial.

## Search and review

`GET /api/recruitment` selects the newest posting by default. Use job_id, page (starting at 1) and search to filter candidates. The response includes a global pending count, a more flag and only the history of the selected job and visible candidates. The decision endpoint rechecks saved evidence and rejects expired snapshots. See [delivery](delivery.md) for capacity settings.

## Storage and checks

PostgreSQL stores postings, contacts, invitation digests, grading metadata and audit history. Keep notes free of personal data. Interview snapshots use the application ID as owner and follow [interview retention](interview.md). After purge, report details are unavailable. PostgreSQL contacts and audit history have a separate lifecycle and need an operator retention policy. Back up both stores together. Writes across these stores are not a distributed transaction.

With the local accounts database running, set `MOCKTRICS_TEST_ACCOUNTS=1` and run `uv run pytest tests/api/test_workspace.py tests/test_recruitment.py`. The tests use isolated schemas. With the frontend running on localhost port 3000, run `npm --prefix web test -- recruitment.spec.ts` for browser checks with synthetic API responses.
