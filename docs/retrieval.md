# Phase 3 local retrieval

Use the repository root for all commands. The offline unit tests need neither Docker nor model weights. Local retrieval uses PostgreSQL 17, pgvector and Jina on CPU. It does not call 9Router.

## Setup

1. Install the optional dependencies with `uv sync --locked --extra rag`.
2. Copy the RAG settings from [the example](../.env.example) into the local `.env`. Set three distinct random passwords before the first run. The database binds to loopback and uses a persistent volume. Changing the file alone does not rotate existing database passwords.
3. The [encoder](../src/mocktrics/retrieval/encoder.py) loads a pinned Hugging Face snapshot from local cache and runs its model code. Review the revision before installing it on another host. If missing, provision the snapshot once on an approved network.

```sh
uv run --extra rag hf download jinaai/jina-embeddings-v5-text-nano --revision 8a7f00aac812071b69403df470f1038ec85f8925
```

4. Start PostgreSQL, index the complete approved corpus and search it.

```sh
docker compose up -d --wait rag
uv run --extra rag mocktrics index-knowledge
uv run --extra rag mocktrics search "Docker" --role backend --difficulty medium --limit 5
uv run --extra rag mocktrics search "CSS" --role frontend --level intern --kind competency
```

Use `docker compose stop rag` to stop the service while preserving data.

## Data and access

| Schema | Read-only login | Indexed records |
| --- | --- | --- |
| interview | mocktrics_interview | 545 questions with follow-ups and 38 competency-level descriptions |
| grading | mocktrics_grading | 545 scoring keys and 19 rubrics shared across levels |

The owner serializes refreshes with an advisory lock. The input corpus is authoritative. Refreshing removes stale rows and reuses unchanged vectors. A failed refresh rolls back both schemas.

Give the interviewer only `RAG_PUBLIC_PASSWORD` and the port. Never mount the development `.env`, grading files or owner credentials in that process. A grader uses the audited `get_rubric` tool through `retrieval_tools`. An exact question ID links the key and versioned rubric in one SQL statement. Hidden tests, solutions, coding tasks and candidate documents stay outside both indexes.

## Ranking and verification

Role is required. Only competency searches use and require a level. Question filters include `--competency`, `--type` and `--difficulty` (easy, medium, hard). The corpus is Vietnamese only. An empty filter match returns an empty list. Search orders eligible records by exact cosine distance, then combines semantic rank (`w=0.85`) and top-20 Okapi BM25 rank (`w=0.15`, `k1=1.5`, `b=0.75`, Vietnamese/English stopword removal and `camelCase`/`snake_case` tokenization) using weighted reciprocal rank fusion (`RRF_K=15`) in [ranking.py](../src/mocktrics/retrieval/ranking.py). The default limit is five.

```powershell
uv run --extra rag python -m evals.retrieval
uv run --extra rag python -m evals.retrieval.run
$env:MOCKTRICS_TEST_POSTGRES = "1"
uv run --extra rag pytest tests/retrieval
Remove-Item Env:MOCKTRICS_TEST_POSTGRES
```

The [four local probes](../evals/retrieval/probes.py) measure hit rate and mean reciprocal rank at five. They cover one target per role and level as a quick smoke check. For full method comparison (Keyword BM25, Vector Search and Hybrid across unfiltered 545-question and role+competency-filtered scopes), run the [50-query benchmark](../evals/retrieval/run.py), which writes [report.md](../evals/retrieval/report.md) and [results.json](../evals/retrieval/results.json).

Search ranks eligible records even when none fully answers a query. For example, Backend Intern lacks a dedicated question about optimizing SQL GROUP BY. A general SQL question can rank first. Check topic coverage before using results in interviews.
