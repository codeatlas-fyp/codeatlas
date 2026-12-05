# FYP-1 release: FINAL_AUDIT backlog status

This page records, for every finding in the FINAL_AUDIT backlog (`FINDINGS.csv`, TECH-001 to TECH-019), what
this release changes, which acceptance criteria the tests check, and what stays open. The audit is the source of
truth for the acceptance criteria. "Checked" means a test in this repository runs that acceptance case; it does
not mean a reviewer has reproduced it independently.

**This release does not close the whole backlog.** TECH-003 (C9 unverified suggestions) and TECH-006 (frozen
history) stay open, TECH-013 is a poster correction outside the code, TECH-017 is disclosed only, and the
challenge scorer items (TECH-005, TECH-007, TECH-016) are in `codeatlas-eval`.

**Numbering.** The review list used while this branch was built numbered some items differently from the audit:
its TECH-003 is the audit's TECH-001, its TECH-004 is TECH-003, and its TECH-005 is TECH-004. Commit messages
before `41399b9` use the review list's numbers; this page, the code comments and the tests use the audit's.

**Base.** `aefd533` (PR #59 merge commit on `integration/fyp1-verified`) is merged into the release branch with
a real merge commit, so `develop` keeps its full history and every author; every change after it is a separate
commit.

## Status per finding

| Finding | Status in this release | Change | Acceptance cases checked (tests) |
|---|---|---|---|
| TECH-001 function-level commit attribution | Fixed | Each commit is diffed against its parent and its hunks mapped to functions, removed and added sides (`172bce0`). A function no commit's diff maps to gets no commits and a collection note, never its file's commits (`d617811`). | Disjoint commits for two functions in one file; a keyed neighbour gives no key to the unkeyed function; a missing commit diff leaves the function unresolved and noted (`tests/integration/test_function_attribution.py`). Old bundles replay unchanged (attribution is collection, not a rule version). |
| TECH-002 release route | Route built; merge and deploy pending | Release branch off `develop` whose first commit merges `aefd533` with its full history; every fix after it is its own conventional commit. The commit check grandfathers only the `aefd533` history (see below). | `scripts/check_commit_msgs.py origin/develop HEAD feature/fyp1-final` exits 0; T9 to T13 in `tests/unit/test_check_commit_msgs.py`. Open: CI on the PR, the merge commit into `develop`, and the deployed image linked to it. |
| TECH-003 C9 satisfied by an unverified suggestion | **Open by design** | Not changed. C9@4 labels such results PROVISIONAL next to the verdict. | Existing C9@4 tests. Whether an unverified suggestion may clear C9 is a versioned policy decision for FYP-2. |
| TECH-004 smoke test without a fresh worker job | Mostly fixed | `scripts/smoke_test.py --evaluate PR` submits a new evaluation, waits for the worker and replays the new bundle; CI runs it on the built image with separate API and worker containers (`56c5e02`, `db00c5e`). | Worker failure and non-replaying bundles fail the check (`tests/unit/test_deploy.py`); CI `docker` job. Open: the release record does not yet name the image digest, and the check runs in fixture mode, so it does not prove live Jira/GitHub access. |
| TECH-005 challenge eligibility filter | Fixed in `codeatlas-eval` | See the eval pull request. | — |
| TECH-006 frozen v4 vs reference C1/C6 | **Open, not included** (follow-up: `feature/frozen6-c1-c6`) | `FrozenCutoffRule` (`-frozen4`) is unchanged. PR #60's `-frozen5` reconstruction is not included: the focused review reproduced a mixed-history false VIOLATED in it. The proposed per-key `-frozen6` (opt-in `collect-frozen --frozen-history`) is described in `docs/specs/frozen-c1-c6-history.md` and waits for design review. | Frozen runs keep the conservative frozen-v4 behaviour; keyed frozen cases cannot reach PASS. |
| TECH-007 challenge deciding-rule overlap | Fixed in `codeatlas-eval` | See the eval pull request. | — |
| TECH-008 interrupted case publication | Fixed | Deterministic run id per job, `complete()` idempotent for the same bundle (`a7fc51f`); every bundle an attempt saves is removed if the attempt fails, including when the verdict write fails (`5c6f4d3`), unless an evaluation links to it or a newer attempt holding the job's lease may still publish it (`aad7671`). | Lost lease after storing; verdict write failure leaves no corrupt-looking case, job and catalog agree, and a retry publishes one replayable case; repeated attempts build the same bundle; a stale attempt that lost its lease keeps the bundle the newer attempt then publishes (`tests/unit/test_case_publication.py`). Not tested: a live PostgreSQL race. |
| TECH-009 unauthorized approval shown as approved | Fixed | Reviewer views count only approver-group approvals (`88eee13`). | Unauthorized-only is never shown approved (bands, rows, timeline, evidence note, case summary); an authorized approval still is (`tests/unit/test_reviewer_approval_status.py`). React routes link to these views. |
| TECH-010 Jira pagination stops early | Fixed | Offset, total and short-list checks (`7fe1576`); an empty page with `isLast: false` and no total fails closed (`3237068`). | The audit's stalled-page case, wrong offset, changing total, isLast before total, and genuinely empty lists (`tests/unit/test_jira_client.py`). |
| TECH-011 rename-only files missing from the graph | Fixed | The graph reports rename-only files as a limitation and marks itself incomplete (`9d339d8`). | `tests/unit/test_graph_view.py`. The graph never changes the verdict. |
| TECH-012 browser cannot select a profile | Fixed | `GET /api/evaluation-profiles`, profile picker, profile frozen into the job and bundle (`ddfdadd`). | `tests/unit/test_evaluation_profiles.py`, frontend tests; the default (built-in policy, empty identity map) is documented in the README. Not tested: a hosted browser run. |
| TECH-013 poster draft sequence | Outside the code | — | Correct the poster: freeze and reload before rule checks, publish the result afterwards. |
| TECH-014 null-commit owner approval | Fixed | Saleha's commits from PR #60 (`298620a`, `580a951`, cherry-picked with `-x` from `01ac955` and `18c359a`) keep the review as unknown and make C5 INSUFFICIENT_EVIDENCE; the result cites the deciding review next to CODEOWNERS (`41399b9`). | Real C5 v3 rule with a complete inventory: decisive unknown commit (with the review's evidence id, ordered, no duplicates), known head SATISFIED, stale VIOLATED, independent owner at head wins, later change request or dismissal revokes; the frozen loader keeps such a review and still refuses one without an actor or with an invalid commit (`tests/unit/test_c5.py`, `tests/unit/test_review_commit_unknown.py`, `tests/integration/test_frozen_case.py`). |
| TECH-015 comparison ignores identity context | Fixed | Identity map content and source are compared (`1fe0b4b`). | Different maps or sources are not directly comparable; identical contexts remain comparable (`tests/unit/test_comparison.py`). |
| TECH-016 challenge scorer accepts another revision | Fixed in `codeatlas-eval` | See the eval pull request. | — |
| TECH-017 Jira wiki criteria collapse | Disclosed only | Not changed; the limitation is stated in `codeatlas-eval/eval/challenge/README.md`. | A versioned wiki extractor is FYP-2 work. |
| TECH-018 import contracts and mypy | Fixed, contract change needs sign-off | API takes provider clients from `codeatlas.integrations.clients`; `codeatlas.api` removed from K2/K3, which relaxes them for the API, and K5 added so the API still may not directly import collectors or the listed network libraries; K5 does not restrict indirect dependencies or which modules they pass through (`518e53c`, see `docs/specs/step-1-repo-hygiene.md`); mypy clean on 96 files. | `lint-imports` (5 kept), `mypy src`, `pre-commit`. The audit accepts an updated contract only when it is documented and authorized: Areej accepted the direction on 4 Dec subject to this K5 wording; formal sign-off on the PR is pending. |
| TECH-019 GitHub 429 fixed delay | Fixed | Valid `Retry-After` honoured (capped at 60 s), otherwise 1, 2, 4 s (`ea24ea5`); exhausted paged 429/502/503/504 errors are reported as retryable like single requests (`a98ff12`). | Metadata and paged paths, server delay respected, no partial list, retryable classification (`tests/unit/test_github_client.py`). |

