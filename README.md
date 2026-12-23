# Mocktrics

A self-hosted technical interview agent in development for SE373 (enterprise track, UC-01 through UC-08). Phase 1 provides an offline Vietnamese knowledge base for Backend and Frontend at Intern and Junior levels.

## Quick start

Run from the repository root with Python 3.12+ and uv. No model credentials are needed.

```sh
uv sync --locked
uv run mocktrics validate-knowledge
uv run ruff check .
uv run pytest
```

Keep repository access restricted. The curated grading material in `data/knowledge/private/` is confidential to candidates.

[Architecture](docs/architecture.md) · [Roadmap](docs/roadmap.md) · [Data sources](data/knowledge/SOURCES.md) · [Codex workflows](docs/codex.md) · [Contributor guide](AGENTS.md)
