# Staff workspace

The Vietnamese workspace serves two roles. Admin and Recruiter can view real question counts, search the public bank, read follow-ups, change their own passwords and sign out. Only Admin can create, rename, lock, unlock and reset Recruiter accounts. No sample staff or candidate records are created.

## Local launch

Use Node 22 or 24, Python 3.12, uv and Docker Compose. From the repository root, configure the missing values in a local `.env` using [the example](../.env.example). Generate separate random passwords for each database login. Preserve existing credentials when reusing volumes. Set `APP_WEB_ORIGIN` to the exact browser origin without a trailing slash.

```sh
docker compose up -d --wait accounts rag
uv sync --locked --extra rag
uv run --extra rag python -m mocktrics.accounts.setup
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

The keyword filters use the authenticated public catalog. Semantic mode requires a position and level, the [local Jina snapshot and index](retrieval.md), and an available CPU. The first query loads weights. Search returns at most ten ranked IDs in the UI. A worker handles one semantic request at a time. Refresh the index and restart the API after replacing knowledge files.

## Container alternative

Use this instead of the host processes on ports 3000 and 8001. Prepare the index on the host first. Set `JINA_CACHE` to the absolute directory containing the pinned model's `snapshots` folder. Create `.runtime` with restricted access and allow the migration container (UID 10001) to write there on first setup.

```sh
docker compose -f compose.yaml -f compose.web.yaml config --quiet
docker compose -f compose.yaml -f compose.web.yaml up -d --build
```

The migration service exits on success. The API uses the application runtime login and the public RAG reader. Its build context excludes private knowledge and local secrets. The web image receives neither database password. Both PostgreSQL services persist data across restarts. Back up the account database before upgrading. This setup binds ports to loopback only. External hosting requires a trusted HTTPS origin, a TLS reverse proxy, restricted secrets, backups and deployment-specific monitoring.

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

The browser suite does not submit a real Recruiter creation request. Account lifecycle tests run against the isolated database schema.
