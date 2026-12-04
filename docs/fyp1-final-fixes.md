# FYP-1 final fixes (R04 review backlog)

This page maps each item of the R04 review backlog to the change that closes it, so the demo
revision can be checked item by item. The base is `aefd533` (PR #59 merge commit on
`integration/fyp1-verified`). Every fix ships its own tests; the full suite, `pre-commit`,
`lint-imports` and `mypy src` pass on the final commit.

| Item | Priority | Change | Tests |
|---|---|---|---|
| TECH-018 import contracts and mypy | P1 | API takes provider clients from `codeatlas.integrations.clients`; K2/K3 narrowed, K5 added (see `docs/specs/step-1-repo-hygiene.md`); type fixes so `mypy src` is clean on 96 files; three files formatted | `lint-imports`, `mypy src`, `pre-commit`, `tests/unit/test_integration_clients.py` |
| Cached repository remote (found while typing) | P1 | `Remote.url` cannot be assigned in pygit2, so every second evaluation of a cached repository failed; `set_origin` uses `remotes.set_url` | `tests/unit/test_repository_manager.py` |
| TECH-003 function-level attribution | P1 | Each commit is diffed against its parent and its hunks mapped to functions, so a changed function lists only the commits that changed it (see `docs/specs/c9-rule-versions.md`) | `tests/integration/test_function_attribution.py` |
| TECH-014 approvals without a commit id | P1 | Saleha's two commits from PR #60 (cherry-picked with `-x`): a review with no commit is kept as unknown and C5 gives INSUFFICIENT_EVIDENCE instead of a wrong result | `tests/unit/test_review_commit_unknown.py` and Saleha's tests |
| TECH-010 Jira pagination | P1 | Collection fails when a page starts at the wrong offset, the total changes, or the list ends before the reported total | `tests/unit/test_jira_client.py` |
| TECH-019 GitHub 429 | P2 | Honours `Retry-After` (seconds or HTTP date, capped at 60 s), otherwise backs off 1, 2, 4 s; no partial list after retries run out | `tests/unit/test_github_client.py` |
| TECH-015 identity context in comparison | P1 | Evaluations with different identity map content or source are marked not comparable, and both sides show the identity map | `tests/unit/test_comparison.py` |
| TECH-012 named policy and identity profile | P1 | `GET /api/evaluation-profiles` (no emails or account ids), profile picker in the browser, profile frozen into the job and bundle | `tests/unit/test_evaluation_profiles.py`, frontend tests |
| TECH-008 failed case publication | P1 | Deterministic run id per job, unpublished bundle removed after a failed attempt, `complete()` idempotent for the same hash | `tests/unit/test_case_publication.py` |
| TECH-009 unauthorized transitions | P1 | A move to the approval status by someone outside the approver group shows as "Approval status set without authority", not approved | `tests/unit/test_reviewer_approval_status.py` |
| TECH-011 rename-only changes | P2 | The graph reports files renamed without a content change as a limitation and marks itself incomplete | `tests/unit/test_graph_view.py` |
| TECH-005 smoke test and worker | P1\* | `scripts/smoke_test.py --evaluate PR` submits a new evaluation, waits for the worker and replays the bundle; CI runs it on the built image with API and worker containers; CD runs it when `SMOKE_EVALUATE_PR` is set | `tests/unit/test_deploy.py` |
| TECH-002 release route | P1\* / P0 | Release branch `feature/fyp1-final` off `develop`: one `chore(release)` commit whose tree equals `aefd533`, then these fixes, so the branch-name and commit-message checks pass; history stays on `integration/fyp1-verified` | `scripts/check_commit_msgs.py` |
| TECH-004 C9 provisional | P1\* | Not changed. C9@4 discloses labelled suggestions and stays PROVISIONAL; whether an unverified suggestion may satisfy C9 is a verification question for the panel, not a code fix | — |
| TECH-016 challenge scorer | P1 | In `codeatlas-eval`: the scorer refuses runs from another CodeAtlas revision and keeps failed runs and structural mismatches in every denominator | `codeatlas-eval/tests/test_score_challenge.py` |

## Notes for the demo

- Fixture PR 1 with the default policy gives UNKNOWN; this is the expected verdict for that
  recording, not a failure.
- The governance scorer in `codeatlas-eval` does not yet check the CodeAtlas revision of a run.
- Bundles collected before the attribution change replay unchanged; the change applies to new
  collections only.
