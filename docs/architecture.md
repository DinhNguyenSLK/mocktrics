# Mocktrics architecture

## Current state

The [practice workspace](practice.md) supersedes the enterprise flows described below. FastAPI authenticates candidates and admins against PostgreSQL. Practice snapshots in SQLite pin a PostgreSQL bank revision. Public questions and private grading material share a revision number and publish in one transaction. Only admins can access the combined bank. Recruitment and invitation handlers are unmounted.

The [CLI](../src/mocktrics/cli.py) keeps the default greeting and adds `mocktrics validate-knowledge [root]`. The root defaults to `data/knowledge` relative to the working directory. Validation runs offline and reports counts or exits with a nonzero status. It does not execute candidate code.

The [knowledge module](../src/mocktrics/knowledge/) has two entry points.

- `load_public(root)` loads the public catalog for interview planning. Only public roles, frameworks, questions, policies and coding materials belong on the interviewer side.
- `validate_knowledge(root)` checks the corpus across both trees. It is a maintainer operation. Question IDs link to grading keys, competency IDs link to rubrics and task IDs pair public exercises with private assets.

The [curated corpus](../data/knowledge/SOURCES.md) includes private grading data in Git. Directory layout alone cannot enforce access control. Keep the repository restricted and mount only the public subtree for future interviewer processes. Never serve the repository as a static site.

## Phase 2 runtime

- [Settings](../src/mocktrics/config.py) read the environment and local `.env` only when the online command runs. Environment values take precedence. Set the API base including the version path, key and model using [.env.example](../.env.example). Use HTTPS outside loopback.
- [9Router](../src/mocktrics/integrations/router.py) accepts a trusted Pydantic response type, masks input text by default, requests JSON via Chat Completions and validates the reply locally. Only the dedicated JD requirements call skips PII masking. The CLI uses a synthetic status check with a 45-second default timeout and no client retries. Provider errors expose only their category or HTTP status.
- [Privacy](../src/mocktrics/core/privacy.py) removes protected keys from nested JSON and masks common contact details, labeled attributes and Vietnamese names in text. Apply `redact_fields` before serializing structured profiles. Rules can miss unlabeled identifiers or mask legitimate words. [UC-01](profiling.md) combines deterministic local regex PII redaction with instruction filtering before any CV content leaves the host. The [profile API](../src/mocktrics/api/profiles.py) owns authentication, upload validation, short-lived redacted staging and router lifetime. The [profiling workflow](../src/mocktrics/profiling/workflow.py) runs two parallel LangGraph `StateGraph` stages: Step 1 runs JD target inference and CV extraction/redaction in parallel before candidate confirmation, and Steps 2–3 run parallel JD requirements and CV evidence extraction followed by gap/weak-evidence synthesis. Use synthetic inputs.
- [ToolRunner](../src/mocktrics/core/tools.py) binds the application-assigned role and handlers. It denies unknown, unbound and unauthorized tools. Only the grader and coding assessment may access rubric and hidden-test handlers. The runner never exposes recruitment decisions. Future handlers must validate their own inputs.
- [Offline evaluation](../evals/run.py) uses the public catalog, synthetic text and a temporary runtime directory. Run `uv run python -m evals.run` from the root for a JSON summary and nonzero status on failure. This checks the foundation independently of model quality.

### Storage boundaries

Under `MOCKTRICS_RUNTIME_DIR` (default `.runtime/`), [JSONL traces](../src/mocktrics/core/trace.py) record session and run IDs, action, role, result status, timing and redaction categories. Token counts depend on provider usage. Estimated USD cost stays null unless both prices and usage are available. Trace files omit prompts, outputs, arguments and exception text.

[SQLite audit](../src/mocktrics/core/audit.py) records allowed and denied confidential access checks in `audit.sqlite3` before execution. Audit write failures block access. SQLite triggers reject updates and deletes through ordinary SQL. Protect local files with OS access controls because a database owner can remove triggers. The [interview API](interview.md) stores consent and turn decisions separately in `interviews.sqlite3`.

## Phase 3 retrieval

[Chunking](../src/mocktrics/retrieval/chunks.py) consumes validated Phase 1 records. [Ingestion](../src/mocktrics/retrieval/ingest.py) refreshes PostgreSQL in one transaction. [Search](../src/mocktrics/retrieval/search.py) uses pgvector and keyword ranking for public content. The grader obtains the exact key and rubric through an audited Phase 2 tool.

See the [retrieval guide](retrieval.md) for local setup, isolation and evaluation. The [roadmap](roadmap.md) covers future interview workflows, orchestration and sandbox execution.

## Phase 5 interview planning

The authenticated [plans API](../src/mocktrics/api/plans.py) accepts JSON at
`POST /api/plans` with a staff session and the configured web origin. Set up
[public retrieval](retrieval.md) first. Send a manual request like this one.

```json
{"role":"backend","target_level":"junior","duration_min":30}
```

Manual input defaults to all competencies for that role with equal weights.
To narrow the scope, supply a nonempty `required_competencies` array of unique
`competency_id` and `weight` pairs from the role framework. Each weight must be
positive and at most one. Alternatively, send `duration_min` and the complete
[UC-01 response](profiling.md) as `profile`. Invalid input, foreign competencies
and flagged profiles return 422 before retrieval. A busy or unavailable search
service returns 503.

The [planner](../src/mocktrics/planning.py) queries Phase 3 with public competency
names and role. Difficulty orders questions from easy to hard. It resolves ranked IDs against the public catalog.
It maximizes distinct competencies first, then total weight and gap count.
It excludes repeated IDs and normalized prompt text, orders each section by
increasing difficulty and reserves spare minutes for follow-ups.

