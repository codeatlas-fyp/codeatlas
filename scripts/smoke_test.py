"""Smoke-test a running CodeAtlas web service (spec §12 CD: "smoke test checks /health and replay").

Used by CD twice: against the freshly built container inside GitHub Actions, and against the
live Render URL after a deploy. Standard library only, so it runs without installing anything.

    python scripts/smoke_test.py http://127.0.0.1:8000 --version 0.1.0 --commit <sha>

Basic-auth credentials come from SMOKE_USER / SMOKE_PASSWORD (never from arguments, so they
do not appear in logs). Exit code 0 = every check passed, 1 = a check failed.

`--evaluate N` also runs a fresh evaluation end to end through the running service (TECH-004):
it submits PR N, waits for the worker to finish the job, and checks that the saved bundle
replays to the same verdict. This needs a worker process sharing the API's database and bundle
store. `--fixture-project` first selects the recorded SBX project and sandbox repository, which
is what a service in fixture mode needs. The job id, bundle hash, verdict and policy source are
printed so they can be recorded as release evidence.
"""

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any


class SmokeError(Exception):
    pass


@dataclass
class Response:
    status: int
    headers: dict[str, str]
    body: bytes

    def json(self) -> Any:
        return json.loads(self.body)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Return redirects to the caller instead of following them."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


@dataclass
class Client:
    base_url: str
    user: str | None = None
    password: str | None = None
    timeout: float = 15.0
    log: list[str] = field(default_factory=list)

    def get(self, path: str, auth: bool = True, follow: bool = True) -> Response:
        return self.send("GET", path, auth=auth, follow=follow)

    def send(
        self, method: str, path: str, body: Any = None, auth: bool = True, follow: bool = True
    ) -> Response:
        url = self.base_url.rstrip("/") + path
        if not url.startswith(("http://", "https://")):
            raise SmokeError(f"refusing non-HTTP URL {url!r}")
        data = None if body is None else json.dumps(body).encode()
        headers = {"Accept": "*/*"}
        if data is not None:
            headers["Content-Type"] = "application/json"
            # State-changing requests must come from the service's own origin.
            headers["Origin"] = self.base_url.rstrip("/")
        request = urllib.request.Request(  # noqa: S310
            url, data=data, headers=headers, method=method
        )
        if auth and self.user and self.password:
            token = base64.b64encode(f"{self.user}:{self.password}".encode()).decode()
            request.add_header("Authorization", f"Basic {token}")
        # With follow=False a redirect comes back as its own response (status and Location).
        opener = (
            urllib.request.build_opener() if follow else urllib.request.build_opener(_NoRedirect)
        )
        try:
            with opener.open(request, timeout=self.timeout) as r:
                return Response(r.status, {k.lower(): v for k, v in r.headers.items()}, r.read())
        except urllib.error.HTTPError as e:
            return Response(e.code, {k.lower(): v for k, v in e.headers.items()}, e.read())


def wait_for_health(client: Client, attempts: int, delay: float) -> Response:
    """Poll /health until it answers 200 (containers and free hosts need time to boot)."""
    last = "no response"
    for attempt in range(1, attempts + 1):
        try:
            response = client.get("/health", auth=False)
            if response.status == 200:
                return response
            last = f"HTTP {response.status}"
        except (urllib.error.URLError, OSError) as e:
            last = str(e)
        if attempt < attempts:
            time.sleep(delay)
    raise SmokeError(f"/health never returned 200 after {attempts} attempts ({last})")


