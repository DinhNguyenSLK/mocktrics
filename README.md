# Mocktrics

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.165%2B-009688?logo=fastapi&logoColor=white)](src/mocktrics/api/app.py)
[![Next.js 16](https://img.shields.io/badge/Next.js-16.5-000000?logo=nextdotjs&logoColor=white)](web/package.json)
[![PostgreSQL 17 + pgvector](https://img.shields.io/badge/PostgreSQL_17-pgvector-4169E1?logo=postgresql&logoColor=white)](compose.yaml)
[![LangGraph](https://img.shields.io/badge/LangGraph-Orchestration-1C3C3C)](src/mocktrics/interview/engine.py)
[![uv](https://img.shields.io/badge/Package_Manager-uv-DE5FE9)](pyproject.toml)

A self-hosted Vietnamese technical interview practice platform for **Backend** and **Frontend** candidates at **Intern** and **Junior** levels. Mocktrics combines local privacy-preserving JD/CV profiling, hybrid `pgvector` retrieval, LangGraph-orchestrated oral interviews, isolated Docker coding sandboxes, and evidence-grounded single-grader or multi-perspective council evaluations.

[Overview](#overview) · [Key Capabilities](#key-capabilities) · [Architecture](#architecture) · [Quick Start](#getting-started) · [CLI & Verification](#cli-reference-and-verification) · [Security & Privacy](#security-privacy-and-data-boundaries) · [Documentation](#documentation)

---

## Overview

Mocktrics is engineered around strict separation between **public interview content** and **confidential grading assets**. Candidates register and run timed mock interviews tailored to their target role, level, or personal JD/CV, while administrators manage candidate accounts, versioned question/rubric editions, coding tasks, and agent policies.

> **Product scope note:** The active application serves the **Candidate Practice** and **Administrator** workspaces. Legacy enterprise recruitment endpoints (`UC-08`) are unmounted in the active API while historical schema rows and documentation remain preserved for reference.

### Curated Knowledge Corpus

The built-in Vietnamese corpus (`data/knowledge/`) is validated offline via `mocktrics validate-knowledge`:

| Role | Intern Questions | Junior Questions | Coding Tasks | Private Grading Keys |
| --- | ---: | ---: | ---: | ---: |
| **Backend** | 75 | 74 | 3 | 149 |
| **Frontend** | 27 | 27 | 2 | 54 |
| **Total** | **102** | **101** | **5** | **203** |

Across both roles, the corpus defines **19 competencies** (v1.3 frameworks) paired with **19 v1.0 grading rubrics** isolated from public retrieval. *Note: Practice sessions pool questions by role and difficulty (`easy`, `medium`, `hard`), while profile expectations retain Intern/Junior level distinctions and coding tasks are grouped by difficulty.*

---

## Key Capabilities

### Candidate Workspace

- **Personalized & Manual Interview Practice (`/practice`):** Configure role, level, duration, interview round (`full_loop`, `hr_behavioral`, `technical_qa`, `live_coding`), target competencies, and optional coding budget with a live plan preview and explicit consent gate.
- **JD & CV Profiling & Document Vault (`/profiles`):** Upload and manage PDF/TXT job descriptions and PDF/DOCX resumes in an owner-scoped vault with an in-browser PDF/text document viewer. Local CPU NER (`Horizon-Labs/pii-redactor-small`) redacts CV PII before extracting an evidence-grounded `CompetencyProfile`.
- **Adaptive Oral Interviews (`UC-03` & `UC-07`):** LangGraph state-machine engine with prompt-injection guards, bounded context-aware follow-ups, server-enforced section/session timers, pause/resume/end/delete session controls, and versioned SQLite checkpoints.
- **Isolated Coding Assessment (`UC-04`) & Quick Practice (`/coding`, `/quick-practice`):** Practice targeted mini-sessions without exposing the raw question bank, and execute Python or JavaScript solutions against public test cases before final submission against hidden tests and follow-up code explanation prompts.
- **Evidence-Based Grading, Council Review & Coaching (`UC-05` & `UC-06`):** Request single-grader or 3-perspective grading council evaluation (Technical, Behavioral, Critical) with verbatim transcript quote verification, deterministic local rubric scoring, structured STAR feedback, long-term competency memory, and a progress dashboard (`/dashboard`, `/history`).

### Administrator Workspace

- **Versioned Knowledge Bank Publishing (`/questions`, `/rubrics`):** Edit public questions, private scoring keys, and rubrics with optimistic concurrency control; every save atomically publishes a complete revision while preserving older editions for historical sessions.
- **Coding Task Configuration (`/coding`):** Adjust task difficulty, time budgets, public/hidden tests, and verify reference solutions inside the sandbox.
- **Account Management (`/admin/candidates`):** Search, rename, and lock/unlock candidate accounts with immediate session revocation.
- **Interview Agent & Role Policies (`/admin/agent`):** Configure Intern/Junior difficulty distributions, follow-up/hint budgets, and enabled profile roles and keywords.
- **Operations & Monitoring (`/admin/operations`):** Inspect operational health metrics and triage candidate issue reports.

---

## Architecture

```mermaid
flowchart TB
    Browser["Browser Client (Candidate & Admin UI)"]

    subgraph WebTier["Frontend Tier"]
        NextJS["Next.js 16 App (web/) · Port 3000 · Same-Origin /api Proxy"]
    end

    subgraph ApiTier["Backend Tier · FastAPI (src/mocktrics/api/, Port 8001)"]
        Boundary["Auth, Origin & Payload Boundary (Argon2 + HttpOnly Sessions)"]
        Orchestration["Interview & Profiling Services (Planner · LangGraph · Grading & Council)"]
        LocalML["Local CPU Models (Jina v5 Nano Embeddings · PII Redactor NER)"]
        Tools["Audited ToolRunner (Role-Scoped Access Control)"]
    end

    subgraph DataTier["Storage & Isolation Layer"]
        AccountsDB[("PostgreSQL 17 · mocktrics_app (Port 55434)")]
        RagDB[("PostgreSQL 17 + pgvector · mocktrics (Port 55433, interview & grading schemas)")]
        RuntimeFS[("Runtime Store (.runtime/) · SQLite Checkpoints, Audit & JSONL Traces")]
    end

    subgraph ExternalTier["External Model & Isolated Execution"]
        Router["9Router / OpenAI-Compatible API (Structured JSON Output)"]
        Sandbox["Disposable Docker Sandbox (Python 3.12 / Node 22 · No Network · Read-Only)"]
    end

    Browser --> NextJS
    NextJS --> Boundary
    Boundary --> Orchestration
    Boundary --> AccountsDB
    Orchestration --> LocalML
    Orchestration --> Tools
    Orchestration --> RuntimeFS
    Orchestration --> Router
    Tools --> RagDB
    Tools --> RuntimeFS
    Tools --> Sandbox
```

### Trust & Storage Boundaries

| Component | Responsibility | Isolation Mechanism |
| --- | --- | --- |
| **Accounts DB (`mocktrics_app`)** | User credentials, Argon2 hashes, sessions, lockouts | Separate PostgreSQL instance, numbered SQL migrations, runtime role isolated from owner |
| **Knowledge & RAG DB (`mocktrics`)** | Hybrid `pgvector` + keyword search and versioned editions | Distinct `interview` (public) and `grading` (private) schemas with separate read-only and editor roles |
| **Runtime Store (`.runtime/`)** | Owner-scoped checkpoints, profile vault, policies, audit log, traces | Append-only SQLite audit triggers (`audit.sqlite3`), metadata-only JSONL traces (no prompts/secrets) |
| **Coding Sandbox** | Candidate code execution for public and hidden tests | Disposable non-root containers (`--network=none`, read-only rootfs, 1 CPU, 64 PIDs, 256 MiB RAM, host-side result checking) |

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Backend & API** | Python 3.12+, FastAPI, Pydantic v2, Uvicorn, `httpx`, `psycopg` v3, `argon2-cffi`, PyMuPDF |
| **AI, Orchestration & NLP** | LangGraph, LangChain Core, OpenAI-compatible 9Router client, PyTorch (CPU), Hugging Face `transformers` + `peft` (`jinaai/jina-embeddings-v5-text-nano`, `Horizon-Labs/pii-redactor-small`) |
| **Frontend** | Next.js 16.5 (App Router), React 19, TypeScript 5.9, Tailwind CSS v4, Lucide Icons |
| **Databases** | PostgreSQL 17, `pgvector` 0.8.7, SQLite 3 (versioned checkpoints & append-only audit log) |
| **Containers & Tooling** | Docker Compose, `uv` package/lock manager, Ruff, Pytest, Playwright |

---

## Repository Structure

```text
mocktrics/
├── src/mocktrics/           # Core Python application package
│   ├── accounts/            # Argon2 auth, sessions, PostgreSQL SQL migrations
│   ├── api/                 # FastAPI routers, origin/auth guards, HTTP schemas
│   ├── coaching/            # Grounded STAR feedback and candidate long-term memory
│   ├── coding/              # Docker sandbox runner, hidden-test grading, task settings
│   ├── core/                # Privacy redaction, ToolRunner RBAC, SQLite audit, JSONL traces
│   ├── council/             # 3-perspective grading council and deterministic moderator
│   ├── grading/             # Evidence extraction, quote verification, local rubric scoring
│   ├── integrations/        # 9Router structured-output LLM client
│   ├── interview/           # LangGraph state machine, checkpoints, lifecycle & agent policy
│   ├── knowledge/           # Corpus loader, offline validator, versioned PostgreSQL editions
│   ├── operations/          # Operational metrics, issue reports, coding drill history
│   ├── profiling/           # UC-01 JD/CV parsing, local NER, role policy, document vault
│   ├── retrieval/           # Jina encoder, pgvector ingestion, hybrid RRF search
│   ├── cli.py               # `mocktrics` CLI entry point
│   ├── config.py            # Typed Pydantic settings
│   └── planning.py          # Time-bounded competency interview planner
├── web/                     # Next.js 16 frontend application & Playwright E2E tests
├── data/knowledge/          # Curated Vietnamese corpus (`public/` and confidential `private/`)
├── evals/                   # Offline privacy/permission, grading parity, retrieval & council evals
├── tests/                   # Pytest unit, API, retrieval, profiling, coding & workflow tests
├── docs/                    # Detailed architecture, phase contracts, workspace & delivery guides
├── skills/                  # Domain workflow contracts (CV analysis, coding, grading, feedback)
├── docker/                  # Multi-stage API Dockerfile
├── compose.yaml             # Local PostgreSQL (`accounts` and `rag`) services
└── compose.web.yaml         # Full-stack containerized deployment overlay
```

---

## Getting Started

### Prerequisites

- **Python 3.12+** and **[uv](https://docs.astral.sh/uv/)**
- **Node.js 22 or 24** and `npm` (for the web frontend)
- **Docker & Docker Compose** (for PostgreSQL/pgvector, full-container deployment, or coding sandboxes)

### 1. Offline Quick Start (No Credentials or Docker Required)

Verify the installation, knowledge corpus integrity, offline evaluations, linter, and unit tests from the repository root:

```sh
uv sync --locked
uv run mocktrics validate-knowledge
uv run python -m evals.run
uv run python -m evals.grading
uv run ruff check .
uv run pytest
```

### 2. Environment & Local Model Setup

1. Copy [`.env.example`](.env.example) to `.env` and populate distinct random passwords for all PostgreSQL roles (`RAG_OWNER_PASSWORD`, `RAG_PUBLIC_PASSWORD`, `RAG_GRADING_PASSWORD`, `RAG_EDITOR_PASSWORD`, `APP_OWNER_PASSWORD`, `APP_PASSWORD`).
2. Set `APP_WEB_ORIGIN=http://localhost:3000` (exact browser origin, no trailing slash).
3. For model-backed profiling, follow-ups, grading, and coaching, configure `OPENAI_BASE_URL`, `OPENAI_API_KEY`, and `FLIGHT_MODEL` (optional token pricing enables USD trace estimates).
4. Install RAG/NLP dependencies and download the pinned local Hugging Face model snapshots:

```sh
uv sync --locked --extra rag
uv run --extra rag hf download jinaai/jina-embeddings-v5-text-nano --revision 8a7f00aac812071b69403df470f1038ec85f8925
uv run --extra rag hf download Horizon-Labs/pii-redactor-small
```

5. *(Optional, for coding assessments)* Preload the sandbox runtime images so the runner never pulls during evaluation:

```sh
docker pull python:3.12-slim-bookworm
docker pull node:22-bookworm-slim
```

### 3. Local Development Launch (Host API + Next.js Web)

Start PostgreSQL databases, run migrations, index the knowledge corpus, seed bank editions, and launch FastAPI:

```sh
docker compose up -d --wait accounts rag
uv run --extra rag python -m mocktrics.accounts.setup
uv run --extra rag mocktrics index-knowledge
uv run --extra rag python -m mocktrics.knowledge.setup_editions
uv run --extra rag uvicorn mocktrics.api.app:app --host 127.0.0.1 --port 8001 --no-access-log
```

> **Initial Admin Bootstrap:** On first setup, `mocktrics.accounts.setup` writes the initial administrator email and password to `.runtime/admin.txt`. Store them in a password manager, rotate the password from the account menu, and remove `.runtime/admin.txt`.

In a second terminal, build and start the Next.js frontend:

```sh
npm --prefix web ci
npm --prefix web run build
npm --prefix web run start -- --hostname 127.0.0.1 --port 3000
```

Open `http://localhost:3000/register` (candidate sign-up) or `http://localhost:3000/sign-in` (existing accounts), and check API health at `http://127.0.0.1:8001/api/health`.

### 4. Containerized Deployment (Docker Compose)

Stop local processes on ports `3000` and `8001`, prepare the host retrieval index and Hugging Face caches, and export `JINA_CACHE` and `NER_CACHE` (absolute paths to the cached model directories). See [`docs/workspace.md`](docs/workspace.md) for container-side `DOCKER_*` model and grading opt-ins.

```sh
docker compose -f compose.yaml -f compose.web.yaml config --quiet
docker compose -f compose.yaml -f compose.web.yaml up -d --build
```

---

## CLI Reference and Verification

### CLI Commands

| Command | Description | Requires Live API / DB |
| --- | --- | --- |
| `uv run mocktrics validate-knowledge [root]` | Validate public and private knowledge links offline | No |
| `uv run --extra rag mocktrics index-knowledge [root]` | Refresh PostgreSQL `pgvector` collections in one transaction | Local Postgres + Jina cache |
| `uv run --extra rag mocktrics search "<query>" --role backend --difficulty medium` | Run hybrid semantic + keyword search on public corpus | Local Postgres + Jina cache |
| `uv run mocktrics purge-interviews` | Delete expired interview checkpoints past retention (90 days) | Local SQLite runtime |
| `uv run mocktrics check-model` | Send one synthetic JSON check to 9Router *(billable)* | Yes (9Router) |

### Test & Evaluation Suite

| Check | Command | Scope |
| --- | --- | --- |
| **Linting** | `uv run ruff check .` | Python static analysis and formatting rules |
| **Unit & API tests (offline)** | `uv run pytest` | Core privacy, permissions, profiling, planning, interview, grading, council, portals |
| **Integration tests (opt-in)** | Set `MOCKTRICS_TEST_ACCOUNTS=1`, `MOCKTRICS_TEST_POSTGRES=1`, `MOCKTRICS_TEST_DOCKER=1`, or `MOCKTRICS_TEST_BROWSER=1` before `uv run --extra rag pytest` | Isolated PostgreSQL schemas, `pgvector`, Docker sandbox, browser E2E |
| **Frontend checks** | `npm --prefix web run typecheck && npm --prefix web run build` | TypeScript compilation and Next.js production build |
| **Playwright E2E** | `npm --prefix web test` | End-to-end browser flows against running API & web server |
| **Offline foundation evals** | `uv run python -m evals.run` | Role/level guards, PII redaction, tool access control, clean traces |
| **Grading parity evals** | `uv run python -m evals.grading` | Paired demographic invariance checks (name, gender, age, hometown) |
| **Retrieval smoke evals** | `uv run --extra rag python -m evals.retrieval` | Hit rate & MRR@5 on local `pgvector` index |
| **Council & capacity evals** | `uv run python -m evals.council <reports.jsonl>` / `uv run python -m evals.overview --page-size 25` | Inter-rater agreement (`ICC(2,1)`), MAE, pagination latency |

---

## Security, Privacy, and Data Boundaries

- **Confidential Knowledge Assets:** `data/knowledge/private/` contains curated grading keys, rubrics, hidden coding tests, and reference solutions. Keep repository access **restricted (private)**, never expose the repository as a static site, and mount only `data/knowledge/public/` in untrusted interviewer processes.
- **Credentials & Secrets:** Never commit `.env`, `.runtime/`, or bootstrap credentials. CI runs `gitleaks` on every push and pull request targeting `main` (see [`.github/workflows/ci.yml`](.github/workflows/ci.yml)).
- **PII Handling:** Local regex + CPU NER (`Horizon-Labs/pii-redactor-small`) masks CVs and oral answers before external LLM calls. Job descriptions are sent to 9Router without PII masking. Automated redaction is defense-in-depth and may miss edge cases—use synthetic data during development.
- **Sandbox Isolation:** Coding execution requires Docker daemon access and should run on an isolated worker host. Never mount the Docker socket into an internet-facing web API container.
- **Data Attribution & License:** See [`data/knowledge/SOURCES.md`](data/knowledge/SOURCES.md) for upstream corpus attributions (`GDS-DDAT`, `O*NET`, community question banks). No blanket redistribution license is asserted for the curated knowledge collection.

---

## Documentation

| Document | Topic |
| --- | --- |
| [`docs/architecture.md`](docs/architecture.md) | System boundaries, phase implementation state, storage layout, dependency rules |
| [`docs/workspace.md`](docs/workspace.md) | Local and Docker Compose deployment, session security, verification commands |
| [`docs/practice.md`](docs/practice.md) | Candidate practice flows, admin edition publishing, backup operations |
| [`docs/retrieval.md`](docs/retrieval.md) | PostgreSQL `pgvector` setup, Jina snapshot provisioning, hybrid RRF search |
| [`docs/profiling.md`](docs/profiling.md) | `UC-01` JD/CV analysis contract, PII redaction, document vault API |
| [`docs/interview.md`](docs/interview.md) | `UC-03` oral interview engine and `UC-07` session lifecycle controls |
| [`docs/coding.md`](docs/coding.md) | `UC-04` Docker sandbox limits, hidden-test isolation, owner API |
| [`docs/grading.md`](docs/grading.md) | `UC-05` evidence-grounded rubric grading contract and validation |
| [`docs/council.md`](docs/council.md) | `UC-06` multi-perspective grading council, moderation rules, agreement metrics |
| [`docs/delivery.md`](docs/delivery.md) | Phase 12 integration checks, capacity benchmarks, live eval protocol, release gates |
| [`docs/roadmap.md`](docs/roadmap.md) | Milestone history (`UC-01`–`UC-08`) and corpus scope |
| [`data/knowledge/SOURCES.md`](data/knowledge/SOURCES.md) | Knowledge corpus provenance, attribution, and redistribution notes |
| [`AGENTS.md`](AGENTS.md) & [`docs/codex.md`](docs/codex.md) | Contributor guidelines, engineering rules, and Codex workflows |
