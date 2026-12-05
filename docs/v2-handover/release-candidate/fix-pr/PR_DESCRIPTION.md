# Frozen V2 integration fixes and opt-in analysis

Merge after codeatlas PR #62, then PR #63. Base is their combined local integration at f54357b; do not merge PR #60 frozen5. This branch contains the original27 logical commits plus patch28 adding requested negative squash tests. It preserves original branch history and attribution. Nothing is pushed or posted.

## Grouped scope

Correctness fixes and safeguards: strict frozen Git-object preflight and fail-closed behavior; no all-commits fallback for untouched files; cutoff-source/fingerprint provenance and malformed snapshot handling; bounded archive-only previous-value and quoted-notice cleaning; ordinary merge parent validation; separate exact-base/Closes-identity/conflict-free-tree squash corroboration; approved versioned D2 Option A; regression tests and import/type fixes.

Opt-in features: cutoff-snapshot criteria without fabricated RequirementVersion/lifecycle; Jira wiki-list extractor0.2.0 and corrected candidate0.2.1; optional C9@5 evidence-aware evaluation. These are not all unconditional production defaults.

## Options and defaults

collect-frozen --frozen-history is visible, default false (from #62). Hidden options: --cutoff-criteria default false; --criteria-extractor default criteria@0.1.0, requires cutoff criteria for nondefault versions; --c9-rule-version default4, version5 opt-in. Strict Git preflight is always on for collect-frozen. Candidate readiness explicitly uses --frozen-history --cutoff-criteria --criteria-extractor criteria@0.2.1 --c9-rule-version4, BM25 only. Use spaced values in actual commands; the exact invocation is in AUTHORITATIVE_COMMANDS.md.

C9@4 remains the official choice, unchanged. C9@5 remains opt-in and unscored. No ranker threshold, retrieval policy, labels, official packet, frozen source or V1 result is changed. criteria@0.2.1 is CANDIDATE ONLY: all3 regenerated packets require separate approval.

## Compatibility and validation

Stored frozen4 replay matches18/18 V1 bundles. Legacy schema6 timing remains replayable without the new timing marker; new collections mark frozen6-d2a. All28 new readiness bundles replay identically. SP02 flag-off candidate/develop outcomes and ruleset match. New collection bundle bytes intentionally change through provenance metadata; byte identity to develop is not claimed.

Readiness baseline:1342 full-suite tests passed, final ruff/format/import/mypy checks. Review addition:17 topology/squash tests passed, including wrong Closes, content mismatch, extra file, conflicted merge and rebase. Patch28 changes only tests; runtime matches readiness SHA b07af2a. See evidence/squash-review.md and squash-review-tests.xml.

## Required approvals before release

Areej must explicitly approve the NEW SQUASH CORROBORATION CONTRACT (patch25), including AR02's two dependent PR-body keys and the refusal sensitivity. Also pending: official replacement of AF03/AFR03/AR05 packets; final candidate/configuration and scoring-definition wording; disposition of the disclosed C9@4 missing-attribution limitation; final merged develop SHA and affected-tree rechecks; authoritative evaluation and scoring. No push, PR action, protected merge or official execution is authorized by this draft.