def check(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeError(message)


def run(
    client: Client,
    expect_version: str | None = None,
    expect_commit: str | None = None,
    attempts: int = 30,
    delay: float = 2.0,
) -> list[str]:
    """Run every check; return one line per passed check, raise SmokeError on the first failure."""
    passed: list[str] = []

    health = wait_for_health(client, attempts, delay).json()
    check(health.get("status") == "ok", f"/health status is {health.get('status')!r}")
    if expect_version:
        check(
            health.get("version") == expect_version,
            f"/health version {health.get('version')!r} != expected {expect_version!r}",
        )
    if expect_commit:
        check(
            health.get("commit") == expect_commit,
            f"/health commit {health.get('commit')!r} != expected {expect_commit!r}",
        )
    passed.append(f"/health ok (version {health.get('version')}, commit {health.get('commit')})")

    if client.user and client.password:
        anonymous = client.get("/api/cases", auth=False)
        check(anonymous.status == 401, f"/api/cases without login gave {anonymous.status}, not 401")
        passed.append("basic auth: anonymous request refused with 401")

    cases_response = client.get("/api/cases")
    check(cases_response.status == 200, f"/api/cases gave HTTP {cases_response.status}")
    cases = cases_response.json()
    check(isinstance(cases, list) and len(cases) > 0, "/api/cases returned no cases")
    passed.append(f"/api/cases lists {len(cases)} case(s)")

    healthy = [c for c in cases if not c.get("corrupt")]
    check(len(healthy) > 0, "every stored bundle failed its integrity check")
    bundle_hash = healthy[0]["bundle_hash"]

    replay = client.get(f"/api/cases/{bundle_hash}/replay")
    check(replay.status == 200, f"replay gave HTTP {replay.status}")
    outcome = replay.json()
    check(
        outcome.get("match") is True and outcome.get("refused") is False,
        f"replay of {bundle_hash[:12]} did not match: {outcome.get('message')}",
    )
    passed.append(f"replay of {bundle_hash[:12]} reproduces the stored verdict")

    root = client.get("/", follow=False)
    location = root.headers.get("location", "")
    check(
        root.status == 307 and location.endswith("/app"),
        f"/ gave HTTP {root.status} to {location!r}, not a redirect to /app",
    )
    passed.append("/ redirects to the application")

    application = client.get("/app")
    check(application.status == 200, f"/app gave HTTP {application.status}")
    check(b'id="root"' in application.body, "/app does not serve the React index")
    passed.append("/app serves the React application")

    page = client.get("/classic")
    check(page.status == 200, f"classic case list page gave HTTP {page.status}")
    check(b"CodeAtlas" in page.body, "classic case list page does not mention CodeAtlas")
    check(
        page.headers.get("x-content-type-options") == "nosniff",
        "security headers missing on HTML pages",
    )
    passed.append("classic case list page renders with security headers")

    detail = client.get(f"/cases/{bundle_hash}")
    check(detail.status == 200, f"case page gave HTTP {detail.status}")
    passed.append("case detail page renders")

    missing = client.get("/api/cases/" + "0" * 64)
    check(missing.status == 404, f"unknown case gave HTTP {missing.status}, not 404")
    check("error" in missing.json(), "unknown case did not use the error shape")
    passed.append("unknown case returns the 404 error shape")

    return passed


def evaluate(
    client: Client,
    pr_number: int,
    *,
    fixture_project: bool = False,
    timeout: float = 300.0,
    poll: float = 2.0,
) -> list[str]:
    """Submit a new evaluation, wait for the worker, and replay the saved bundle."""
    passed: list[str] = []
    if fixture_project:
        selection = {"jira_project": "SBX", "github_repository": "codeatlas-fyp/codeatlas-sandbox"}
        saved = client.send("PUT", "/api/project-config", selection)
        check(saved.status == 200, f"selecting the fixture project gave HTTP {saved.status}")
        passed.append("fixture project selected (SBX, codeatlas-fyp/codeatlas-sandbox)")

    submitted = client.send("POST", "/api/evaluations", {"pull_request_number": pr_number})
    check(
        submitted.status == 202,
        f"submitting PR #{pr_number} gave HTTP {submitted.status}: {submitted.body[:200]!r}",
    )
    job_id = submitted.json()["id"]
    passed.append(f"evaluation {job_id} accepted for PR #{pr_number}")

    deadline = time.monotonic() + timeout
    status: dict[str, Any] = {}
    while time.monotonic() < deadline:
        status = client.get(f"/api/evaluations/{job_id}").json()
        if status.get("status") in {"succeeded", "failed"}:
            break
        time.sleep(poll)
    check(
        status.get("status") == "succeeded",
        f"evaluation {job_id} ended as {status.get('status')!r} at stage {status.get('stage')!r} "
        f"({status.get('safe_error_code')}); is a worker running against the same database?",
    )
    bundle_hash = str(status.get("bundle_hash"))
    passed.append(
        f"worker completed {job_id}: verdict {status.get('verdict')}, bundle {bundle_hash[:12]}, "
        f"policy {status.get('policy_source')}"
    )

    replay = client.get(f"/api/evaluations/{job_id}/replay")
    check(replay.status == 200, f"replay of the new evaluation gave HTTP {replay.status}")
    outcome = replay.json()
    check(
        outcome.get("match") is True and outcome.get("refused") is False,
        f"replay of new bundle {bundle_hash[:12]} did not match: {outcome.get('message')}",
    )
    passed.append(f"replay of new bundle {bundle_hash} reproduces verdict {status.get('verdict')}")
    return passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url", help="base URL, e.g. http://127.0.0.1:8000")
    parser.add_argument("--version", dest="expect_version", help="expected /health version")
    parser.add_argument("--commit", dest="expect_commit", help="expected /health commit")
    parser.add_argument("--attempts", type=int, default=30, help="/health polls before giving up")
    parser.add_argument("--delay", type=float, default=2.0, help="seconds between polls")
    parser.add_argument(
        "--evaluate", type=int, metavar="PR", help="also run a fresh evaluation of this PR"
    )
    parser.add_argument(
        "--fixture-project",
        action="store_true",
        help="select the recorded SBX/sandbox project first (service in fixture mode)",
    )
    parser.add_argument(
        "--job-timeout", type=float, default=300.0, help="seconds to wait for the worker"
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="seconds per HTTP request (a server with many stored cases needs longer on its "
        "first /api/cases after a restart)",
    )
    args = parser.parse_args(argv)

    client = Client(
        args.url,
        user=os.environ.get("SMOKE_USER") or None,
        password=os.environ.get("SMOKE_PASSWORD") or None,
        timeout=args.timeout,
    )
    try:
        for line in run(client, args.expect_version, args.expect_commit, args.attempts, args.delay):
            print(f"PASS  {line}")
        if args.evaluate is not None:
            for line in evaluate(
                client,
                args.evaluate,
                fixture_project=args.fixture_project,
                timeout=args.job_timeout,
            ):
                print(f"PASS  {line}")
    except (SmokeError, urllib.error.URLError, OSError, ValueError) as e:
        print(f"FAIL  {e}")
        return 1
    print(f"Smoke test passed for {args.url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
