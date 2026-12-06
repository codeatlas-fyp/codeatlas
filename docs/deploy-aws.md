# Deployment on AWS EC2 (continuous deployment)

CodeAtlas runs on one AWS EC2 virtual machine with the same Docker Compose stack used locally
(PostgreSQL, migrations, API, worker), plus Caddy in front for HTTPS. GitHub Actions deploys it:
every push to the deploy branch runs the full CI workflow and, only if CI passes, deploys that
exact commit to the server and smoke-tests the live site.

```
push to AWS_DEPLOY_BRANCH (or "Run workflow")
  -> ci.yml (pre-commit, import contracts, mypy, pytest, React tests + build, image smoke + e2e)
  -> deploy: SSH (pinned host key) -> scripts/deploy_aws.sh <sha> on the server
       git fetch, checkout <sha>, docker compose ... up -d --build (GIT_SHA=<sha>)
  -> smoke test of the live HTTPS site: /health reports <sha>, Basic Auth, cases, replay, /app
```

`cd.yml` (GHCR image on `main` and `v*` tags) is unchanged; `deploy-aws.yml` is the deployment
of the running service.

## Files

| File | Purpose |
|---|---|
| `.github/workflows/deploy-aws.yml` | CD workflow: calls `ci.yml`, then deploys and smoke-tests. |
| `.github/workflows/ci.yml` | Also callable (`workflow_call`) so deploy waits for full CI. |
| `scripts/deploy_aws.sh` | Runs on the server: exact-SHA checkout, rebuild, restart. Never removes volumes. |
| `deploy/aws/docker-compose.aws.yml` | Override: `GIT_SHA` build argument, `FORWARDED_ALLOW_IPS` on the API, Caddy on 80/443. |
| `deploy/aws/Caddyfile` | HTTPS reverse proxy to `api:8000`; Let's Encrypt certificate for `CODEATLAS_SITE`. |
| `deploy/aws/env.aws.example` | Template for the server env file (no values). |
| `scripts/smoke_test.py` | Same smoke test CD already uses; `--timeout` added for large case stores. |

## Server (one-time)

1. EC2 Ubuntu 24.04 (`c7i-flex.large` was used), 30 GB disk, 4 GB swap, Docker Engine with the
   Compose plugin, `ubuntu` in the `docker` group. Security group: inbound 22, 80, 443 only.
   Port 22 must accept GitHub-hosted runners (their addresses change), so allow it from anywhere
   and rely on key-only SSH login (password login is off on Ubuntu EC2 images).
2. `git clone https://github.com/codeatlas-fyp/codeatlas.git ~/codeatlas`
3. `mkdir -p ~/deploy`, copy `deploy/aws/env.aws.example` to `~/deploy/.env.aws`,
   `chmod 600`, and fill it on the server (generation commands are in the template).
   `CODEATLAS_SITE` is the public host name, for example `<ip-with-dashes>.sslip.io`.
4. First deploy by hand: `bash ~/codeatlas/scripts/deploy_aws.sh <full commit sha>`.
5. A deploy key for GitHub Actions, made on the server so the private key never leaves it
   except into the GitHub secret:
   ```bash
   ssh-keygen -t ed25519 -N "" -C github-actions-deploy -f ~/.ssh/github_actions_deploy
   cat ~/.ssh/github_actions_deploy.pub >> ~/.ssh/authorized_keys
   cat ~/.ssh/github_actions_deploy        # paste into the AWS_SSH_KEY secret, then:
   rm ~/.ssh/github_actions_deploy
   ```

## GitHub settings

Settings -> Secrets and variables -> Actions.

| Name | Kind | Value |
|---|---|---|
| `AWS_HOST` | secret | server public IP |
| `AWS_SSH_KEY` | secret | the deploy private key from step 5 |
| `AWS_KNOWN_HOSTS` | secret | output of `ssh-keyscan -t ed25519 <ip>`; check its fingerprint against `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` on the server |
| `AWS_WEB_USER` / `AWS_WEB_PASSWORD` | secrets | the Basic Auth login in `~/deploy/.env.aws` (used by the smoke test) |
| `AWS_APP_URL` | variable | `https://<site>` (no trailing `/app`) |
| `AWS_DEPLOY_BRANCH` | variable | branch whose pushes deploy, e.g. `feature/react-foundation`, later `main` |
| `AWS_SSH_USER` | variable (optional) | default `ubuntu` |

Until the secrets and `AWS_APP_URL` exist the deploy steps are skipped with a notice. A run can
also be started by hand: Actions -> deploy-aws -> Run workflow -> choose the branch.

## Operating it

- Logs: `docker compose --env-file ~/deploy/.env.aws -f docker-compose.yml -f deploy/aws/docker-compose.aws.yml logs -f api`
- Roll back: the script prints the previous commit; run
  `bash ~/codeatlas/scripts/deploy_aws.sh <previous sha>` on the server.
- Data (database, bundles, certificates) lives in Docker volumes and survives every deploy.
- Never edit tracked files on the server: the script refuses to deploy over local edits.
- The worker health check reports `unhealthy` although jobs run (known issue, also local).

## Limitations

- One VM, no load balancer or autoscaling; a deploy restarts the API (seconds of downtime).
- Images are built on the server from the commit, not pulled from GHCR (`cd.yml` publishes
  images only from `main`).
- Shared Basic Auth, single user, as in the rest of this milestone.
