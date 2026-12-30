# UC-06 grading council

Use the [UC-05 configuration](grading.md) and an ended [interview](interview.md).
Only the authenticated owner can request or read the report. This workflow
uses the configured 9Router model and can incur multiple billable requests.

## HTTP operations

- Send `POST /api/interviews/{session_id}/council` with JSON `{}`, the session
  cookie and the configured origin. Repeated requests return the saved report.
- Use `GET /api/interviews/{session_id}/council` to read it without running
  the graders. Missing reports and other owners' sessions return 404.
- An open session or competing grading request returns 409. If all initial
  graders fail across assessable competencies, the server returns 503 and
  leaves the report unset so the owner can retry.

The report and coordination trace share session retention and deletion.
The single-grader report remains separate. The reservation is process-local.
Across API workers the SQLite version protects the committed result, though
concurrent requests can still cause duplicate model calls.

## Agent contracts

The coordinator dispatches the technical, behavioral and critical perspectives
through a pool of three workers. Each invocation receives a separate copy of
the oral transcript and a single plan section. Only eligible masked answers
for that section and the corresponding approved criteria enter the model
request. Each worker has its own HTTP client and audited retrieval run.
There is no shared conversation, candidate profile, coding submission or
prior UC-05 report in the request. Independence here means isolated contexts.
Graders using the same underlying model may share biases.

Each worker returns a validated [CompetencyScore](../src/mocktrics/grading/models.py).
UC-05 permits one repair of invalid evidence. Exhaustion records
`invalid_output` for that invocation. Infrastructure failures record
`unavailable`. The moderator receives [exchanges](../src/mocktrics/council/models.py)
after all initial workers finish. It never receives private keys or model prompts.

For every competency, compare the highest and lowest numeric grades. A gap
of at least two starts one justification round for the numeric voters on
that competency. Each sees only its own earlier assessment, with the original
evidence context. A failed justification retains the original vote and flags
human review. A valid revision can withdraw its vote for insufficient evidence.

| Numeric votes after moderation | Result |
| --- | --- |
| Three | Median. Flag a persistent gap of at least two or failed justification. |
| Two | Arithmetic mean, including half points. Always flag human review. |
| Zero or one | No numeric result. Distinguish insufficient evidence from grader failure. Flag a lone vote or failure. |

An unasked competency or a competency without eligible answers requires no
model call. All-insufficient cases have no artificial numeric agreement.
There is no hiring decision.

## Read the report

For each entry in `scores`, resolve the IDs in `votes` against `trace[].run_id`.
The trace identifies the grader, competency, phase, validated result or error,
model call count, elapsed time and estimated cost. Follow `previous_run_id`
to the original vote. Each numeric score links to candidate turn IDs and
verbatim quotes. Trace entries are grouped by round and plan order.
Raw failed responses are discarded.

`initial_agreement_rate` and `agreement_rate` measure the share of complete
three-vote competencies with a spread below two in the respective round.
An empty denominator yields null. Partial results are visible in the individual
scores. A missing cost estimate makes aggregate cost null.

## Offline evaluation

Run `uv run pytest tests/test_council.py tests/test_grading.py` without a
live provider. Synthetic cases check concurrency, errors, access, revisions,
and metric calculations. They do not establish live model quality.

To evaluate existing reports, run `uv run python -m evals.council path/to/reports.jsonl`.
Keep the input private and outside Git. Each line holds a unique `item_id`,
a `report` object from GET and a `gold` map of competency IDs to
human scores from 1 to 5. Use `--agreement-only` for unlabeled samples.
Empty or incomplete coverage fails validation. The evaluator makes no model calls.

ICC(2,1) uses complete initial triples and absolute agreement. Undefined
estimates return null. Compare the initial mean spread by competency, matched
MAE for each grader and the council, and the number of labeled comparisons.
Council latency is wall time including justification. Per-role totals sum
initial worker durations and are estimates of serial grading effort. For a
measured single-grader baseline, run a separately authorized UC-05 benchmark.
