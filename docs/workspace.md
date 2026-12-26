# Practice workspace

Candidates register and practice. Admins manage candidate accounts, the versioned question bank and grading rubrics. Practice and history are candidate-only. See [practice and administration](practice.md). Recruiter logins and recruitment endpoints are disabled. Existing recruitment rows remain in PostgreSQL.

## Local launch

Use Node 22 or 24, Python 3.12, uv and Docker Compose. Configure [.env](../.env.example) locally with separate random passwords including RAG_EDITOR_PASSWORD. Preserve existing credentials when reusing volumes. Set APP_WEB_ORIGIN to the exact browser origin without a trailing slash. After starting PostgreSQL, follow [retrieval setup](retrieval.md) to populate both indexes before running setup_editions. Prepare [privacy resources](profiling.md) and [coding images](coding.md) for those features.

```sh
docker compose up -d --wait accounts rag
uv sync --locked --extra rag
uv run --extra rag python -m mocktrics.accounts.setup
# On first install, complete retrieval setup and indexing before seeding editions.
uv run --extra rag python -m mocktrics.knowledge.setup_editions
uv run --extra rag uvicorn mocktrics.api.app:app --host 127.0.0.1 --port 8001 --no-access-log
```

On first setup, the migration command creates the initial administrator and writes two lines to `.runtime/admin.txt` (email, password). Restrict access to that file. Move the credentials to a password manager, change the password from the account menu and remove the bootstrap file after rotation. Running setup again preserves existing accounts. The setup role applies pending [SQL migrations](../src/mocktrics/accounts/migrations/) in order. Add migrations as new numbered files.

In a second terminal, run the production frontend.

```sh
npm --prefix web ci
npm --prefix web run build
npm --prefix web run start -- --hostname 127.0.0.1 --port 3000
```

Open [the sign-in page](http://localhost:3000/sign-in). The browser uses the same origin for the UI and `/api`. Set `API_ORIGIN` before building if the API address changes. Check [API readiness](http://127.0.0.1:8001/api/health) separately.

The keyword filters use the authenticated public catalog. Semantic mode requires a position, the [local Jina snapshot and index](retrieval.md), and an available CPU. The first query loads weights. Search returns at most ten ranked IDs in the UI. A worker handles one semantic request at a time. Refresh the index and restart the API after replacing knowledge files.

## Container alternative

Stop host processes on ports 3000 and 8001 before starting the containers. Prepare the [retrieval index](retrieval.md) and [privacy model](profiling.md) on the host. Create `.runtime` with restricted access and allow the migration container (UID 10001) to write there on first setup.

Set `JINA_CACHE` and `NER_CACHE` to absolute paths to the complete model directories. Keep the Hugging Face cache structure, including snapshots, refs and any referenced blobs. The API mounts both directories read-only and loads models offline. For a standard Windows cache, set these variables in the PowerShell session running Compose.

```powershell
$hub = "$HOME/.cache/huggingface/hub"
$env:JINA_CACHE = "$hub/models--jinaai--jina-embeddings-v5-text-nano"
$env:NER_CACHE = "$hub/models--Horizon-Labs--pii-redactor-small"
```

By default the API receives the application runtime login and the public RAG reader. Model and grading credentials configured for host commands stay outside the container. To enable model processing, set `DOCKER_OPENAI_BASE_URL` to a trusted HTTPS endpoint reachable from the container, plus `DOCKER_OPENAI_API_KEY` and `DOCKER_FLIGHT_MODEL`. Container localhost points to the container itself. Live calls may incur costs. Configure both token rates in [the example settings](../.env.example) for cost estimates.

For grading and admin bank access, set DOCKER_RAG_GRADING_PASSWORD to the grading reader password. For publishing, set DOCKER_RAG_EDITOR_PASSWORD to the editor password. Run setup_editions on the host first. Keep owner passwords out of API settings. The web container needs no database or model credentials.

```sh
docker compose -f compose.yaml -f compose.web.yaml config --quiet
docker compose -f compose.yaml -f compose.web.yaml up -d --build
```

The migration service exits on success. Compose waits for [API readiness](http://127.0.0.1:8001/api/ready) before starting the web container. Readiness checks the application schema and writable runtime. Verify model, retrieval and grading availability separately. Avoid printing resolved Compose settings containing credentials.

The API uses the dedicated `api_runtime` volume at `/var/lib/mocktrics` for interview snapshots, local audits and traces. Only the migration service mounts the host bootstrap directory. Host interviews do not transfer automatically. Back up both PostgreSQL volumes and the API runtime consistently before upgrades. This configuration targets one API instance with local SQLite files. External hosting requires a trusted HTTPS origin, a TLS reverse proxy, restricted secrets, backups and deployment-specific monitoring.

## Session behavior

The application stores Argon2 password hashes and hashes of random session tokens. The HttpOnly cookie lasts eight hours by default. HTTPS origins enable Secure cookies. Mutation requests must have the configured Origin. The server reads identity and permissions from PostgreSQL. Five consecutive failed logins in a fifteen-minute window block further attempts for that email until expiry. Passwords require 12 to 128 characters. Password changes, resets and account locks revoke sessions. Stale account edits receive HTTP 409.

## Verification

Run from the repository root using PowerShell. The database tests create and drop an isolated test schema. Browser tests require local Chrome, the running web and API, a working index and the local bootstrap file. After rotation set `MOCKTRICS_TEST_PASSWORD` for the browser process without committing it.

```powershell
$env:MOCKTRICS_TEST_ACCOUNTS = "1"
$env:MOCKTRICS_TEST_POSTGRES = "1"
uv run --extra rag pytest
npm --prefix web run typecheck
npm --prefix web test
```

Account lifecycle tests run against an isolated database schema. See [delivery checks](delivery.md) for browser integration prerequisites.
