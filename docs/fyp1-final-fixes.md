# FYP-1 release: R04 review backlog status

This page records, for each item of the R04 review backlog, whether this release closes it, and
what stays open. The release base is `aefd533` (PR #59 merge commit on `integration/fyp1-verified`),
brought onto `develop` in one `chore(release)` commit with an identical tree; the fixes follow as
separate commits. "Implemented" means the change and its tests are in this release; it does not
mean a reviewer has independently reproduced every acceptance case.

**This release does not close the whole R04 backlog.** TECH-006 and TECH-004 stay open, and
TECH-016 is in a separate pull request in `codeatlas-eval`.

## Closed or implemented in this release

| Item | Priority | Change | Tests |
|---|---|---|---|
| TECH-018 import contracts and mypy | P1 | API takes provider clients from `codeatlas.integrations.clients`; K2/K3 narrowed, K5 added (see `docs/specs/step-1-repo-hygiene.md`); type fixes so `mypy src` is clean on 96 files; three files formatted | `lint-imports`, `mypy src`, `pre-commit`, `tests/unit/test_integration_clients.py` |
| Cached repository remote (found during TECH-018) | P1 | `Remote.url` cannot be assigned in pygit2, so every second evaluation of a cached repository failed; `set_origin` uses `remotes.set_url` | `tests/unit/test_repository_manager.py` |
| TECH-003 function-level attribution | P1 | Each commit is diffed against its parent and its hunks mapped to functions, so a changed function lists only the commits that changed it (see `docs/specs/c9-rule-versions.md`) | `tests/integration/test_function_attribution.py` |
| TECH-014 approvals without a commit id | P1 | Saleha's two commits from PR #60 (cherry-picked with `-x`): a review with no commit is kept as unknown and C5 gives INSUFFICIENT_EVIDENCE instead of a false VIOLATED. Provenance follow-up after review of PR #61: that result now cites the deciding unknown-commit review next to CODEOWNERS, and only reviews that decide a path | `tests/unit/test_review_commit_unknown.py`, `tests/unit/test_c5.py` (`test_null_commit_*`, `test_insufficient_without_a_deciding_review_cites_only_codeowners`) |
| TECH-010 Jira pagination | P1 | Collection fails when a page starts at the wrong offset, the total changes, or the list ends before the reported total | `tests/unit/test_jira_client.py` |
| TECH-019 GitHub 429 | P2 | Honours `Retry-After` (seconds or HTTP date, capped at 60 s), otherwise backs off 1, 2, 4 s; no partial list after retries run out | `tests/unit/test_github_client.py` |
| TECH-015 identity context in comparison | P1 | Evaluations with different identity map content or source are marked not comparable, and both sides show the identity map | `tests/unit/test_comparison.py` |
| TECH-012 named policy and identity profile | P1 | `GET /api/evaluation-profiles` (no emails or account ids), profile picker in the browser, profile frozen into the job and bundle | `tests/unit/test_evaluation_profiles.py`, frontend tests |
| TECH-008 failed case publication | P1 | Deterministic run id per job, unpublished bundle removed after a failed attempt, `complete()` idempotent for the same hash | `tests/unit/test_case_publication.py` |
| TECH-009 unauthorized transitions | P1 | A move to the approval status by someone outside the approver group shows as "Approval status set without authority", not approved | `tests/unit/test_reviewer_approval_status.py` |
| TECH-011 rename-only changes | P2 | The graph reports files renamed without a content change as a limitation and marks itself incomplete | `tests/unit/test_graph_view.py` |
| TECH-005 smoke test and worker | P1\* | Substantially addressed: `scripts/smoke_test.py --evaluate PR` submits a new evaluation, waits for the worker and replays the bundle; CI runs it against the built image with separate API and worker containers. It runs in **fixture mode**, so it does not prove live Jira/GitHub authentication or collection in a deployment; CD runs it on the live site only when `SMOKE_EVALUATE_PR` is set | `tests/unit/test_deploy.py`, CI `docker` job |
| TECH-002 release route | P1\* / P0 | Release branch `feature/fyp1-final` off `develop`: one `chore(release)` commit whose tree equals `aefd533`, then these fixes, so the branch-name and commit-message checks pass. Merge (merge commit, not squash) and a clean-clone check of the merge commit are still pending | `scripts/check_commit_msgs.py` |

## Open: not closed by this release

| Item | Status | What it means for the release |
|---|---|---|
| TECH-006 frozen history | **Open, not included** | The frozen cutoff wrapper is still `FrozenCutoffRule` (`<version>-frozen4`, `src/codeatlas/evaluate/rules/frozen_cutoff.py`). PR #60's historical reconstruction and the later mixed-history correction are not in this release. Frozen runs therefore keep the conservative frozen-v4 behaviour: keyed cases cannot reach PASS, and C1/C3/C4/C6/C8 give INSUFFICIENT_EVIDENCE from the cutoff. |
| TECH-004 C9 unverified suggestions | **Open by design** | C9@4 discloses labelled, unverified suggestions and its result stays PROVISIONAL. Whether an unverified suggestion may satisfy C9 is a verification question for FYP-2, not a code fix here. |
| TECH-016 challenge scorer | **Outside this PR** | Fixed in `codeatlas-eval` PR #11 (into `feature/challenge-runs`): the scorer refuses runs from another CodeAtlas revision and keeps failed runs and structural mismatches in every denominator. It needs its own review. |
| Governance scorer revision check | Open (follow-up) | `codeatlas-eval` `score_governance.py` does not yet check the CodeAtlas revision of a run. |

## Validity of earlier bundles and evaluations

- **Bundles collected at or before `aefd533`** replay unchanged at the new head: rule versions are
  frozen into each bundle and none of the frozen rule versions changed. C5 gains the cited review
  only on the unknown-commit path, which older loaders refused, so no stored bundle takes it.
- **The challenge runs and governance runs recorded at `aefd533`** remain results of `aefd533`.
  They are not results of the new head and must be labelled with `aefd533` wherever they are
  quoted. The challenge scorer refuses to mix revisions (TECH-016).
- **New evaluations at the new head are not directly comparable with `aefd533` evaluations of the
  same pull request**: the function attribution (TECH-003) and null-commit review handling
  (TECH-014) change what is collected, so C5 and C9 inputs can differ. Compare them as different
  revisions, not as a regression or improvement of one revision.
- The demo revision moves from `aefd533` to the merge commit of this release only after the
  team agrees and a clean-clone check passes on that merge commit.

## Notes for the demo

- Fixture PR 1 with the default policy gives UNKNOWN; this is the expected verdict for that
  recording, not a failure.
