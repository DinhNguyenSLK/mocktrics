# Phase 12 verification and delivery

Follow [workspace setup](workspace.md), [retrieval](retrieval.md), [coding prerequisites](coding.md) and [practice](practice.md). Keep PostgreSQL and interview runtime backups together. Recruitment evaluations below are historical.

## Integration and regression

Run from the repository root. Use a local indexed database, preloaded sandbox images and Chrome. Leave port 8001 free. After the build, run `npm --prefix web run start -- --hostname 127.0.0.1 --port 3000` in another terminal with the default API origin before enabling browser tests.

```powershell
uv run ruff check .
uv run python -m evals.run
uv run python -m evals.grading
npm --prefix web run typecheck
npm --prefix web run build
$env:MOCKTRICS_TEST_ACCOUNTS = "1"
$env:MOCKTRICS_TEST_POSTGRES = "1"
$env:MOCKTRICS_TEST_DOCKER = "1"
$env:MOCKTRICS_TEST_BROWSER = "1"
uv run pytest -rs
npm --prefix web test -- workspace.spec.ts profiles.spec.ts
```

The browser fixture starts FastAPI on loopback with an isolated account schema and temporary interview store. It registers a synthetic candidate, completes manual practice, grades answers and opens feedback from history. It uses deterministic doubles for external services. Keep test artifacts private.

CI runs isolated PostgreSQL account tests and offline evaluations. Check skipped tests explicitly. Run Docker builds separately from timed sandbox tests. The sandbox timeout includes container startup.

## Capacity and consistency

The default page contains up to 25 applications from one job. Search runs on the server. Only the job and visible applications contribute history. Set APP_RECRUITMENT_PAGE_SIZE and APP_GRADING_CONCURRENCY to positive integers to tune capacity. Grading defaults to two concurrent sessions per API process. Busy workers return 503 and duplicate sessions return 409. Inference runs outside PostgreSQL transactions. SQLite checks snapshot versions and the report publisher checks the locked application again before writing. Separate stores still require coordinated recovery. Multiple replicas can duplicate inference. Use a single API process until shared task ownership and storage are available.

Run `uv run python -m evals.overview --page-size 25` for an unpaged versus paged comparison in a rolled-back schema. Each application has one synthetic event. Measurements cover database reads, response validation and JSON serialization after one warm-up. They exclude HTTP, rendering and connection setup.

| Applications | Full median ms | Paged median ms | Full bytes | Paged bytes |
| ---: | ---: | ---: | ---: | ---: |
| 100 | 33.56 | 22.36 | 35600 | 9055 |
| 1000 | 260.22 | 13.03 | 355101 | 9080 |
| 5000 | 1228.18 | 65.01 | 1779101 | 9103 |

These local measurements compare the same implementation with and without a page limit, over five measured iterations per mode during a test run. They do not establish concurrent throughput or a production latency target.

## Live evaluation

Only with explicit billing approval, run `uv run python -m evals.live --max-requests 90`. The client counts outbound requests including retries across council threads. Each run creates a unique runtime evaluation directory. Traces contain usage and timing metadata. A missing price or usage leaves USD cost unknown.

Single and council cases use the same synthetic rubric and answers through production extraction and evidence validation. The paired check compares three answers under four label substitutions. A missing score or nonzero gap returns a nonzero exit. Evaluate accuracy separately against [matched human labels](council.md).

| Observed workload | Requests | Input tokens | Output tokens | P50 ms | P95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Connectivity | 1 | 80 | 9 | 6500 | 6500 |
| Single | 3 | 2824 | 424 | 4771 | 6867 |
| Council | 9 | 8580 | 1461 | 6258 | 6710 |
| Paired inputs | 24 | 22706 | 4493 | 4400 | 5908 |
| Additional identical-answer control | 8 | 7488 | 1043 | 3842 | 5592 |

Percentiles measure case wall time. With three grading cases the upper percentile equals the maximum. Scores were [3, 4, 1] for UC-05 and [3, 3, 1] for UC-06. No human labels were available. The strict paired check failed for one age pair by one point. Eligible answer text matched within all twelve pairs after masking. Repeating the same unlabeled response produced seven scores of 3 and one of 4. This small sample cannot establish age causality or fairness. Keep the result open pending a larger randomized matched study with repeated controls.

## Release checks

Verify readiness, restart persistence, grading reader isolation, expired evidence rejection and manual decision audit. The readiness probe checks schema access and runtime writes. It does not verify model quality or provider connectivity. Never mount the Docker socket into the web API. Exercise coding on an isolated host. Keep release approval pending when required tests are missing or the paired check fails.
