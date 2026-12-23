# Knowledge base

- Keep the curated Phase 1 question bank in Vietnamese for Backend and Frontend, Intern and Junior. Preserve source IDs and update linked keys and rubric versions together.
- Track approved course assets under `data/knowledge/public/` and `data/knowledge/private/`. Keep unfiltered exports, model caches, candidate data and credentials outside Git.
- Document provenance and license limitations in [SOURCES.md](../../data/knowledge/SOURCES.md). Keep unreviewed examples separate from evaluation labels.
- Give interviewers access only to public files. Never expose grading keys, rubrics, sample answers, reference solutions or hidden tests to candidates. Repository readers can see both trees.
- Run `uv run mocktrics validate-knowledge` and `uv run pytest tests/knowledge` after changes. Check the affected ID, language, role and level relationships and test for private data leakage.
