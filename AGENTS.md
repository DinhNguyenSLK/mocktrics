# Mocktrics contributor guide

## Working agreement

- Communicate with the user in Vietnamese. Write repository documentation, agent instructions, identifiers, comments and commit messages in English.
- Check the request, relevant files and tests first. Ask the user directly in Vietnamese about any outstanding question. Wait for their answer before making the affected decision. Continue independent work when possible.
- Inspect `git status --short` before editing. Preserve unrelated changes. Keep the diff focused on the requested outcome.
- For multi-step changes, share a short plan and identify how to verify success. For review requests, lead with findings and leave files unchanged unless asked to fix them.

## Where to work

See the [roadmap](docs/roadmap.md) for the enterprise interview scope (UC-01 through UC-08). Phase 3 adds [local retrieval](docs/retrieval.md). Use `uv run --extra rag` for Jina commands and keep confidential records behind the grading reader. Run `uv run python -m evals.run` for offline checks. The optional `check-model` command sends a billable request and requires explicit user approval.

- Python 3.12+ with uv. See [pyproject.toml](pyproject.toml) for dependencies, package entry points and pytest discovery. Use uv to manage [uv.lock](uv.lock).
- Application code belongs in [src/mocktrics](src/mocktrics/). The CLI resolves to `mocktrics:main`. Tests belong in [tests](tests/).
- Read [architecture](docs/architecture.md) when choosing file locations or changing boundaries. Distinguish proposed components from implemented behavior.
- See [Codex workflows](docs/codex.md) for task-specific skills. Load only the workflow relevant to the request.

For the [staff workspace](docs/workspace.md), keep HTTP handlers under `src/mocktrics/api/`, account logic under `src/mocktrics/accounts/` and Next.js code under `web/`. Run `npm --prefix web run typecheck` and `npm --prefix web run build` for frontend changes. Use the isolated schema tests for account changes. Never log or commit bootstrap credentials.

## Engineering rules

- Follow KISS and Single Responsibility. Use descriptive names, small focused functions, explicit inputs and early returns. Explain non-obvious reasons in comments.
- Avoid deep nesting, speculative abstractions, hardcoded environment values and temporary workarounds. Fix defects at their source.
- Keep business logic independent of transport and provider clients. Create external resources explicitly. Imports must be free of network calls and data writes.
- Keep secrets in local configuration. Document required variable names with safe examples in [.env.example](.env.example). Never print or commit secrets, private prompts or raw knowledge files.
- Use synthetic fixtures and deterministic doubles for external services. Cover observable behavior and relevant failure paths. Add a regression test for bug fixes when feasible.

## Task-specific rules

Before starting work, read every rule whose scope matches the task. Apply all matching rules across boundaries. Use the audit checklist before handoff.

| Scope | Required reading |
| --- | --- |
| Writing, refactoring or reviewing Python | [clean-code.md](.agents/rules/clean-code.md) |
| Editing knowledge files, loaders or validators | [knowledge-base.md](.agents/rules/knowledge-base.md) |
| Adding, moving or renaming files | [file-placement.md](.agents/rules/file-placement.md) |
| Changing FastAPI routes, schemas or HTTP tests | [backend-api.md](.agents/rules/backend-api.md) |
| Changing LangChain, LangGraph, prompts, retrieval or model integrations | [ai-workflows.md](.agents/rules/ai-workflows.md) |
| Before handing off changes or completing a review | [audit-checklist.md](.agents/rules/audit-checklist.md) |

## Verification and handoff

Run from the repository root. Use `uv sync --locked` for initial setup and `uv run mocktrics` for a CLI smoke check.

- During implementation, run focused tests with `uv run pytest tests/path_to_test.py` using the actual test path.
- For code changes, run `uv run ruff check .` and `uv run pytest` as in [CI](.github/workflows/ci.yml). CI also scans for leaked secrets.
- For documentation or skill changes, verify local links, commands and skill metadata. Confirm the skill description distinguishes its intended task from adjacent workflows.
- Review the final diff and untracked files. Update affected docs and tests. Report changes, checks and remaining gaps honestly. Use the [PR template](.github/pull_request_template.md) when preparing a pull request.
