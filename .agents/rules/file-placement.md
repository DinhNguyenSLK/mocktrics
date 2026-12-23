# File placement

- Reserve the root for project metadata, tool configuration and entry documentation.
- Place importable Python under `src/mocktrics/`. Use the [architecture guide](../../docs/architecture.md) to select a module. Create directories only as needed.
- Put tests under `tests/` with names that identify the behavior or module. Use pytest temporary paths for generated output.
- Keep project guides in `docs/`, durable task rules in `.agents/rules/` and repeatable procedures in `.agents/skills/<name>/SKILL.md`. Register new rules in [AGENTS.md](../../AGENTS.md).
- Keep raw local inputs out of version control. Track only the approved curated course corpus under `data/knowledge/`. Check ignore coverage before staging any data. Use synthetic fixtures for tracked examples.
- After moving files, check imports, entry points, test discovery and relative links.
