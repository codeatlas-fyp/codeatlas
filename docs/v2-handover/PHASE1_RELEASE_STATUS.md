# Phase 1 release status — 5 December 2026

This addendum supersedes historical readiness claims where they differ. It is a proposal for review, not permission to merge, run the authoritative evaluation or score. Final integration gates and remote publication are pending.

## D1–D8 and B2

D1: retain the approved notification-upper-bound timing policy (D2 Option A). Archive notification time is not independently established edit time.

D2: retain the narrow squash contract: exact base parent, matching Closes number, conflict-free three-way merge identical to the recorded tree. A single-commit rebase can be observationally equivalent. PR-body keys remain PR-level evidence and do not become function-level C9 attribution. Release approval remains conditional on the documented contract.

D3: propose explicit C9@6, which preserves C9@4 ranking and suggestion semantics but treats mapped non-test changed occurrences with empty commit attribution as required insufficient evidence. A known violation still dominates a mixed missing-attribution case. C9@4 remains the code default; C9@5 stays selectable and unscored. The API selector correction forwards the stored D2a marker, including the AF-R03-shaped regression. The four legacy rule files must remain byte-identical.

D4: AF-03, AF-R03 and AR-05 stay excluded from criterion-dependent metrics. A source-controlled hashed mandatory exclusion cannot be overridden by an allow entry. No criterion metrics are invented, and no labels are carried forward. AF-03 ac1–ac6 carry-forward is a proposal only, requiring criterion text and evidence-context verification and Areej's approval. A single-labeller result is a draft.

D5: the committed Git blobs at silver-reference-fyp1-v1 are the reference byte authority. Working-tree line endings are not new reference decisions. Preserve the immutable tag, source evidence, reference labels, original packets, cohorts and V1 results.

D6: proposed merge order is application #62, #63, #64; evaluator #11, #12. Never merge frozen5 PR #60. Docs PR #65 provides context and changes no runtime defaults. No merge has been authorized here. Evaluator #11 and descendants remain on merge hold pending the privacy decision. Report #11's draft state as found.

D7: the correction binds immutable reference blobs, case.yaml, LABELS_STALE status/content, authoritative original packet bytes, scope, cohort and definition hashes, and exact application/evaluator revisions. Policy-file binding and real-input manifest checks are required before release. Keep reference eligibility, V2 estimability and criterion compatibility separate. Failed or refused runs remain in the eligible denominator. Protect original V1 output paths. No real-reference scoring is authorized.

D8: TECH-003 remains a limitation: PROVISIONAL semantic suggestions are heuristics, not confirmed traceability. C9@6 does not change that heuristic.

B2: existing per-case readiness reports describe evidence coverage and outcomes; they are not accuracy scores. Exit code 2 with status ok means REVIEW/UNKNOWN, not a process failure.

## Correct counts and open traceability

SP-06 has 635 flagged occurrences and 493 unique entities: 419 functions/methods plus 74 classes. AF-R02 has 64 flagged occurrences and 47 unique methods. Neither occurrence counts nor entity counts are independent rule outcomes: there is one C9 result per bundle. The current scope includes mapped classes and repeated occurrences.

SP-03 and SP-04 have no Jira keys: criterion extraction was not invoked. Their unused extractor metadata default is not evidence that an old splitter processed their text.

The original TECH-006 fixture evidence and the 29-key inventory remain open traceability items. Implementation tests are distinct evidence and do not establish the missing original inventory. Readiness has 17 REVIEW, 11 UNKNOWN, 0 PASS and 0 FAIL; these are not precision or recall.

## Proposed final configuration

Explicit criteria@0.2.1, C9@6, D2a timing, frozen-history enabled, cutoff criteria enabled, strict Git evidence enabled, BM25 only. Code default criteria remains 0.1.0. AUTHORITATIVE_COMMANDS.md still contains placeholders; the eventual merged develop SHA does not exist until merges complete. Do not treat the preserved C9@4 readiness config as the new final config or relabel its records.

## Verification status

Proven-path focused reruns: 54 evaluator tests and 164 application tests passed locally. Full suites, policy binding, real-input checks, all-case criteria pickup, 18 V1 and 28 V2 final-head replays, scratch merge simulation, CI and remote head checks remain pending. No claim of final readiness is made.
