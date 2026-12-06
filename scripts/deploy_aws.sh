#!/usr/bin/env bash
# Deploy one exact commit on the AWS EC2 server (docs/deploy-aws.md).
#
# Runs ON the server. CD (.github/workflows/deploy-aws.yml) streams this file over SSH, so the
# version that runs is the one in the commit being deployed:
#     ssh ubuntu@<host> bash -s -- <40-char commit sha> < scripts/deploy_aws.sh
# By hand on the server:
#     bash ~/codeatlas/scripts/deploy_aws.sh <40-char commit sha>
#
# Steps: refuse anything but a full SHA; refuse if tracked files were edited on the server;
# fetch; check out the commit (detached); rebuild and restart the Compose stack with the AWS
# override, passing GIT_SHA so /health reports this commit; remove dangling images only.
# Volumes (database, bundles, certificates) are never removed.
#
# Settings (environment): CODEATLAS_APP_DIR (default ~/codeatlas), CODEATLAS_ENV_FILE
# (default ~/deploy/.env.aws).
set -euo pipefail

sha="${1:-}"
if ! [[ "$sha" =~ ^[0-9a-f]{40}$ ]]; then
    echo "deploy_aws.sh: expected a full 40-character commit SHA, got '${sha}'" >&2
    exit 2
fi

app_dir="${CODEATLAS_APP_DIR:-$HOME/codeatlas}"
env_file="${CODEATLAS_ENV_FILE:-$HOME/deploy/.env.aws}"

if [ ! -d "$app_dir/.git" ]; then
    echo "deploy_aws.sh: no git clone at $app_dir" >&2
    exit 2
fi
if [ ! -f "$env_file" ]; then
    echo "deploy_aws.sh: no env file at $env_file" >&2
    exit 2
fi

cd "$app_dir"
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "deploy_aws.sh: tracked files were changed on the server; refusing to deploy" >&2
    git status --short --untracked-files=no >&2
    exit 3
fi

git fetch --quiet origin
if ! git cat-file -e "${sha}^{commit}" 2>/dev/null; then
    echo "deploy_aws.sh: commit $sha is not on origin (push it first)" >&2
    exit 3
fi

previous="$(git rev-parse HEAD)"
git checkout --quiet --detach "$sha"
echo "deploy_aws.sh: checked out $sha (previous $previous)"

export GIT_SHA="$sha"
compose=(docker compose --env-file "$env_file" -f docker-compose.yml -f deploy/aws/docker-compose.aws.yml)
"${compose[@]}" up -d --build --remove-orphans
docker image prune -f >/dev/null
"${compose[@]}" ps
echo "deploy_aws.sh: deployed $sha (roll back: run this script again with $previous)"
