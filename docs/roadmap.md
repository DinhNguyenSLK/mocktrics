# Mocktrics roadmap

The active product is the [candidate practice & admin workspace](practice.md). Legacy recruitment endpoints are unmounted while historical schema rows remain preserved.

## Implementation & evaluation status (UC-01 – UC-08)

| Phase | Scope | Status & acceptance evidence |
| --- | --- | --- |
| 01 | Knowledge base | **Implemented** · 545 Vietnamese questions, 19 competencies/rubrics, 10 coding tasks × 30 hidden tests (`mocktrics validate-knowledge`) |
| 02 | Application foundation | **Implemented** · 9Router structured JSON, regex PII masking, `ToolRunner` RBAC, JSONL traces, SQLite audit (`evals.run`) |
| 03 | Retrieval | **Implemented & evaluated** · [Hybrid pgvector + BM25 RRF](retrieval.md), 50-query benchmark (`evals/retrieval/report.md`: filtered Recall@5 = 100%, MRR@5 = 0.943; unfiltered Recall@5 = 96%, MRR@5 = 0.882) |
| 04 | [UC-01 profiling](profiling.md) | **Implemented & evaluated** · Parallel LangGraph JD/CV analysis (`evals/uc01/report.md`: PII 47/47, Evidence F1 = 0.931) |
| 05 | [UC-02 planning](architecture.md#phase-5-interview-planning) | **Implemented & evaluated** · Hybrid + LLM planner & 1–1 JD contextualization (`evals/uc02/report.md`, `evals/contextualize/report.md`: 20/20 valid, 4.80/5 JD alignment) |
| 06 | [UC-03 interviewing](interview.md) | **Implemented & evaluated** · 6-node LangGraph agent loop (`evals/uc03/report.md`: E01 100%, E02 tool success 100%, E03 4.38/5) |
| 07 | [UC-07 sessions](interview.md#uc-07-session-controls) | **Implemented** · Pause, resume, early end, compaction, 90-day retention & deletion (unit/API tests; formal eval suite pending) |
| 08 | [UC-04 coding](coding.md) | **Implemented & evaluated** · 7-layer Docker sandbox (`evals/uc04/report.md`: 30/30 parity, 13/13 isolation probes blocked, 0 hidden-test leaks) |
| 09 | [UC-05 grading](grading.md) | **Implemented & evaluated** · Evidence-grounded rubric scorer (`evals/uc05/report.md`: MAE 0.452, 92.9% within ±1, 100% verbatim quotes; 14/40 gold answers so far) |
| 10 | [UC-06 council](council.md) | **Implemented & evaluated** · 3-perspective council + deterministic moderation (`evals/uc06/report.md`: MAE 0.429, ICC(2,1) 0.691) |
| 11 | [UC-08 coaching & memory](practice.md) | **Implemented** · Per-answer STAR feedback & long-term candidate competency memory (`tests/test_memory_coaching.py`; formal eval suite pending; legacy [recruitment](recruitment.md) disabled) |
| 12 | [Integration & delivery](delivery.md) | **Implemented** · Docker Compose, isolated PostgreSQL tests, browser E2E, release checks |

## Current corpus scope

| Role | Easy | Medium | Hard | Total questions | Coding tasks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Backend | 124 | 156 | 49 | 329 | 8 Python + 2 JS (role-independent) |
| Frontend | 108 | 108 | 0 | 216 | *(shared pool, 7 Easy / 3 Medium)* |
| **Total** | **232** | **264** | **49** | **545** | **10 tasks (300 hidden tests)** |

The corpus covers **Backend** and **Frontend** across **Intern** and **Junior** target levels with **19 competencies** (v1.3) and **19 private rubrics** (v1.0). Do not relabel exercises or invent missing records to fill gaps.