Also fixed: every second evaluation of a cached repository failed because pygit2's `Remote.url` cannot be
assigned (`3d8927a`, `tests/unit/test_repository_manager.py`); `.dockerignore` excluded the `config/` folder the
image copies (`db00c5e`); the CODEOWNERS property test no longer has a 200 ms per-example deadline (`1740517`).

## Decision for the team: commit check on the merged history

On 4 Dec the team chose to keep the full history of `aefd533` on `develop` (164 non-merge commits by all three
members) rather than one squashed release commit, in line with the 11 Nov merge-commit agreement. 18 subjects in
that older history do not follow the Conventional Commit rule. They are not reworded, because that would rewrite
other members' commits. Instead, as the release owner decided (option 2), `scripts/check_commit_msgs.py`
grandfathers only the commits reachable from `aefd533` and still checks every other non-merge commit, including
every commit on this branch after the merge. The tests show the old subjects are accepted, a new non-conforming
commit still fails, a later commit on the old branch is checked, and a missing `aefd533` exempts nothing
(`tests/unit/test_check_commit_msgs.py`, T9 to T13).

## Verification record

| Check | Where | Revision | Result |
|---|---|---|---|
| PR CI (pre-commit, lint-imports, mypy, pytest, frontend, docker smoke and e2e in fixture mode) | GitHub Actions on PR #61 | `693c79a` | green (reviewed by Areej, 4 Dec) |
| PR CI after the K5 wording change | GitHub Actions on PR #61 | the PR head after `693c79a` | must be green before merge |
| Local gates (1060 tests, mypy, 5 contracts, commit check) | Yusra's PC | `693c79a` | pass |
| Clean-clone check (tests, frontend, CLI) | fresh clone | merge commit on `develop` | pending, after merge |
| Deployed image digest linked to the merge commit | CD | merge commit on `develop` | pending, after merge |
| Live Jira/GitHub evaluation | deployed service | merge commit on `develop` | not done; CI runs in fixture mode only |

