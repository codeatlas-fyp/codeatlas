# Running CodeAtlas locally

Two ways to run the API, the worker, the database and the React app together. Docker Compose is
the recommended path (it is how Areej runs the app). The SQLite path is a fallback for UI work
when Docker is not available.

`scripts/dev.ps1` wraps both. Secrets live only in `.env`, which is git-ignored and must never be
committed.

## 1. One-time setup: `.env`

```powershell
Copy-Item .env.example .env
git check-ignore .env        # must print .env; if it prints nothing, stop
uv run --with cryptography python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set these in `.env`:

| Variable | Value |
|---|---|
| `POSTGRES_PASSWORD` | A new random value. Letters, digits and hyphens only: Compose puts it into the database URL. |
| `CODEATLAS_CREDENTIAL_KEY` | The Fernet key printed above. Keep a copy in a password manager: stored tokens cannot be decrypted without it. |
| `CODEATLAS_WEB_USER` | Your login name for the browser (Basic Auth). |
| `CODEATLAS_WEB_PASSWORD` | A new random value, letters, digits and hyphens. |
| `CODEATLAS_SOURCE_MODE` | `fixtures` (recorded sandbox data, no accounts needed) or `live`. |

The app reads `.env` itself, so a local `uv run uvicorn` also asks for this login.

## 2. Docker Compose (recommended)

```powershell
./scripts/dev.ps1                  # or: docker compose up --build -d
docker compose ps -a               # migrate exited 0, db healthy, api healthy, worker running
```

- Open <http://localhost:8000/app> for the React app and <http://localhost:8000/> for the classic
  pages. Log in with `CODEATLAS_WEB_USER` and the password from `.env`.
- Port 8000 must be free. Stop any local `uvicorn` first.
- **Rebuild after every code change.** The image contains the code and the React build, so
  `docker compose up --build -d` is needed to see a change.
- Compose runs in production mode (`CODEATLAS_PRODUCTION=true`): Basic Auth, the Fernet key and
  PostgreSQL are required. The database port is not published; only port 8000 is.
- Bundles are stored in the `bundle-data` Docker volume, which starts empty. Cases appear after the
  first evaluation.
- `./scripts/dev.ps1 -Mode fixtures` overrides the mode for one run without editing `.env`.
- Check a fixture evaluation end to end with `./scripts/e2e.ps1` (setup, project config, submit,
  poll, case and replay; exit code 0 means the replay matched). Use `-Base http://127.0.0.1:8000`
  for a local run.
- Logs: `docker compose logs migrate api worker --tail 80`. Stop with `docker compose down`
  (add `-v` only if you want to delete the database and the stored bundles).

## 3. Local editing loop for UI work (SQLite)

Faster than rebuilding the image for every React change:

```powershell
./scripts/dev.ps1 -Local -Build    # uv sync, migrations, npm ci + build:local, API and worker windows
```

The script sets `CODEATLAS_DATABASE_URL=sqlite:///./local-dev.db`, `CODEATLAS_BUNDLE_DIR=bundles`
and the mode in **both** windows, so the API and the worker share one database and one bundle
store. `alembic` reads the database URL from the environment only, not from `.env`.

After a frontend change, rebuild into the folder the API serves and reload the browser:

```powershell
cd frontend; npm run build:local; cd ..
```

`npm test` runs the frontend tests. `npm run dev` starts the Vite dev server on port 5173, which
proxies `/api` to port 8000.

Until the `/app/{path}` fallback route (PR A1) is merged, reloading a deep link such as
`/app/cases/<hash>` returns the backend 404. Open `/app` and navigate from there.

## 4. Viewing real frozen cases

To browse the cases produced by the frozen or V2 runs, point the **local** server at their
`--store` folder:

```powershell
./scripts/dev.ps1 -Local -BundleDir D:\path\to\run\store
```

- Local server only. Do not copy these bundles into the Docker volume or the repository.
- Never commit bundles (`/bundles/` and `/runs/` are git-ignored for this reason).
- Do not share screenshots of real cases: they contain contributor names.

## 5. Live mode

`CODEATLAS_SOURCE_MODE=live` reads real accounts. Connect them on the Connections page: a **Jira
Cloud** site URL, account email and API token, and a GitHub personal access token with read access.
Tokens are validated, encrypted with the Fernet key and never shown again.

Apache's Jira is a Jira Server/Data Center instance, not Jira Cloud, so real Apache pull requests
cannot be evaluated in live mode. Use the frozen runs (section 4) for those.
