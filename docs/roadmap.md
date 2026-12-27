# Mocktrics roadmap

The current product is [candidate practice](practice.md). The enterprise milestones below document its development history. Recruitment is disabled.

The enterprise track covers UC-01 through UC-08. Phases 1 through 11 are implemented on the backend. Phase 4 still needs the 20-CV competency benchmark. Phases 9 and 10 need a matched human-scored benchmark and live model evaluation. Each later phase starts with a review of the relevant legacy behavior and its tests. Record expected results before refactoring, verify failures as well as successful cases, then document any changes.

| Phase | Scope | Acceptance evidence |
| --- | --- | --- |
| 01 | Knowledge base | Filtered catalog, validated links, public access tests and offline CLI |
| 02 | Application foundation | 9Router structured output, redaction, tool permissions, JSONL traces, SQLite audit and offline evaluation |
| 03 | Retrieval | [Hybrid search](retrieval.md), filtered results and isolated PostgreSQL readers |
| 04 | [UC-01 profiling](profiling.md) | Evidence from the JD and masked CV for a candidate-selected role and level |
| 05 | [UC-02 planning](architecture.md#phase-5-interview-planning) | Time-bounded plan referencing approved questions and reporting coverage gaps |
| 06 | [UC-03 interviewing](interview.md) | Consent before recording, bounded follow-ups and structured transcripts |
| 07 | [UC-07 sessions](interview.md#uc-07-session-controls) | Pause, resume, compaction, retention and deletion tests |
| 08 | [UC-04 coding](coding.md) | Isolated execution, resource limits and hidden-test confidentiality |
| 09 | [UC-05 grading](grading.md) | Evidence-linked scores, missing evidence handling and offline paired checks |
| 10 | [UC-06 council](council.md) | Independent grades, bounded justification, agreement and traceable votes |
| 11 | [UC-08 recruitment](recruitment.md) | Shared postings, invitations, online interviews and audited human decisions |
| 12 | [Integration and delivery](delivery.md) | Browser and API checks, paired live evaluation, capacity comparison and release gates |

## Staff workspace

The [staff interface and API](workspace.md) support authentication, account administration, a public knowledge dashboard and interview question search. The dashboard reports bank coverage only. Stateless JD and CV analysis is available on the host. The [recruitment workspace](recruitment.md) connects planning, invited text interviews, grading and human review. Coding and standalone session controls remain API-only.

## Phase 1 scope

| Role | Intern questions | Junior questions | Coding tasks |
| --- | ---: | ---: | ---: |
| Backend | 75 | 74 | 3 |
| Frontend | 27 | 27 | 2 |

The selected subset has 203 Vietnamese questions across 19 competencies. The five coding exercises include no Frontend Junior task. This scope intentionally falls short of the original course targets of three roles, four levels and ten exercises. Do not relabel exercises or invent missing records to fill gaps.
