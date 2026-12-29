# UC-05 evidence-based grading

Use the [interview API](interview.md) as the authenticated owner. Configure
the [private retrieval reader](retrieval.md) with `RAG_GRADING_PASSWORD` and
the approved 9Router settings in [.env.example](../.env.example). The ordinary
public-only service cannot retrieve grading records. Keep grading credentials
on a trusted backend. Use a provider authorized to process the required private
criteria and masked answers. Extraction calls can incur charges.

## HTTP contract

Send `POST /api/interviews/{session_id}/grading` with the configured origin,
session cookie and JSON body `{}`. The server reads the stored interview.
It accepts no client-provided score or replacement transcript. Only an ended
session can be graded. A paused or expired pause window is ineligible.

The response contains a `scores` array in plan order. Each entry includes
`competency_id`, `score`, `confidence`, `rubric_version`, `explanation`,
`signals_found`, `signals_missing` and `evidence`. Signal IDs are scoped to
their question. Each quote has a one-based turn ID and source question ID.
The API excludes rubric text, keys, calibration examples and prompts.

Read the saved report with `GET /api/interviews/{session_id}/grading`.
Repeated POST returns the saved report. The active request guard is per
process. Concurrent workers can issue duplicate extraction calls, while the
checkpoint version allows only one committed report. Session deletion and
retention apply to the report. Operational audit metadata remains separate.

| Status | Meaning |
| --- | --- |
| 401 or 404 | Sign-in required, session unavailable to caller, or no saved report on GET |
| 409 | Session still open, same-session grading in progress or conflicting checkpoint |
| 502 | Invalid extraction after one repair attempt |
| 503 | Retrieval, private policy, storage or provider unavailable |

## Evidence and scoring

The grader uses the full masked oral transcript, including follow-ups grouped
by their root question. It excludes empty answers, explicit nonresponses,
injections, off-topic turns and timeouts. It receives neither CVs nor coding
submissions. Coding results remain separate pending a task-specific rubric.

The server validates question, competency, role, rubric ID, version and scale.
9Router identifies attempts, expected signals, common mistakes and demonstrated
technical qualities. Every claim must cite a literal candidate quote from its
own question in both the masked input and the persisted transcript. Multiple distinct
quotes may support a signal. Each quote must pass validation and each signal
counts once. Duplicate citations trigger a repair with a specific reason.
A quote match establishes provenance. Semantic support still needs evaluator review.
The first invalid extraction gets one repair attempt. Failed grading never
publishes a partial report.

The backend pools core and bonus signals across attempted questions.
It applies the supported v1.0 coverage rules, evidence of application and
advanced reasoning, and the rubric's mistake ceiling. A score of 1 requires
an attempted answer. No verified attempt produces `insufficient_evidence`
with zero confidence. A rubric version is null when retrieval was unnecessary.
Confidence is the number of main questions with a cited attempt divided by
the planned question count. It measures coverage and has no probability
interpretation. This report makes no hiring decision.

New checkpoints retain verified uncovered competency IDs. Older checkpoints
cannot reconstruct IDs omitted at session creation.

## Verification

Run `uv run pytest tests/test_grading.py` for extraction, scoring, access and
retention behavior. Run `uv run python -m evals.grading` for three deterministic
paired comparisons each of name, gender, age and hometown. The offline check
compares sanitized inputs, reports and absolute score gaps. It tests one
synthetic answer per attribute with a model double. Live fairness remains unmeasured.

## Single-grader benchmark

Run `uv run python -m evals.uc05.run` to rebuild the [report](../evals/uc05/report.md)
from local `gold_answers.json` and `runs.jsonl` under `evals/data/gold_answers/`.
The benchmark compares three trials per answer with the final consensus score.
It computes rater agreement from the original scores.
The UC-05 and UC-06 gold runners skip the interview injection heuristic for
curated answers. Both retain PII masking and evidence validation. Keep this
mode restricted to curated data. Production grading uses the default checks.

For a new billable run, use
`uv run python -m evals.uc05.run --live --runs evals/data/gold_answers/new.jsonl`
with a new output filename. The live runner uses the local grading reader and
the configured router. It sends masked answers and grading criteria to the
provider. Keep reference data and raw runs out of Git.
