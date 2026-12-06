# CodeAtlas

CodeAtlas connects Jira Cloud requirements and GitHub pull requests, runs the existing evidence
collection and evaluation pipeline in a durable worker, and stores immutable, hashed evidence
bundles that can be inspected and replayed.

The web application is served by FastAPI with server-rendered pages. PostgreSQL stores connection
metadata, selected project configuration, job progress, and bundle references. Bundle JSON remains
in the existing content-addressed filesystem store.

## Prerequisites

- Docker Engine and Docker Compose (recommended for the complete app).
- For local Python development: Python 3.12 and `uv`.
- For live evaluation: Jira Cloud API token and a GitHub personal access token with read access to
  the selected repository, pull requests, commits, and reviews.

## Docker setup

Copy `.env.example` to `.env`. Set unique values for the Postgres password and web Basic Auth
credentials. Keep those values URL-safe (letters, digits, and hyphens) because Compose assembles the
database URL from them.

Create a Fernet encryption key once, store it in a password manager, and set it as
`CODEATLAS_CREDENTIAL_KEY` in `.env`:

```powershell
uv run --with cryptography python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Start PostgreSQL, apply Alembic migrations, then start the API and worker:

```powershell
docker compose up --build
```

Open <http://localhost:8000>. The API and worker are separate processes sharing Postgres, the
bundle volume, and the managed repository cache. Compose runs the migration service before either
process starts. The UI is part of the FastAPI service; there is no separate frontend service.
Live evaluations check the pull request's commits as described in
[docs/live-mode.md](docs/live-mode.md).

## Local development

Install dependencies and start PostgreSQL (for example, with `docker compose up db -d`). Then run
migrations and start the API and worker in separate terminals:

```powershell
uv sync
$env:CODEATLAS_DATABASE_URL = "postgresql+psycopg://codeatlas:YOUR_PASSWORD@localhost:5432/codeatlas"
$env:CODEATLAS_CREDENTIAL_KEY = "YOUR_FERNET_KEY"
$env:CODEATLAS_WEB_USER = "areej"
$env:CODEATLAS_WEB_PASSWORD = "YOUR_WEB_PASSWORD"
uv run alembic upgrade head
uv run uvicorn codeatlas.api.app:app --reload
```

Worker terminal:

```powershell
$env:CODEATLAS_DATABASE_URL = "postgresql+psycopg://codeatlas:YOUR_PASSWORD@localhost:5432/codeatlas"
$env:CODEATLAS_CREDENTIAL_KEY = "YOUR_FERNET_KEY"
$env:CODEATLAS_WEB_USER = "areej"
$env:CODEATLAS_WEB_PASSWORD = "YOUR_WEB_PASSWORD"
uv run python -m codeatlas.jobs.worker
```

`CODEATLAS_PRODUCTION=true` is set by Compose and makes Basic Auth, a Fernet key, and PostgreSQL
mandatory at application startup. Do not use sample credentials in a shared or public deployment.

## Fixture mode

Fixture mode is explicit and never used as a fallback after a live provider error. It uses the
sanitized Jira recordings and the recorded sandbox PRs (1 and 2), and needs no provider tokens:

```powershell
$env:CODEATLAS_SOURCE_MODE = "fixtures"
```

The fixture dashboard identifies itself as fixture mode. The same worker and pipeline execute,
including creation of an actual bundle, but external source calls use committed recordings. Set
`CODEATLAS_SOURCE_MODE=live` for real Jira and GitHub accounts.

## Policy and identity profiles

By default an evaluation uses the built-in policy and an empty identity map. To let the browser
choose a named policy and identity map, point `CODEATLAS_EVALUATION_PROFILES_PATH` at a JSON file
shaped like `config/evaluation_profiles.example.json` (the image contains it at
`/app/config/evaluation_profiles.example.json`). `GET /api/evaluation-profiles` lists the profiles
with their effective-policy hash and number of people only; emails and account ids stay on the
server. The chosen profile is frozen into the job when it is submitted (`policy_source` and
`identity_map_source` read `server profile <id>; sha256:<file hash>`) and into the bundle.

## Connect accounts and run an evaluation

1. Open `/setup` and provide the Jira Cloud site URL, account email, and API token.
2. Validate and save the GitHub personal access token.
3. Select an accessible Jira project and GitHub repository, then save the selection.
4. Select an open pull request, optionally a **policy and identity profile**, and click
   **Evaluate**.
5. Watch persisted worker stage updates. When complete, inspect the verdict, evidence, requirement
   timeline, trace links, and replay view.

Credentials are validated before saving and encrypted with Fernet authenticated encryption. The
database stores the encrypted token and non-secret connection metadata. API responses never return
the stored token. Use HTTPS when exposing the app beyond localhost. Jira and GitHub operations are
read-only.

### Encryption key provisioning and rotation

Generate the key once with the command above. Back it up separately from the database. Losing the
key makes saved credentials unreadable. To rotate it, decrypt and re-encrypt every saved credential
with a controlled maintenance procedure before replacing the old key; do not simply change the
environment value.

### React application and view API

The React application is served at `/app` (deep links such as `/app/cases/<hash>` work on
refresh). It reads the read-only view API (`/api/cases/{hash}/view`,
`/api/cases/{hash}/requirements/{key}/view`, `/api/cases/{hash}/links/view`,
`/api/evaluation-stages`), which serialises the same view models as the server-rendered pages.
See [docs/frontend/api-view-contracts.md](docs/frontend/api-view-contracts.md).

## Migrations and tests

Run migrations after changing the schema:

```powershell
uv run alembic upgrade head
```

Run the unit and integration test suite:

```powershell
uv sync
uv run pytest
```

Automated application tests use SQLite where appropriate and fixture/provider mocks; they do not
prove access to a real Jira site or GitHub account. Live verification requires running the Compose
stack, entering valid read-only credentials in `/setup`, selecting a project/repository/PR, and
confirming the resulting bundle can replay. Do not report live provider integration as tested until
that manual run has been completed.

## Smoke test

`scripts/smoke_test.py` checks a running service: `/health`, the stored cases, Basic Auth, and a
replay of a stored bundle. With `--evaluate PR` it also submits a new evaluation of that pull
request, waits for the worker to finish it (`--job-timeout`, default 300 s), and replays the new
bundle, so it fails when no worker is running against the same database. Add `--fixture-project`
on a service in fixture mode to select the recorded SBX project and sandbox repository first.
Use `--timeout` (seconds per request, default 15) against a server with many stored cases.

```powershell
uv run python scripts/smoke_test.py http://127.0.0.1:8000 --evaluate 1 --fixture-project
```

CI runs this against the built image with an API container and a worker container sharing one
SQLite volume. CD runs the evaluation step on the live site only when the repository variable
`SMOKE_EVALUATE_PR` is set (with `SMOKE_FIXTURE_PROJECT=true` for a fixture-mode deployment).

## Deployment (AWS EC2)

The service is deployed to an AWS EC2 server by `.github/workflows/deploy-aws.yml`: a push to the
deploy branch runs the full CI workflow, and only if it passes the exact commit is checked out on
the server (`scripts/deploy_aws.sh`), the Compose stack is rebuilt behind Caddy HTTPS
(`deploy/aws/`), and `scripts/smoke_test.py` checks the live site, including that `/health`
reports that commit. Setup, secrets, rollback and limitations: [docs/deploy-aws.md](docs/deploy-aws.md).

## Known limitations

- This milestone is single-user and uses shared Basic Auth; it is not a multi-user service.
- Jira Cloud and GitHub PATs are supported. OAuth, GitHub Apps, webhooks, and scheduled sync are
  outside this milestone.
- Jobs are durable and lease-recovered, but complex cancellation/resume behavior is not included.
- Repository fetches use a bounded local cache and verify exact PR base/head SHAs. A changed or
  unavailable ref fails the job rather than evaluating cached stale content.
- Jira comments are not currently collected as evaluation evidence; issue fields, changelogs,
  statuses, and configured group membership are collected by the existing pipeline.
- Bundle identity and evidence schema semantics are unchanged. A new collection can have a new hash
  even when source evidence appears unchanged because bundles record run-specific data.

## Existing CLI

The original CLI remains available for direct collection, offline evaluation, replay, and verdict
display:

```powershell
uv run codeatlas --help
```

`codeatlas collect-frozen` evaluates a checksummed frozen case offline. By default C1/C6 use the conservative
frozen4 rules. `--frozen-history` (proposed, TECH-006) rebuilds each key's text history and decides C1/C6 per key
(`-frozen6`). See `docs/specs/frozen-c1-c6-history.md`.
