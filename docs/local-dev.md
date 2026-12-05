# Running CodeAtlas locally

Two ways to run the API, the worker, the database and the React app together. Docker Compose is
the recommended path (it is how Areej runs the app). The SQLite path is a fallback for UI work
when Docker is not available.

`scripts/dev.ps1` wraps both. Compose secrets live only in `.env.compose`, which must be
git-ignored and never committed.

## 1. One-time setup: `.env.compose`

Use `.env.compose`, **not** a root `.env`. The app's settings (`WebSettings`) read a root `.env`
automatically, so a root `.env` with a web login turns on Basic Auth for every local `uv run`
and makes the test suite fail with 401 responses. Compose gets the file explicitly with
`--env-file .env.compose`.

`./scripts/dev.ps1` creates `.env.compose` from `.env.example` on its first Docker run, with
generated passwords and Fernet key, and prints only masked values. To create it by hand:

```powershell
Copy-Item .env.example .env.compose
Add-Content .git/info/exclude ".env.compose"   # .gitignore covers .env only
git check-ignore .env.compose                  # must print .env.compose; if it prints nothing, stop
uv run --with cryptography python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set these in `.env.compose`:

| Variable | Value |
|---|---|
| `POSTGRES_PASSWORD` | A new random value. Letters, digits and hyphens only: Compose puts it into the database URL. |
| `CODEATLAS_CREDENTIAL_KEY` | The Fernet key printed above. Keep a copy in a password manager: stored tokens cannot be decrypted without it. |
| `CODEATLAS_WEB_USER` | Your login name for the browser (Basic Auth). |
| `CODEATLAS_WEB_PASSWORD` | A new random value, letters, digits and hyphens. |
| `CODEATLAS_SOURCE_MODE` | `fixtures` (recorded sandbox data, no accounts needed) or `live`. |

## 2. Docker Compose (recommended)

```powershell
./scripts/dev.ps1                                  # or: docker compose --env-file .env.compose up --build -d
docker compose --env-file .env.compose ps -a       # migrate exited 0, db healthy, api healthy, worker running
```

- Every `docker compose` command needs `--env-file .env.compose`; without it Compose stops
  because the required passwords are not set.
- Open <http://localhost:8000/app> for the React app and <http://localhost:8000/> for the classic
  pages. Log in with `CODEATLAS_WEB_USER` and the password from `.env.compose`.
- Port 8000 must be free. Stop any local `uvicorn` first.
- **Rebuild after every code change.** The image contains the code and the React build, so
  `--build` is needed to see a change. It builds the branch that is checked out.
- Compose runs in production mode (`CODEATLAS_PRODUCTION=true`): Basic Auth, the Fernet key and
  PostgreSQL are required. The database port is not published; only port 8000 is.
- The image copies `deploy/bundles` into `/data/bundles` (Dockerfile), so a fresh `bundle-data`
  volume already holds the sandbox demo cases. Evaluations you run are added next to them.
- `./scripts/dev.ps1 -Mode fixtures` overrides the mode for one run without editing the file.
- Check a fixture evaluation end to end with `./scripts/e2e.ps1` (setup, project config, submit,
  poll, case and replay; exit code 0 means the replay matched). It reads the login from
  `.env.compose`. Use `-Base http://127.0.0.1:8000` for a local run.
- Logs: `docker compose --env-file .env.compose logs migrate api worker --tail 80`. Stop with
  `docker compose --env-file .env.compose down` (add `-v` only if you want to delete the database
  and the stored bundles).
- The worker shows as `unhealthy`: it inherits the API's Dockerfile health check, which calls
  `/health` on port 8000. It still processes jobs.

## 3. Local editing loop for UI work (SQLite)

Faster than rebuilding the image for every React change:

```powershell
./scripts/dev.ps1 -Local -Build    # uv sync, migrations, npm ci + build:local, API and worker windows
```

The script sets `CODEATLAS_DATABASE_URL=sqlite:///./local-dev.db`, `CODEATLAS_BUNDLE_DIR=bundles`
and the mode for **both** windows, so the API and the worker share one database and one bundle
store. It reads no env file, so a local run has no login. `alembic` reads the database URL from
the environment only.

After a frontend change, rebuild into the folder the API serves and reload the browser:

```powershell
cd frontend; npm run build:local; cd ..
```

`npm test` runs the frontend tests. `npm run dev` starts the Vite dev server on port 5173, which
proxies `/api` to port 8000.

Until the `/app/{path}` fallback route (PR A1) is merged, reloading a deep link such as
`/app/cases/<hash>` returns the backend 404. Open `/app` and navigate from there.

Never point `CODEATLAS_BUNDLE_DIR` at `tests/fixtures/bundles`: several tests expect that folder
to hold exactly the committed sample bundle.

## 4. Other bundle stores

For a host run, `CODEATLAS_BUNDLE_DIR` (or `-BundleDir`) can point at any other bundle store:

```powershell
./scripts/dev.ps1 -Local -BundleDir D:\path\to\store
```

The real Apache cases wait for Areej to confirm the approved export location. Keep them outside
the repository, never commit bundles, and take private screenshots only: they contain
contributor names.

## 5. Live mode

`CODEATLAS_SOURCE_MODE=live` reads real accounts. Connect them on the Connections page: a **Jira
Cloud** site URL, account email and API token, and a GitHub personal access token with read access.
Tokens are validated, encrypted with the Fernet key and never shown again. For a local live run,
`dev.ps1 -Local -Mode live` reuses the Fernet key from `.env.compose`.

Apache's Jira is a Jira Server/Data Center instance, not Jira Cloud, so real Apache pull requests
cannot be evaluated in live mode.
