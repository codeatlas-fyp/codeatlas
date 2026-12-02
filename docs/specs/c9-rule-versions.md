# C9 (unexplained change): rule versions

C9 is advisory. It can raise REVIEW and never blocks (`schema/policy.py` `_c9_is_advisory`). Every bundle records which C9 version it was evaluated with, so replay always uses the same version and an old verdict never changes.

| version | class | used for | behaviour |
|---|---|---|---|
| C9@1 | `C9UnexplainedChange` | bundles without a semantic run | flag a changed non-test function if no commit that touched it carries a Jira key, or if it is not a fused top-5 candidate for a criterion of that key |
| C9@2 | `C9SemanticRun` | bundles with a semantic run | same as C9@1 |
| C9@3 | `C9Advisory` | bundles with `c9_rule_version: "3"` | same, severity capped at review |
| C9@4 | `C9LabelledSuggestions` | bundles collected from this version on (`c9_rule_version: "4"`) | same decision as C9@3, plus: (1) test files are recognised by `schema.test_paths.is_test_path`, which also covers conftest.py; (2) when a function is explained by a semantic candidate whose criterion the gate did not accept, the SATISFIED message starts with `PROVISIONAL:` and names, for each such function, the criterion, fused rank, gate status and supporting commits; (3) supporting commits are only the touching commits that carry the selected criterion's own requirement key (a function touched by an SBX-4 commit and an SBX-7 commit, explained by an SBX-7 criterion, reports only the SBX-7 commit); (4) the evidence ids list every semantically explained function and its supporting commits, for accepted and unverified matches alike |

## What a C9 SATISFIED does and does not mean

A function counts as explained only if a commit that touched it carries the ticket key **and** it is a fused top-5 semantic candidate for a criterion of that ticket. The gate never auto-accepts (no accept threshold), so the semantic part is always an unverified suggestion: C9@4 says so in its message. A suggestion is never confirmed traceability. Abstained criteria never explain code (`evaluate/links.py` `usable_candidates`).

Known limitation: because a C9 SATISFIED can rest on an unverified suggestion, a wrong top-5 match can clear a C9 REVIEW and the overall verdict can be PASS. C9@4 discloses this (PROVISIONAL, shown next to the verdict in the application UI by `SemanticProvenance` in `frontend/src/main.tsx`); it does not prevent it. The regression test `test_v4_known_limitation_a_wrong_top5_match_still_satisfies_c9` (tests/unit/test_c9.py) pins this behaviour, so a change to it is noticed. C9@4 is an uncertainty-disclosure and provenance improvement, not a fix for semantic reliability. Requiring independently verified mappings before C9 can establish compliance is FYP-2 work. Counting only gate-accepted matches today would make C9 flag every keyed change, because the gate never accepts; it needs a gate redesigned on a held-out set first.

## Which code shares the test-file rule

`schema.test_paths.is_test_path` is the single implementation for C9@4 and for the case packets' `is_test` column (`scripts/prepare_case.py` `is_test_file` delegates to it and keeps no markers of its own). It lives in `schema` because `evaluate` may import only `schema` (import contract K1). C9@1-3 deliberately keep their original, looser patterns (no conftest.py) so old bundles replay unchanged. The exploratory semantic-retrieval branch (`feature/exploratory-notests`, not part of this change) has its own copy of the same rule in `analyze/test_paths.py`; if that branch is ever merged, it should import this one instead.

The end-to-end test `test_v4_end_to_end_provisional_c9_alongside_an_overall_pass` runs the whole pipeline on a bundle where every governance rule passes and C9@4 rests only on an unverified suggestion: the verdict is PASS and C9 reads PROVISIONAL, with its supporting evidence.

In frozen runs (`collect-frozen`) no criteria are built, so C9 receives no candidates and flags every changed non-test function on a keyed commit.
