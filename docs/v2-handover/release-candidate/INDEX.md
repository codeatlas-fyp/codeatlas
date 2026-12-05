# CodeAtlas V2 candidate handover

READINESS COMPLETE; CANDIDATE ONLY; NOT AUTHORITATIVE; GOVERNANCE NOT SCORED.

## 1. Branches, draft PRs and exact revisions

Published for review only; NOT MERGED. Application fix PR #64: https://github.com/codeatlas-fyp/codeatlas/pull/64 (base develop; merge after #62 then #63). Docs PR #65: https://github.com/codeatlas-fyp/codeatlas/pull/65 (base develop; new docs files only). Evaluator guards PR #12: https://github.com/codeatlas-fyp/codeatlas-eval/pull/12 (stacked on PR #11 branch fix/challenge-scorer-full-denominator; merge after #11).

Pinned published application fix head e85589ab518078c65815ea57195b837b974a578b. Pinned published evaluator head8f09dc82d745077241d8f52a86cb77fa682d862e. Review candidate d5a506c adds only test patch28 relative to readiness b07af2a; candidate/fix final trees match. The28 readiness records remain pinned to b07af2a and have not been relabeled. Both pinned publication branches are unchanged.

Docs first commit b2d797d7747c099cb6bf2ca68b2eef38c8a312de; a separate docs-only link update follows because PR URLs are assigned only after the first branch push. No history was amended or rewritten. All draft PRs have no requested reviewers/labels and are not merged. Raw dossiers remain private.

Docs quality: ruff/format PASS after unchanged scripts were packaged as .py.txt; all5 import contracts PASS. Docs-base mypy timed out at180s and240s without a type-error result; this is NOT a passing check. Readiness code quality/full-suite evidence belongs to the separately pinned application candidate. See review-publication.json. Audit under Saleha's revised reserved-domain/classified-credential policy PASS for all3 branches; local trial merges PASS.

## 2. Issue dispositions

plan/issue-register.csv covers57 ownership/review/context/acceptance entries. PR60 frozen5 is excluded; its mixed-key regression is retained. PR62 per-key semantics preserved with versioned D2 A. PR63 ordinary topology tightened and explicit squash content/PR relationship contract added. Yusra attribution preserved.

## 3. Corrections and tests

1342 full-suite tests passed, zero failure/error/skip; final ruff/format/mypy rechecks pass; import contracts passed. Focused D2, extractor/source, topology/squash/C9 and scorer checks are under evidence/. The full checker initially caught lint/type issues, corrected with passing rechecks; initial failures remain preserved. No test result is a claim of historical ground truth.

## 4. Timestamp and extractor decisions

Approved D2 A records notification as an upper bound only, unknown edit ordering for archive. New C1/C6 frozen6-d2a; previous marker behavior reproducible. Three cutoff dossiers at evidence/cutoff-dossier/INDEX.md establish candidate text under Areej's timing rule; AF03 17->7, AFR03 1->1 changed text, AR05 1->3. All regenerated packets remain private and unofficial pending explicit approval. Exact-source hashes, all retrieved issue messages including after-cutoff, false-hit exclusions, before/after text and occurrence-aware mapping are supplied. No reference outcomes read.

## 5. Configuration and versions

config/run-config.v2-resume-3.json is the final runner configuration; original and runner-only resume configurations are retained. Source SHA/tree/flags/inputs/algorithms unchanged through runner schema corrections. BM25 only, C9@4, history/cutoff on, criteria@0.2.1 candidate, strict preflight. Definitions, predictions, package versions, dependencies and case/policy hashes pinned. See config manifest and per-case provenance for exact original configuration used by each case. No collection was repeated because of validator corrections.

## 6. Git completeness and attribution

All28 pass strict preflight after246 missing intermediate objects were fetched only into D: copies. Negative control uses real SP02 commits with missing trees/blobs, fails pipeline and produces no completed bundle. No mapped changed function has empty attribution. AR04 rename limitation and module/unmapped scope are explicit in results/attribution-and-limitations.md.

## 7. Per-case results and cohorts

results/matrix.json and matrix.csv contain all28, criteria/key, candidates, C1/C6 source/ordering provenance, C9, rule outcomes, insufficient reasons, verdict/hash/replay. All28 completed:17 REVIEW,11 UNKNOWN. 26 keyed cases have criteria/candidates. V1 original18 vs full28 evidence completeness is separate; V1 had18 completions and0 criteria cases. V2 has18/18 and28/28 completions,16/18 and26/28 criteria cases (two no-key cases). No governance agreement/precision/recall computed.

## 8. Scorer validation

54 tests and41 subtests passed on guarded scorers. Challenge-only rescoring of existing runs (not new runs) reproduces32/108 rules,7/12 verdict,5/12 overlap,4/12 exact, output under rescoring/challenge-8f09dc82d745. Governance V2 guarded entrypoint governance_release.py; no real governance reference scoring. Full denominator primary, completed-only/decided/coverage secondary; definition hash fixed before challenge rescoring. Custom challenge policy bypass was not introduced: unsupported configurations fail closed.

