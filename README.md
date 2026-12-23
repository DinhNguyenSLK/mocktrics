# Mocktrics

A self-hosted technical interview agent in development for SE373 (enterprise track, UC-01 through UC-08). The Vietnamese knowledge base covers Backend and Frontend at Intern and Junior levels. Runtime safeguards and a 9Router client accompany local PostgreSQL retrieval.

## Staff workspace

Open [Mocktrics](http://localhost:3000) after following the [workspace setup](docs/workspace.md). Admins manage recruiter access. Both roles can browse the dashboard, filter questions, view follow-ups and run local semantic search. Both roles can also [analyze a JD and CV](docs/profiling.md) locally with masked text sent through 9Router. See the [roadmap](docs/roadmap.md) for upcoming workflows.

## CLI quick start

Run from the repository root with Python 3.12+ and uv. No model credentials are needed.

```sh
uv sync --locked
uv run mocktrics validate-knowledge
uv run python -m evals.run
uv run ruff check .
uv run pytest
```

For an optional online check, configure 9Router in a local `.env` using [.env.example](.env.example). Run `uv run mocktrics check-model` to send one synthetic request. Provider charges may apply.

For [Phase 3 retrieval](docs/retrieval.md), use the local Jina snapshot and Docker Compose setup described in the guide. Run this example after indexing.

```sh
uv run --extra rag mocktrics search "SQL GROUP BY" --role backend --level intern
```

Keep repository access restricted. The curated grading material in `data/knowledge/private/` is confidential to candidates.

[Architecture](docs/architecture.md) · [Roadmap](docs/roadmap.md) · [Data sources](data/knowledge/SOURCES.md) · [Codex workflows](docs/codex.md) · [Contributor guide](AGENTS.md)