PR CI checks the PR head before merge. The release counts as verified only after the post-merge rows pass on the
merge commit, and the demo revision moves off `aefd533` only then.

## Validity of earlier bundles and evaluations

- **Bundles collected at or before `aefd533`** replay unchanged: rule versions are frozen into each bundle and
  no rule version changed. C5 cites the deciding review only on the unknown-commit path, which older loaders
  refused, so no stored bundle takes it.
- **The challenge and governance runs recorded at `aefd533`** remain results of `aefd533` and must be labelled
  with it wherever they are quoted. The challenge scorer refuses to mix revisions.
- **New evaluations at the new head are not directly comparable with `aefd533` evaluations of the same pull
  request**: function attribution (TECH-001) and null-commit reviews (TECH-014) change what is collected, so C5
  and C9 inputs can differ.
- The demo revision moves from `aefd533` only after the team agrees and a clean-clone check passes on the merge
  commit.

## After the release: PR-body keys in the frozen loader (pending Areej)

The frozen loader used to refuse AR-02 (apache/arrow #12863), whose keys ARROW-13798 and ARROW-14596 appear
only in the PR body and the merge commit. A key in the frozen PR body now counts only when the merge commit
message also contains it and that commit's first parent is `base_at_merge`; it becomes a PR-level work-item ref
(`found_in: pr_body`, no commit), so it never explains a commit for C9. A body key the merge commit does not
repeat is ignored and named in the collection notes.

This changes loader output, so it waits for Areej's sign-off. Checked on all 28 real cases against `95f1997`:
AR-02 now loads (REVIEW; C9 VIOLATED, C2 SATISFIED, C5 NOT_APPLICABLE, C1/C6 INSUFFICIENT under frozen-v4),
which matches the reference verdict. Ten Airflow bundles gain one corroborated `pr_body` ref and a note, so
their bundle hashes change; no rule result or verdict changes. All other cases are identical. Tests:
`tests/integration/test_frozen_body_keys.py`. `pipeline.py` is not touched.

## Notes for the demo

- Fixture PR 1 with the default policy gives UNKNOWN; this is the expected verdict for that recording.
