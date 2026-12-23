# Mocktrics roadmap

The enterprise track covers UC-01 through UC-08. Phases 1 through 4 are implemented. Phase 4 still needs the 20-CV competency benchmark. Each later phase starts with a review of the relevant legacy behavior and its tests. Record expected results before refactoring, verify failures as well as successful cases, then document any changes.

| Phase | Scope | Acceptance evidence |
| --- | --- | --- |
| 01 | Knowledge base | Filtered catalog, validated links, public access tests and offline CLI |
| 02 | Application foundation | 9Router structured output, redaction, tool permissions, JSONL traces, SQLite audit and offline evaluation |
| 03 | Retrieval | [Hybrid search](retrieval.md), filtered results and isolated PostgreSQL readers |
| 04 | [UC-01 profiling](profiling.md) | Redacted JD and CV profile grounded in evidence |
| 05 | UC-02 planning | Time-bounded plan referencing approved questions |
| 06 | UC-03 interviewing | Consent before recording and bounded follow-ups |
| 07 | UC-07 sessions | Pause, resume, compaction, retention and deletion tests |
| 08 | UC-04 coding | Isolated execution, resource limits and hidden-test confidentiality |
| 09 | UC-05 grading | Evidence-linked scores, missing evidence handling and bias checks |
| 10 | UC-06 council | Independent grades and documented disagreement handling |
| 11 | UC-08 recruitment | Reports and audited decisions made exclusively by a recruiter |
| 12 | Integration and delivery | End-to-end checks, baseline and regression evaluations, deployment guide |

## Staff workspace

The [staff interface and API](workspace.md) support authentication, account administration, a public knowledge dashboard and interview question search. These features precede UC-01. The dashboard reports bank coverage only. Stateless JD and CV analysis is available on the host. Persistent candidate records, interviews, grading and hiring decisions remain in their planned phases.

## Phase 1 scope

| Role | Intern questions | Junior questions | Coding tasks |
| --- | ---: | ---: | ---: |
| Backend | 75 | 74 | 3 |
| Frontend | 27 | 27 | 2 |

The selected subset has 203 Vietnamese questions across 19 competencies. The five coding exercises include no Frontend Junior task. This scope intentionally falls short of the original course targets of three roles, four levels and ten exercises. Do not relabel exercises or invent missing records to fill gaps.
