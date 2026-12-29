# Phase 11 recruitment and human review (archived)

> **Historical reference only.** Enterprise recruitment routes (`/recruitment`, `/assessment`, `/admin/recruiters`) and recruiter logins are disabled and unmounted in the active application. Historical PostgreSQL records remain preserved. Follow [workspace setup](workspace.md) and [candidate practice](practice.md) for the active product.

## Preserved design contracts

- **Separation of duties:** Candidate assessment links exchanged an invitation token for a tab-scoped digest credential and never exposed scores or hiring decisions.
- **Human-in-the-loop decisions:** Grading stopped at `awaiting_human_decision`. Only an authenticated Admin or Recruiter could submit an explicit decision (`advance` / `hold` / `reject`) with a nonblank note via `POST /api/applications/{key}/decision`; the endpoint was strictly absent from the agent `ToolRunner`.
- **Append-only audit & pagination:** Decisions recorded one append-only event per application with actor, timestamp, note, and disagreement flag; `GET /api/recruitment` used server-side paging (`APP_RECRUITMENT_PAGE_SIZE`, default 25) as benchmarked in [delivery](delivery.md).

## Legacy verification

With the local accounts database running, set `MOCKTRICS_TEST_ACCOUNTS=1` and run `uv run pytest tests/api/test_workspace.py tests/test_recruitment.py` (uses isolated schemas).
