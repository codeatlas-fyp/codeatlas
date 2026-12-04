# C9 (unexplained change): rule versions

C9 is advisory. It can raise REVIEW and never blocks (`schema/policy.py` `_c9_is_advisory`). Every bundle records which C9 version it was evaluated with, so replay always uses the same version and an old verdict never changes.

| version | class | used for | behaviour |
|---|---|---|---|
| C9@1 | `C9UnexplainedChange` | bundles without a semantic run | flag a changed non-test function if no commit that touched it carries a Jira key, or if it is not a fused top-5 candidate for a criterion of that key |
| C9@2 | `C9SemanticRun` | bundles with a semantic run | same as C9@1 |
| C9@3 | `C9Advisory` | bundles with `c9_rule_version: "3"` | same, severity capped at review |
| C9@4 | `C9LabelledSuggestions` | bundles collected from this version on (`c9_rule_version: "4"`) | same decision as C9@3 except which files count as tests (see "How C9@4's test-file rule differs" below), plus: (1) test files are recognised by `schema.test_paths.is_test_path`; (2) when a function is explained by a semantic candidate whose criterion the gate did not accept, the SATISFIED message starts with `PROVISIONAL:` and names, for each such function, the criterion, fused rank, gate status and supporting commits; (3) supporting commits are only the touching commits that carry the selected criterion's own requirement key (a function touched by an SBX-4 commit and an SBX-7 commit, explained by an SBX-7 criterion, reports only the SBX-7 commit); (4) the evidence ids list every semantically explained function and its supporting commits, for accepted and unverified matches alike |

## What a C9 SATISFIED does and does not mean

A function counts as explained only if a commit that touched it carries the ticket key **and** it is a fused top-5 semantic candidate for a criterion of that ticket. The gate never auto-accepts (no accept threshold), so the semantic part is always an unverified suggestion: C9@4 says so in its message. A suggestion is never confirmed traceability. Abstained criteria never explain code (`evaluate/links.py` `usable_candidates`).

Known limitation: because a C9 SATISFIED can rest on an unverified suggestion, a wrong top-5 match can clear a C9 REVIEW and the overall verdict can be PASS. C9@4 discloses this (PROVISIONAL, shown next to the verdict in the application UI by `SemanticProvenance` in `frontend/src/main.tsx`); it does not prevent it. The regression test `test_v4_known_limitation_a_wrong_top5_match_still_satisfies_c9` (tests/unit/test_c9.py) pins this behaviour, so a change to it is noticed. C9@4 is an uncertainty-disclosure and provenance improvement, not a fix for semantic reliability. Requiring independently verified mappings before C9 can establish compliance is FYP-2 work. Counting only gate-accepted matches today would make C9 flag every keyed change, because the gate never accepts; it needs a gate redesigned on a held-out set first.

## Which code shares the test-file rule

`schema.test_paths.is_test_path` is the single implementation for C9@4 and for the case packets' `is_test` column (`scripts/prepare_case.py` `is_test_file` delegates to it and keeps no markers of its own). It lives in `schema` because `evaluate` may import only `schema` (import contract K1). C9@1-3 deliberately keep their original, looser patterns (no conftest.py) so old bundles replay unchanged. The exploratory semantic-retrieval branch (`feature/exploratory-notests`, not part of this change) has its own copy of the same rule in `analyze/test_paths.py`; if that branch is ever merged, it should import this one instead.

## How C9@4's test-file rule differs from C9@1-3

C9@1-3 lowercase the path and call it a test file if it contains `tests/`, `test_` or `_test.py` anywhere. C9@4 uses `schema.test_paths.is_test_path`: case-sensitive, backslashes read as `/`, and a test file is one whose file name starts with `test_`, or whose path contains `tests/`, `test/`, `/test_`, `_test.py` or `conftest.py`. Changed functions in test files are ignored by C9, so on these paths C9@4 can decide differently from C9@3:

| path (example) | C9@1-3 | C9@4 | why |
|---|---|---|---|
| `airflow/utils/latest_only.py`, `pkg/attest_signer.py`, `pkg/latest_utils/x.py` | test | not test | `test_` inside another word (old false positive, fixed) |
| `Tests/Foo.py`, `pkg/TEST_x.py`, `pkg/Fees_Test.py` | test | not test | C9@4 is case-sensitive (rare in Python repositories) |
| `pkg/test/helpers.py` | not test | test | `test/` folder (old false negative, fixed) |
| `pkg/conftest.py` | not test | test | pytest fixtures file (old false negative, fixed; AR-03) |
| `src/_pytest/fixtures.py`, `airflow/latest/x.py` | not test | test | any folder name ending in `test/` matches (new false positive, known) |

Paths such as `tests/unit/test_x.py`, `pkg/test_fees.py`, `pkg/fees_test.py` and `pkg/fees.py` are classified the same by both. The rule is the one the case packets' `is_test` column (and the exploratory retrieval runs) already used, so it was not changed to remove its own false positives; that would change the packets. `test_v4_test_file_rule_differs_from_v1_to_v3` (tests/unit/test_c9.py) pins this table, so any change to either rule is noticed.

The end-to-end test `test_v4_end_to_end_provisional_c9_alongside_an_overall_pass` runs the whole pipeline on a bundle where every governance rule passes and C9@4 rests only on an unverified suggestion: the verdict is PASS and C9 reads PROVISIONAL, with its supporting evidence.

In frozen runs (`collect-frozen`) no criteria are built, so C9 receives no candidates and flags every changed non-test function on a keyed commit.

## Which commits count as touching a function (collection, from 4 Dec 2026)

C9 reads `ChangedEntity.commit_shas`, which the pipeline fills at collection time. Up to `aefd533` every PR commit that touched a file was listed on **every** changed function in that file (`pipeline.py` `_commits_by_file`), so a keyed commit to `alpha()` made an unkeyed change to `beta()` in the same file look explained and hid a C9 finding (Saleha's finding CF1, R04 CA-21, audit finding TECH-001). New collections attribute each changed function only to the commits whose own diff (against their first parent, no context lines) changed that function, on either the removed or the added side (`_commits_by_entity`). The file's commit list is still used for unresolved (module-level) hunks. When no commit's own diff can be mapped to a function (a commit missing from the clone, a function renamed between commits), the function gets no commits: its attribution is unresolved, it is never given its file's commits, and the bundle's collection notes name it. C9 then treats it as having no keyed commit.

This is a collection change, not a rule change: no C9 version changed, and stored bundles replay with the commit lists they were collected with. Bundles collected before the change (all frozen V1 runs, the challenge run on `aefd533`) keep file-level attribution. Tests: `tests/integration/test_function_attribution.py`.
