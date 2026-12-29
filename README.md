# Mocktrics: Adaptive AI Technical Interview & Evidence-Based Assessment Platform

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.165%2B-009688?logo=fastapi&logoColor=white)](src/mocktrics/api/app.py)
[![Next.js 16](https://img.shields.io/badge/Next.js-16.5-111827?logo=nextdotjs&logoColor=white)](web/package.json)
[![PostgreSQL 17 + pgvector](https://img.shields.io/badge/PostgreSQL_17-pgvector-4169E1?logo=postgresql&logoColor=white)](compose.yaml)
[![LangGraph](https://img.shields.io/badge/LangGraph-Agent_Orchestration-7C3AED)](src/mocktrics/interview/engine.py)
[![Docker Sandbox](https://img.shields.io/badge/Docker-Isolated_Coding_Sandbox-2496ED?logo=docker&logoColor=white)](src/mocktrics/coding/docker.py)

**Privacy-preserving · Hybrid RAG · Sandboxed Coding · Evidence Coaching** — built for Vietnamese **Backend** and **Frontend** candidates (**Intern** and **Junior** levels). Mocktrics unifies local PII-redacted CV/JD profiling, hybrid `pgvector` + BM25 retrieval, bounded LangGraph oral interviewing, disposable Docker coding sandboxes, verbatim-quote-verified single/council grading, and closed-loop STAR coaching with long-term memory.

[The Problem](#the-problem--why-mocktrics) · [UI Showcase](#product-walkthrough-live-ui-showcase) · [Architecture & Workflows](#architecture--subsystem-workflows) · [Evaluation Results](#empirical-evaluation-results) · [Quick Start](#getting-started) · [Security & Privacy](#security-privacy--data-boundaries) · [Documentation](#documentation)

<p align="center">
  <img src="docs/assets/diagrams/system-overview.png" alt="Mocktrics End-to-End Architecture Workflow (UC-01 through UC-08)" width="100%" />
</p>
<p align="center">
  <sub>End-to-end architecture workflow (<code>UC-01 → UC-08</code>) — <a href="docs/system_overview_diagram.html">interactive animated diagram</a> · <a href="docs/assets/diagrams/">all workflow diagrams</a></sub>
</p>

---

## The Problem & Why Mocktrics

Junior engineers and graduating students rarely have access to realistic, structured technical interviews with honest, actionable feedback. Generic chatbot prompts fall short in five critical ways—each engineered out of Mocktrics by construction:

| Challenge in Generic AI Mock Interviews | How Mocktrics Solves It |
| --- | --- |
| **Hallucinated scores & ungrounded feedback** | LLMs never assign numeric scores directly. Graders extract rubric signals backed by **100% verbatim transcript quotes**, and a deterministic Python engine computes `1–5` rubric scores (`insufficient_evidence` when unattempted). |
| **Rubric & hidden-test leakage** | Strict physical and role-based isolation (`ToolRunner` RBAC + distinct PostgreSQL `interview` and `grading` schemas). Interviewers can never access scoring keys, rubrics, or hidden coding tests. |
| **Generic questions disconnected from CV/JD** | Two-stage parallel LangGraph profiling masks CV PII locally via deterministic regex, maps JD requirements vs. CV evidence, and plans gap-weighted interviews with optional **1–1 JD contextualization**. |
| **Unsafe or superficial coding rounds** | Candidate Python/JS code runs inside **7-layer disposable non-root Docker containers** (`--network=none`, `--read-only`, 1 CPU, 64 PIDs, 256 MiB RAM, 10s/test) with 3 adaptive code-explanation questions and 30 post-session hidden tests. |
| **Stateless practice with no progression** | **UC-08 coaching & memory** saves per-answer strengths, missing core signals, STAR sample answers, and weak competencies (`score < 4/5`), automatically prioritizing weak areas in the next **UC-02** interview plan. |

### At a Glance

- **Curated Vietnamese Knowledge Corpus (`545` Questions):** `329` Backend (`124` easy · `156` medium · `49` hard) and `216` Frontend (`108` easy · `108` medium) across **19 competencies** (v1.3) paired 1-to-1 with **545 private grading keys** and **19 v1.0 rubrics** (`361` technical, `158` situational, `26` behavioral).
- **Sandboxed Coding Catalog (`10` Tasks · `300` Hidden Tests):** `8` Python + `2` JavaScript (`7` Easy, `3` Medium), each backed by `30` private hidden test cases and host-side oracle verification.
- **Full-Stack Production Architecture:** FastAPI + LangGraph + PostgreSQL 17 (`pgvector`) + SQLite optimistic-locked checkpoints & append-only audit triggers + Next.js 16 candidate & admin workspace.

---

## Product Walkthrough (Live UI Showcase)

> *Captured directly from the Next.js 16 production build using synthetic demo data. Browse the full gallery in **[`docs/assets/ui/`](docs/assets/ui/)** (`ui-dashboard`, `ui-profiling`, `ui-interview`, `ui-coding-sandbox`, `ui-feedback-star`).*

<table>
  <tr>
    <td align="center">
      <img src="docs/assets/ui/ui-dashboard.png" alt="Mocktrics Candidate Progress Dashboard and Long-Term Memory" width="100%" />
      <br />
      <sub><strong>1. Candidate Progress Dashboard &amp; Long-Term Memory (<code>UC-08</code>)</strong> — Readiness score, multi-session trends, per-competency bars, and weak-area priority plans.</sub>
    </td>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/assets/ui/ui-coding-sandbox.png" alt="Mocktrics Interactive Sandboxed Coding Modal" width="100%" />
      <br />
      <sub><strong>2. Live Interview &amp; Isolated Docker Coding Modal (<code>UC-03</code>, <code>UC-04</code>)</strong> — Real-time public test execution inside a non-root, no-network container before 3 adaptive code-explanation chat prompts.</sub>
    </td>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/assets/ui/ui-feedback-star.png" alt="Mocktrics Evidence-Based Coaching and STAR Sample Answer" width="100%" />
      <br />
      <sub><strong>3. Evidence-Grounded Feedback &amp; STAR Coaching (<code>UC-05</code>, <code>UC-06</code>, <code>UC-08</code>)</strong> — Code explanation verdicts, verbatim transcript quote strengths, missing core/bonus rubric signals, and structured STAR sample answers.</sub>
    </td>
  </tr>
</table>

📂 **[View all 5 UI screenshots in `docs/assets/ui/` →](docs/assets/ui/)** *(includes 3-step CV/JD profiling breakdown and live adaptive interview chat)*

---

## Architecture & Subsystem Workflows

Detailed workflows below are exported directly from the unified presentation diagrams in [`docs/`](docs/). Browse all static PNG exports in **[`docs/assets/diagrams/`](docs/assets/diagrams/)**.

<details open>
  <summary><strong>UC-03 · Adaptive Interview Agent (6-Node Bounded LangGraph Loop)</strong> — <em><a href="docs/interview_agent_diagram.html">interactive HTML</a></em></summary>
  <br />
  <table>
    <tr>
      <td align="center">
        <img src="docs/assets/diagrams/uc03-interview-agent.png" alt="UC-03 Adaptive Interview Agent Workflow" width="100%" />
        <br />
        <sub>Local injection guard, <code>&lt;candidate_response&gt;</code> isolation, permission-checked <code>search_cv_jd</code> &amp; <code>submit_decision</code> tools (≤4 steps), two-tier fallback, and optimistic-locked SQLite checkpoints.</sub>
      </td>
    </tr>
  </table>
</details>

<details>
  <summary><strong>UC-01 · Privacy-First CV &amp; JD Profiling (Parallel LangGraph + Local Regex PII)</strong> — <em><a href="docs/cv_jd_analyzer_diagram.html">interactive HTML</a></em></summary>
  <br />
  <table>
    <tr>
      <td align="center">
        <img src="docs/assets/diagrams/uc01-cv-jd-analyzer.png" alt="UC-01 CV and JD Profiling Workflow" width="100%" />
        <br />
        <sub>Asymmetric 2-column PDF/DOCX extraction, 100% local regex PII redaction, 30-min staged SQLite editor, parallel JD/CV evidence extraction, and deterministic gap synthesis.</sub>
      </td>
    </tr>
  </table>
</details>

<details>
  <summary><strong>UC-02 · Hybrid RAG Interview Planner &amp; Safe 1–1 JD Contextualization</strong> — <em><a href="docs/interview_planner_diagram.html">interactive HTML</a></em></summary>
  <br />
  <table>
    <tr>
      <td align="center">
        <img src="docs/assets/diagrams/uc02-interview-planner.png" alt="UC-02 Hybrid Interview Planner Workflow" width="100%" />
        <br />
        <sub><code>pgvector</code> cosine (0.85) + Okapi BM25 (0.15) W-RRF retrieval, gap-weighted time allocation, bounded 1–1 JD rewrite with local guardrails &amp; self-correction, and 0-LLM deterministic fallback.</sub>
      </td>
    </tr>
  </table>
</details>

<details>
  <summary><strong>UC-04 · Two-Phase Sandboxed Coding Assessment (7-Layer Docker Isolation)</strong> — <em><a href="docs/coding_assessment_diagram.html">interactive HTML</a></em></summary>
  <br />
  <table>
    <tr>
      <td align="center">
        <img src="docs/assets/diagrams/uc04-coding-assessment.png" alt="UC-04 Sandboxed Coding Assessment Workflow" width="100%" />
        <br />
        <sub>Live public tests + 3 adaptive line-grounded explanation questions during the session; audited 30 hidden tests + <code>SKILL.md</code> code review after session end with host-side verdict comparison.</sub>
      </td>
    </tr>
  </table>
</details>

<details>
  <summary><strong>UC-05 · Evidence-Based Single Grader (Verbatim Quotes + Local v1.0 Scoring)</strong> — <em><a href="docs/single_grader_diagram.html">interactive HTML</a></em></summary>
  <br />
  <table>
    <tr>
      <td align="center">
        <img src="docs/assets/diagrams/uc05-single-grader.png" alt="UC-05 Evidence-Based Single Grader Workflow" width="100%" />
        <br />
        <sub>Audited private key/rubric fetch, 100% verbatim transcript quote verification (≤1 repair), and deterministic local 1–5 scoring with <code>common_mistake_cap = 2</code> and <code>insufficient_evidence</code> handling.</sub>
      </td>
    </tr>
  </table>
</details>

<details>
  <summary><strong>UC-06 · Multi-Perspective Grading Council &amp; Deterministic Local Moderation</strong> — <em><a href="docs/grading_council_diagram.html">interactive HTML</a></em></summary>
  <br />
  <table>
    <tr>
      <td align="center">
        <img src="docs/assets/diagrams/uc06-grading-council.png" alt="UC-06 Grading Council Workflow" width="100%" />
        <br />
        <sub>Three isolated worker contexts (Technical, Behavioral, Critical), bounded 1-round justification when spread ≥ 2, median aggregation, and traceable human-review flagging.</sub>
      </td>
    </tr>
  </table>
</details>

<details>
  <summary><strong>UC-08 · Grounded STAR Coaching &amp; Adaptive Long-Term Candidate Memory</strong> — <em><a href="docs/coaching_memory_diagram.html">interactive HTML</a></em></summary>
  <br />
  <table>
    <tr>
      <td align="center">
        <img src="docs/assets/diagrams/uc08-coaching-memory.png" alt="UC-08 STAR Coaching and Long-Term Memory Workflow" width="100%" />
        <br />
        <sub>Per-answer strengths &amp; missing signals, STAR/technical sample answers with 0-LLM outline fallback, zero-PII SQLite memory (<code>score &lt; 4/5</code>), and automatic weak-area prioritization in subsequent plans.</sub>
      </td>
    </tr>
  </table>
</details>

### Storage & Isolation Boundaries

| Component | Responsibility | Isolation Mechanism |
| --- | --- | --- |
| **Accounts DB (`mocktrics_app`)** | Credentials, Argon2 hashes, HttpOnly sessions, failed-login lockouts | Dedicated PostgreSQL 17 instance (`55434`), numbered SQL migrations, runtime role isolated from owner |
| **Knowledge & RAG DB (`mocktrics`)** | Hybrid `pgvector` + BM25 search and atomic versioned bank editions | Separate `interview` (public) and `grading` (private) schemas (`55433`) with distinct read-only and editor roles |
| **Runtime Vault (`.runtime/`)** | Owner-scoped checkpoints (`interviews.sqlite3`), 30m CV staging, audit log, traces | Pre-execution audit logging in `audit.sqlite3` with SQLite triggers rejecting `UPDATE`/`DELETE`; metadata-only JSONL traces |
| **Coding Sandbox** | Public trial runs and post-session 30-case hidden evaluation | Disposable non-root containers (`--network=none`, `--read-only`, 1 CPU, 64 PIDs, 256 MiB RAM, 10s/test, host-side comparison) |

---

## Empirical Evaluation Results

Mocktrics includes reproducible offline and live evaluation harnesses under [`evals/`](evals/) covering privacy, retrieval, planning, agentic Q&A, sandbox isolation, and grading accuracy.

<p align="center">
  <img src="docs/assets/eval-benchmarks.png" alt="Mocktrics Empirical Evaluation Benchmarks Summary" width="100%" />
</p>

| Subsystem | Harness & Report | Headline Verified Metrics | Status |
| --- | --- | --- | :---: |
| **Foundation & Privacy** | [`evals/run.py`](evals/run.py) · [`evals/grading.py`](evals/grading.py) | **15/15** privacy, RBAC & trace checks · **0.000** offline fairness gap (name, gender, age, hometown) | **PASS** |
| **UC-01 · CV/JD Profiling** | [`evals/uc01/report.md`](evals/uc01/report.md) | **47/47 (100%)** regex PII redaction · Evidence **F1 = 0.931** (`P=0.871`, `R=1.000`) · **9/9** grounded quotes | **PASS** |
| **Phase 3 · Hybrid Retrieval** | [`evals/retrieval/report.md`](evals/retrieval/report.md) | Role+competency filtered: **100% Recall@5**, **0.943 MRR@5**, **0.958 nDCG@5** *(unfiltered 545 Qs: 96% / 0.882 / 0.902)* · **74.2 ms** DB+BM25 *(excl. ~1.9s CPU encode)* · 0 private leaks | **PASS** |
| **UC-02 · Planner & Rewrite** | [`evals/uc02/report.md`](evals/uc02/report.md) · [`evals/contextualize/report.md`](evals/contextualize/report.md) | **20/20** valid plans · **100%** gap coverage (30m) · **3/3** injection profiles blocked (0 LLM) · Live 1–1 JD alignment **4.80/5** (15/15 pass guardrail) · Rewrite **F1 = 0.929** (0 FP) | **PASS** |
| **UC-03 · Interview Agent** | [`evals/uc03/report.md`](evals/uc03/report.md) | E01 Decision **100%** (14/14) · E02 Select **83.3%** / Success **100%** (CV use 50% lex / 75% sem) · E03 Quality **4.38/5** · Multi-turn **9/10** PASS, **5/5** adversarial blocked *(1 verbose FP)* | **PASS / WARN** |
| **UC-04 · Docker Sandbox** | [`evals/uc04/report.md`](evals/uc04/report.md) | **30/30 (100%)** oracle vs. Docker parity (10×3) · **13/13 (100%)** malicious probes blocked · **0** hidden-test leaks · **6/6** E2E cases | **PASS** |
| **UC-05 · Single Grader** | [`evals/uc05/report.md`](evals/uc05/report.md) | **42/42** numeric grades · **MAE = 0.452** (≤ 0.75) · **92.9%** within ±1 · **229/229 (100%)** verbatim quotes · Gold QWK **0.908** | **PARTIAL (14/40)** |
| **UC-06 · Grading Council** | [`evals/uc06/report.md`](evals/uc06/report.md) | **14/14** 3-vote panels · **Council MAE = 0.429** (< Single `0.452`) · **13/14** within ±1 · **303/303 (100%)** verbatim quotes · **ICC(2,1) = 0.691** | **PARTIAL (14/40)** |

### Scope & Honest Limitations

- **Interview Agent Trade-offs (`UC-03`):** E02 showed `25%` unnecessary `search_cv_jd` calls when context already contained the answer; multi-turn simulation recorded `9/10` pass (`MT-01` over-probed a strong candidate, `MT-04` hit 1 regex false positive on long Vietnamese text, `6.7%` fallback). In E07, Lazy Compaction+Cache scored highest (`4.60/5`, P50 `3.04s`, est. **\$0.0187** vs. Full History **\$0.0239** assuming prefix caching—`provider_cached_reported=false`, **\$0.0277** uncached) but had a `P95 = 21.19s` synchronous compaction spike; Full History (`4.50/5`, P95 `13.30s`) remains the recommended default for 10–12 turn sessions.
- **Retrieval Latency & Ranking:** Pure `Vector + Filter` (`0.960 MRR@5`, `66.9 ms`) slightly edged `Hybrid + Filter` (`0.943 MRR@5`, `74.2 ms`) on the 50-query benchmark; hybrid is retained for lexical resilience on exact technical tokens. Local CPU Jina query encoding averages `~1.9 s/query`.
- **Grading Sample Size & Stability:** `UC-05` and `UC-06` live benchmarks currently cover `14` human-adjudicated answers (below the `40`-answer target); single-grader stability (`SD ≤ 0.5`) stands at `71.4%` (`10/14`), and live demographic fairness remains unmeasured beyond offline paired invariance (`0.000` gap).
- **Planned Eval Suites & Product Scope:** `UC-07` (pause/resume/retention) and `UC-08` (STAR coaching & long-term memory) are implemented and covered by unit, API, and UI tests, with formal quantitative eval suites planned next. Active routes serve **Candidate Practice** and **Administrator** workspaces across Backend & Frontend (Intern/Junior) in Vietnamese; legacy enterprise recruitment routes are disabled and unmounted.

---

## Technology Stack & Repository Structure

| Layer | Technologies |
| --- | --- |
| **Backend & Orchestration** | Python 3.12+, FastAPI, Pydantic v2, LangGraph, LangChain Core, Uvicorn, `httpx`, `psycopg` v3, `argon2-cffi`, PyMuPDF |
| **Retrieval & Local Privacy** | PostgreSQL 17, `pgvector` 0.8.7, PyTorch (CPU), `transformers` + `peft` (`jinaai/jina-embeddings-v5-text-nano`), Okapi BM25 W-RRF, deterministic local regex PII redaction |
| **Frontend & Presentation** | Next.js 16.5 (App Router), React 19, TypeScript 5.9, Tailwind CSS v4, Lucide Icons, Playwright E2E, Slidev |
| **Sandboxing & Tooling** | Disposable Docker (`python:3.12-slim-bookworm`, `node:22-bookworm-slim`), Docker Compose, `uv`, Ruff, Pytest, `gitleaks` CI |

```text
mocktrics/
├── src/mocktrics/          # Core Python package (`mocktrics:main` CLI)
│   ├── accounts/           # Argon2 auth, HttpOnly sessions, numbered PostgreSQL migrations
│   ├── api/                # FastAPI routers, origin/auth guards, HTTP schemas
│   ├── coaching/           # Per-answer STAR feedback & cross-session candidate memory (UC-08)
│   ├── coding/             # 7-layer Docker sandbox, adaptive explain questions, SKILL evaluator (UC-04)
│   ├── core/               # Regex PII redaction, ToolRunner RBAC, append-only SQLite audit, JSONL traces
│   ├── council/            # 3-perspective grading council & deterministic moderator (UC-06)
│   ├── grading/            # Audited key/rubric fetch, verbatim quote validation, v1.0 scorer (UC-05)
│   ├── integrations/       # OpenAI-compatible 9Router structured-output client
│   ├── interview/          # 6-node LangGraph engine, agent tools, UC-07 lifecycle & checkpoints
│   ├── knowledge/          # Public loader, offline validator, versioned PostgreSQL bank editions
│   ├── operations/         # Operational health metrics, issue triage, drill history
│   ├── profiling/          # Parallel LangGraph JD/CV workflows, 2-col PDF parser, document vault (UC-01)
│   ├── retrieval/          # Local Jina v5 Nano encoder, pgvector ingestion, hybrid W-RRF search
│   ├── planning.py         # Deterministic + gap-weighted interview planner (UC-02)
│   └── planner_llm.py      # Bounded LLM question selection & 1-to-1 JD contextualization
├── web/                    # Next.js 16 candidate & admin workspace + Playwright tests
├── data/knowledge/         # Curated Vietnamese corpus (`public/` and confidential `private/`)
├── evals/                  # Offline & live benchmark suites (`uc01`–`uc06`, `retrieval`, `contextualize`)
├── tests/                  # Pytest unit, API, profiling, retrieval, coding, grading & workflow suites
├── docs/                   # Architecture contracts, interactive HTML diagrams & README visual assets
├── skills/                 # Domain workflow contracts (CV analysis, coding assessment, grading, feedback)
├── slides/                 # Slidev technical presentation synced with docs/*.html diagrams
└── compose*.yaml           # Local PostgreSQL (`accounts`, `rag`) & containerized full-stack deployment
```

---

## Getting Started

### Prerequisites

- **Python 3.12+** and **[uv](https://docs.astral.sh/uv/)**
- **Node.js 22 or 24** and `npm`
- **Docker & Docker Compose** *(for PostgreSQL/pgvector, full-stack containers, or coding sandboxes)*

### 1. Offline Verification (No Credentials or Docker Required)

Validate the curated 545-question corpus, run offline privacy/RBAC and fairness evaluations, lint, and execute the unit/API test suite:

```sh
uv sync --locked
uv run mocktrics validate-knowledge
uv run python -m evals.run
uv run python -m evals.grading
uv run ruff check .
uv run pytest
```

### 2. Local Full-Stack Setup (Host API + Next.js Web)

1. Copy [`.env.example`](.env.example) to `.env` and set distinct random passwords for all PostgreSQL roles (`RAG_*` and `APP_*`), `APP_WEB_ORIGIN=http://localhost:3000`, and your 9Router / OpenAI-compatible credentials (`OPENAI_BASE_URL`, `OPENAI_API_KEY`, `FLIGHT_MODEL`).
2. Install RAG dependencies and download the pinned Jina embedding snapshot *(PII redaction uses local deterministic regex and requires no external NER model download)*:

```sh
uv sync --locked --extra rag
uv run --extra rag hf download jinaai/jina-embeddings-v5-text-nano --revision 8a7f00aac812071b69403df470f1038ec85f8925
```

3. *(Optional, for UC-04 coding assessments)* Preload the sandbox runtime images so evaluation never pulls from the network:

```sh
docker pull python:3.12-slim-bookworm
docker pull node:22-bookworm-slim
```

4. Start PostgreSQL, run migrations, index the corpus, seed versioned bank editions, and launch FastAPI:

```sh
docker compose up -d --wait accounts rag
uv run --extra rag python -m mocktrics.accounts.setup
uv run --extra rag mocktrics index-knowledge
uv run --extra rag python -m mocktrics.knowledge.setup_editions
uv run --extra rag uvicorn mocktrics.api.app:app --host 127.0.0.1 --port 8001 --no-access-log
```

> **Initial Admin Bootstrap:** First-time setup writes the initial admin email and password to `.runtime/admin.txt`. Rotate the password via the account menu and delete `.runtime/admin.txt` immediately.

5. In a second terminal, build and start the Next.js frontend:

```sh
npm --prefix web ci
npm --prefix web run build
npm --prefix web run start -- --hostname 127.0.0.1 --port 3000
```

Open `http://localhost:3000/register` (candidate sign-up) or `http://localhost:3000/sign-in`, and verify API health at `http://127.0.0.1:8001/api/health`. For containerized full-stack deployment (`compose.web.yaml`), see [`docs/workspace.md`](docs/workspace.md).

### CLI & Test Commands

| Command | Purpose |
| --- | --- |
| `uv run mocktrics validate-knowledge [root]` | Offline consistency check across all 545 questions, 19 rubrics, and 10 coding tasks |
| `uv run --extra rag mocktrics index-knowledge [root]` | Transactional refresh of PostgreSQL `pgvector` collections |
| `uv run --extra rag mocktrics search "<query>" --role backend --difficulty medium` | Hybrid semantic + BM25 search on the public catalog |
| `uv run mocktrics purge-interviews` | Delete expired interview checkpoints past the 90-day retention window |
| `npm --prefix web run typecheck && npm --prefix web run build` | Frontend TypeScript & Next.js production build verification |
| `uv run --extra rag pytest` *(with `MOCKTRICS_TEST_*=1` opt-ins)* | Isolated PostgreSQL schema, `pgvector`, Docker sandbox, and browser E2E checks |

---

## Security, Privacy & Data Boundaries

- **Confidential Knowledge Assets:** `data/knowledge/private/` stores private grading keys, v1.0 rubrics, 300 hidden coding tests, and reference solutions. Keep repository access restricted, never serve it statically, and mount only `data/knowledge/public/` in untrusted interviewer runtimes.
- **Secrets & CI Scanning:** Never commit `.env`, `.runtime/`, private eval runs (`evals/data/gold_answers/`), or bootstrap credentials. [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs `gitleaks`, Ruff, offline evals, isolated PostgreSQL tests, and Next.js builds on every push/PR.
- **PII Redaction:** Deterministic local regex rules (`src/mocktrics/core/privacy.py` & `src/mocktrics/profiling/privacy.py`) redact CVs and oral replies before external LLM calls, with an interactive Step 2 redaction editor for manual review. Job descriptions are sent without PII masking.
- **Sandbox Hardening:** Coding execution requires Docker daemon access and should run on an isolated worker host; never mount the Docker socket into an internet-facing API container.
- **Corpus Attribution:** Upstream framework and bibliography references (`GDS-DDAT`, `O*NET`, community banks) and licensing notes are documented in [`data/knowledge/SOURCES.md`](data/knowledge/SOURCES.md).

---

## Documentation

| Document | Scope |
| --- | --- |
| [`docs/architecture.md`](docs/architecture.md) | System boundaries, module map, dependency rules, and UC-02 planning contract |
| [`docs/workspace.md`](docs/workspace.md) | Local & Docker Compose setup, session security, and verification commands |
| [`docs/practice.md`](docs/practice.md) | Candidate practice lifecycle, long-term memory, and admin edition publishing |
| [`docs/retrieval.md`](docs/retrieval.md) | PostgreSQL `pgvector`, Jina snapshot setup, and Okapi BM25 W-RRF ranking |
| [`docs/profiling.md`](docs/profiling.md) | `UC-01` parallel LangGraph JD/CV analysis, regex PII redaction, and document vault |
| [`docs/interview.md`](docs/interview.md) | `UC-03` 6-node LangGraph oral interview engine and `UC-07` session controls |
| [`docs/coding.md`](docs/coding.md) | `UC-04` Docker sandbox isolation, hidden-test boundaries, and `SKILL.md` evaluation |
| [`docs/grading.md`](docs/grading.md) & [`docs/council.md`](docs/council.md) | `UC-05` evidence-based scoring & `UC-06` 3-perspective grading council |
| [`docs/delivery.md`](docs/delivery.md) & [`docs/roadmap.md`](docs/roadmap.md) | Integration benchmarks, release gates, and `UC-01`–`UC-08` milestone status |
| [`AGENTS.md`](AGENTS.md) & [`docs/codex.md`](docs/codex.md) | Contributor standards, engineering rules, and task workflows |
