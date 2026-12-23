# Mocktrics architecture

## Current state

The [CLI](../src/mocktrics/cli.py) keeps the default greeting and adds `mocktrics validate-knowledge [root]`. The root defaults to `data/knowledge` relative to the working directory. Validation runs offline and reports counts or exits with a nonzero status. It does not execute candidate code.

The [knowledge module](../src/mocktrics/knowledge/) has two entry points.

- `load_public(root)` loads the public catalog for interview planning. Only public roles, frameworks, questions, policies and coding materials belong on the interviewer side.
- `validate_knowledge(root)` checks the corpus across both trees. It is a maintainer operation. Question IDs link to grading keys, competency IDs link to rubrics and task IDs pair public exercises with private assets.

The [curated corpus](../data/knowledge/SOURCES.md) includes private grading data in Git. Directory layout alone cannot enforce access control. Keep the repository restricted and mount only the public subtree for future interviewer processes. Never serve the repository as a static site.

## Phase 2 runtime

- [Settings](../src/mocktrics/config.py) read the environment and local `.env` only when the online command runs. Environment values take precedence. Set the API base including the version path, key and model using [.env.example](../.env.example). Use HTTPS outside loopback.
- [9Router](../src/mocktrics/integrations/router.py) accepts a trusted Pydantic response type, masks input text, requests JSON via Chat Completions and validates the reply locally. The CLI uses a synthetic status check with a 45-second default timeout and no client retries. Provider errors expose only their category or HTTP status.
- [Privacy](../src/mocktrics/core/privacy.py) removes protected keys from nested JSON and masks common contact details, labeled attributes and Vietnamese names in text. Apply `redact_fields` before serializing structured profiles. Rules can miss unlabeled identifiers or mask legitimate words. [UC-01](profiling.md) adds mandatory local NER. The [profile API](../src/mocktrics/api/profiles.py) owns authentication, upload validation and router lifetime. The [analysis module](../src/mocktrics/profiling/analysis.py) coordinates document masking and two grounded model steps without persisting profiles. Use synthetic inputs.
- [ToolRunner](../src/mocktrics/core/tools.py) binds the application-assigned role and handlers. It denies unknown, unbound and unauthorized tools. Only the grader and coding assessment may access rubric and hidden-test handlers. The runner never exposes recruitment decisions. Future handlers must validate their own inputs.
- [Offline evaluation](../evals/run.py) uses the public catalog, synthetic text and a temporary runtime directory. Run `uv run python -m evals.run` from the root for a JSON summary and nonzero status on failure. This checks the foundation independently of model quality.

### Storage boundaries

Under `MOCKTRICS_RUNTIME_DIR` (default `.runtime/`), [JSONL traces](../src/mocktrics/core/trace.py) record session and run IDs, action, role, result status, timing and redaction categories. Token counts depend on provider usage. Estimated USD cost stays null unless both prices and usage are available. Trace files omit prompts, outputs, arguments and exception text.

[SQLite audit](../src/mocktrics/core/audit.py) records allowed and denied confidential access checks in `audit.sqlite3` before execution. Audit write failures block access. SQLite triggers reject updates and deletes through ordinary SQL. Protect local files with OS access controls because a database owner can remove triggers. The current CLI has no candidate sessions. Consent, decision events and retention enforcement belong to the relevant later workflows.

## Phase 3 retrieval

[Chunking](../src/mocktrics/retrieval/chunks.py) consumes validated Phase 1 records. [Ingestion](../src/mocktrics/retrieval/ingest.py) refreshes PostgreSQL in one transaction. [Search](../src/mocktrics/retrieval/search.py) uses pgvector and keyword ranking for public content. The grader obtains the exact key and rubric through an audited Phase 2 tool.

See the [retrieval guide](retrieval.md) for local setup, isolation and evaluation. The [roadmap](roadmap.md) covers future interview workflows, orchestration and sandbox execution.

## Staff web application

The [Next.js app](../web/app/) proxies same-origin requests to [FastAPI](../src/mocktrics/api/app.py). HTTP handlers delegate to [staff services](../src/mocktrics/accounts/) or the existing public knowledge and retrieval modules. The account database has its own volume, migration role and runtime login. The API deployment receives the public RAG credential only. See [workspace setup](workspace.md) for the session lifecycle, trust boundaries and commands.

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