The stateless `InterviewPlan` includes ordered `sections`, each with a
`time_budget_min` and public questions whose `source` is the approved question ID.
Read `uncovered_competencies` and `warnings` even on HTTP 200. If no question
fits, `sections` is empty and the interview cannot start. Otherwise section
budgets sum to the requested duration. Run `uv run pytest tests/api/test_plans.py`
for offline contract tests.

## Phase 6 text interviews

The [interview API](../src/mocktrics/api/interviews.py) accepts a staff attestation
of consent and a verified Phase 5 plan. A [LangGraph workflow](../src/mocktrics/interview/engine.py)
guards each answer, optionally requests a validated follow-up and applies the
server-side time and turn limits. The [SQLite store](../src/mocktrics/interview/store.py)
restricts snapshots to the owner. See the [UC-03 contract](interview.md) for
the transcript, privacy boundaries and verification steps.

## Phase 7 session management

Each committed turn or [session control](interview.md#uc-07-session-controls)
updates the owner-scoped SQLite checkpoint using an independent row version.
The [lifecycle](../src/mocktrics/interview/lifecycle.py) freezes both clocks
without extending retention. The [context builder](../src/mocktrics/interview/context.py)
reconstructs bounded history from the full masked transcript for each probe.
The transcript remains the source of grading evidence.

## Phase 8 coding assessment

The [coding API](../src/mocktrics/api/coding.py) selects one public exercise
inside an active interview. The [assessment](../src/mocktrics/coding/assessment.py)
stores the final source, execution summaries and explanations with the checkpoint.
Only the [audited coding reader](../src/mocktrics/coding/grading.py) loads hidden
cases. The [sandbox](../src/mocktrics/coding/sandbox.py) compares results outside
the disposable [Docker container](../src/mocktrics/coding/docker.py).
See [UC-04](coding.md) for the runtime boundary and verification steps.

## Phase 9 evidence-based grading

The [grading API](../src/mocktrics/api/grading.py) reads an ended session for its
owner. The [grader](../src/mocktrics/grading/service.py) obtains each question
key and rubric through the audited Phase 3 grading reader. It sends a scoped
extraction request to 9Router. [Validation](../src/mocktrics/grading/validation.py)
checks the private join, evidence and signal references before
[local scoring](../src/mocktrics/grading/scoring.py). Only the owner report is
saved in the existing versioned SQLite checkpoint. See the [grading contract](grading.md).

## Phase 10 grading council

The [council API](../src/mocktrics/api/council.py) uses the Phase 9 extraction
and validation path with three independent perspectives. The
[coordinator](../src/mocktrics/council/service.py) joins all initial results
before requesting any justification. The [local moderator](../src/mocktrics/council/moderator.py)
accepts validated exchanges only and has no retrieval or hiring tools.
The [UC-06 contract](council.md) defines aggregation, trace semantics and
offline agreement metrics.

## Staff web application

The [Phase 11 workflow](recruitment.md) separates candidate assessment access from staff sessions. The recruitment service owns shared PostgreSQL records and the decision transaction. Candidate interview snapshots use the application ID as owner. Reports project evidence from the existing grader and council results. The decision endpoint accepts only an active Admin or Recruiter session and is absent from the agent tool registry.

The [Next.js app](../web/app/) proxies same-origin requests to [FastAPI](../src/mocktrics/api/app.py). HTTP handlers delegate to [staff services](../src/mocktrics/accounts/) or the existing knowledge and retrieval modules. The account database has its own volume, migration role and runtime login. Compose supplies the public RAG credential by default. Trusted deployments can opt into the grading reader. See [workspace setup](workspace.md) for the session lifecycle, trust boundaries and commands.

## Phase 12 verification

The [delivery guide](delivery.md) covers browser integration, resource limits, live evaluations and release criteria. Grading releases the database connection before inference and checks the application again before publication. Decisions revalidate the retained score evidence. A persistent API volume keeps SQLite state separate from migration bootstrap credentials.

## Placement guide for future work

Start with one focused Python module for a small capability. Split it when responsibilities diverge. The following paths are options relative to `src/mocktrics/`. Create each only when it has a real caller.

| Responsibility | Suggested location | Boundary |
| --- | --- | --- |
| CLI | `cli.py` | Parse arguments, invoke the operation and format output. Preserve the console entry point. |
| HTTP | `api/` | Validate requests, map results to responses and translate expected failures into HTTP errors. |
| Application behavior | `services/` | Implement use cases with ordinary Python inputs and results. Share logic across entry points. |
| Graph orchestration | `workflows/` | Define typed state, transitions, nodes and explicit termination for multi-step work. |
| External I/O | `integrations/` | Adapt model, storage or retrieval clients. Keep provider-specific objects here. |
| Runtime setup | `config.py` and the application entry point | Validate required settings at startup and supply dependencies to callers. |

## Dependency direction

An entry point constructs dependencies and calls a use case. The use case can accept a callable for external work. A workflow can coordinate several such operations. Keep request objects, CLI printing and provider SDK types out of shared logic. Avoid circular imports between services and workflows.

For example, if a CLI operation later needs an HTTP endpoint, extract its calculation into a function first. Call that function from both entry points and test it directly. Introduce a graph only when the operation needs explicit state transitions.

## Verification by boundary

- Test pure functions with representative inputs and edge cases. Keep fixtures under `tests/` and mirror the package structure as the suite grows.
- Exercise CLI output and exit behavior or HTTP status and response shape at the relevant entry point.
- For workflows, simulate success, provider failure and termination. Bound retries and check for duplicated writes when a step repeats.
- Use temporary directories and synthetic documents for ingestion tests. Keep local data and live credentials out of test fixtures.

When a proposed component is implemented, update the current state, link its real entry point and document its verification command.
