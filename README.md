# Mocktrics

A self-hosted technical interview agent in development for SE373 (enterprise track, UC-01 through UC-08). The Vietnamese knowledge base covers Backend and Frontend at Intern and Junior levels. Phase 2 adds runtime safeguards and a 9Router client.

## Quick start

Run from the repository root with Python 3.12+ and uv. No model credentials are needed.

```sh
uv sync --locked
uv run mocktrics validate-knowledge
uv run python -m evals.run
uv run ruff check .
uv run pytest
```

For an optional online check, configure 9Router in a local `.env` using [.env.example](.env.example). Run `uv run mocktrics check-model` to send one synthetic request. Provider charges may apply.

Keep repository access restricted. The curated grading material in `data/knowledge/private/` is confidential to candidates.

[Architecture](docs/architecture.md) · [Roadmap](docs/roadmap.md) · [Data sources](data/knowledge/SOURCES.md) · [Codex workflows](docs/codex.md) · [Contributor guide](AGENTS.md)
