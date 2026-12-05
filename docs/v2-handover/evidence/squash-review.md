# Squash contract review and AR02 refusal sensitivity

Patch25 (0c5ca5bd8ad6) introduces an explicit candidate squash contract, not ordinary two-parent merge handling. This contract changes which PR-body references are accepted and is RELEASE-BLOCKING pending Areej approval.

Existing negative tests in tests/integration/test_frozen_body_keys.py:
- test_body_only_key_without_merge_commit_corroboration_is_refused: body key missing from merge message.
- test_merge_commit_off_the_historical_base_is_refused: wrong base parent.
- test_body_key_rejects_inconsistent_merge_evidence, five parameters: wrong_second_parent; wrong_head; missing_parent; unrelated_merge; tampered_key. The wrong_head fixture also exercises loader consistency guards; it is not claimed as isolated squash-only proof.
- test_explicit_squash_corroboration_requires_pr_and_exact_merged_content[wrong_pr_number]: wrong Closes number.
- test_explicit_squash_corroboration_requires_pr_and_exact_merged_content[wrong_tree]: content mismatch.

Added in patch28, tests/integration/test_squash_negative_controls.py::test_squash_negative_controls:
- wrong_closes_number: explicit different Closes PR number.
- content_mismatch: changed blob content.
- extra_file: all expected content plus an unexpected file.
- conflicted_merge: divergent edits to the same line; assert libgit2 reports a genuine merge conflict before checking rejection.
- rebase: a two-step one-parent rebase sequence, whose final parent is not the expected base.

All17 combined topology/squash tests pass (evidence/squash-review-tests.xml). Existing positive controls cover ordinary merge, explicit squash, and independent-key loading despite refused body corroboration. Rebase support is not inferred from squash. The rebase negative establishes rejection of a sequence, not universal detection of an indistinguishable one-commit rebase/squash topology.

AR02 evidence: ARROW-11259 independently appears in historical branch and PR title, neither commit-scoped. ARROW-13798 and ARROW-14596 are PR-body-only and depend on the candidate squash rule. Criteria counts are3,3,2 respectively; current C1/C6 are SATISFIED/SATISFIED per key. These are observed candidate outcomes, not agreement against labels.

DERIVED NON-OFFICIAL refusal sensitivity (evidence/ar02-squash-refusal-sensitivity.json): disabling only the squash verifier causes the actual frozen loader to reject AR02, ConfigError exit4, because two frozen linked keys cannot be reproduced. No accepted bundle, no criteria output, C1/C6 NOT RUN. Do not present this as C1/C6 violations or zero-criterion predictions. An additional clearly conditional in-memory projection retains only independently linked ARROW-11259,3 criteria,C1/C6 SATISFIED. That projection bypasses the loader refusal and is not a valid frozen case collection, official result or score.

Runtime code is unchanged from readiness SHA b07af2a; new review SHA d5a506c adds only tests. Existing28 readiness records remain pinned to b07af2a. No recollection is necessary for this test-only change. New test commit is local, authored/committed by Saleha, no trailers. The original27 commits are retained and patch28 contains the added review tests.