## 9. Compatibility and replay

All18 historical V1 copies and all28 new bundles replay identically. SP02 flag-off candidate/develop outcomes/ruleset equal. New collection byte identity to develop is not claimed: source/hash/provenance metadata intentionally differs. Derived previous-D2 comparison changes AFR03 only; archive null-chain alternatives do not change current outcomes. See results/ and variants/d2-previous/.

## 10. Authoritative commands and gates

AUTHORITATIVE_COMMANDS.md gives isolated-Python templates, approval file requirements and G1-G11 checks. Exact merged develop SHA is intentionally unknown until approved merges. Recheck merged tree with tools/recheck_after_merge.py; identical/different-tree paths tested. No approval file created, no authoritative run executed. Templates require the approved SHA and newly frozen config, not guessed values.

## 11. Output and reproduction

Private stores D:/cf2check-work/stores/v2-main; records readiness/v2-main; final matrix/results under phasee/results; dossier raw messages under phasee/evidence/cutoff-dossier/raw. Tooling under phasee/tools. V1 replay copies D:/cf2check-work/compatibility-v1. No private store/source data is in new commits. Patch series and PR descriptions remain local.

## 12. Limitations and approvals

Release-blocking: Areej approval for candidate configuration/definitions, all3 official derived packet replacements and authoritative evaluation/scoring; final merged develop SHA and merged-tree rechecks. Review decision: C9@4 synthetic missing-attribution defect (no measured mapped-case impact); recommendation versioned evidence-aware follow-up, never silently change official C9. Accepted disclosed limitations: source-based completeness is not independent history proof, archive search not exhaustive, path-based rename scope, unmapped/module C9 skip, provisional BM25 semantic suggestions. No tuning to labels. Abstentions are valid.

## 13. Acceptance

ACCEPTANCE.md gives A-J PASS/BLOCKED with evidence. This is a complete readiness handover for review, not an approval to merge or score. outbox/ui-results.json is machine-readable label-free results; outbox/review-summary.md is the concise owner summary; outbox/hygiene.md records immutability and clean local trees.


## Pre-review corrections: squash approval, tool delivery and result meaning

**RELEASE-BLOCKING: explicit Areej approval of the new squash corroboration contract (patch25).** Two AR02 keys depend on it. evidence/squash-review.md lists every negative test and the DERIVED refusal sensitivity; no labels/scoring. The original27 commits remain, plus test-only patch28. Current review application HEAD d5a506c0c1fdb38ce2d1617ba58095e76f70579c; fix-branch HEAD e85589ab518078c65815ea57195b837b974a578b. Runtime src/dependency content is identical to readiness b07af2a; records retain their original SHA. Full1342 suite evidence is historical; the17 targeted tests cover the added test-only change. Do not relabel old records with the new SHA.

Exit2 means **REVIEW or UNKNOWN**, a completed evaluation requiring review/unknown verdict, not a process failure. CLI maps PASS0,FAIL1,REVIEW/UNKNOWN2,collection error3,invalid evidence/config4. A valid bundle/verdict and schema are still required; exit2 alone proves no completion. All28 readiness records had exit2 and valid bundles.

Prediction agreement is **internal consistency with the same loader/history evidence and policy logic**, not independent validation, held-out accuracy, or reference-label agreement. No claim of independent historical correctness follows from56/56 prediction checks.

run_official.py and recheck_after_merge.py were external uncommitted helpers, not delivered in a posted PR. governance_release.py is locally committed in evaluator8f09dc8, not posted. All three and dependencies are now in a hashed review package; see REPRODUCTION.md for path requirements and reproduction limits.

- `C:\Users\4STAR\Documents\cf2check\phasee\tools\run_official.py` — SHA-256 `3e557ff12c7a212b89904e7fabc766238c845ed94dad80350a92061c2f777bec`
- `C:\Users\4STAR\Documents\cf2check\phasee\tools\recheck_after_merge.py` — SHA-256 `b9fd642b2819b72c36532708391471a2051e5f06dc6077e75e47fe398741d49b`
- `D:\cf2check-work\eval-integration\scripts\governance_release.py` — SHA-256 `8611bcd2754a61af62b96cbacc7b7708aefc74d7f7800a63caea04de810c6d0e`
- `C:\Users\4STAR\Documents\cf2check\phasee\plan\governance28.csv` — SHA-256 `ef8788115ec9436755f8197ff82c02c3e30b21923dfe0efb32e010a1007a8f7d`
- `C:\Users\4STAR\Documents\cf2check\phasee\plan\original18.csv` — SHA-256 `66a74961ed21b63bee01933e7a503ce8f0c2fbdc0966f20704328ed32dfa5346`
- `C:\Users\4STAR\Documents\cf2check\phasee\release-candidate\tooling-review-v1.zip` — SHA-256 `00d317eb0a3531408c8dc52c4905a9029bbb69f9dca29a3af73cf7237b4d7611`
