# V2 candidate review summary

[verified by running] All28 readiness cases completed and replayed. Records schema-valid:28/28. Strict object preflight complete:28/28. Full suite:1342 passed; final quality gates pass. No authoritative run or governance scoring.

Evidence completeness: original V1 cohort18/18 now completed,16/18 with criteria/candidates (two no-key); full cohort28/28 completed,26/28 with criteria/candidates. V1 originally completed18/28 and had0 criteria-bearing cases. These are coverage measurements, not accuracy claims.

Current C1/C6:27 SATISFIED,3 VIOLATED,26 INSUFFICIENT_EVIDENCE over56 case/rule outcomes; no difference from fixed predictions. Final verdicts17 REVIEW,11 UNKNOWN. All18 V1 replay copies match. Challenge-only existing-run rescoring remains32/108 rules,7/12 verdict,5/12 overlap,4/12 exact; governance unscored.

## Cutoff determinations — candidate only

| Case | Determination | Criteria old -> candidate | Official packet |
|---|---|---|---|
| AF-03 | ESTABLISHED under stated timing rule |17 ->7|Unchanged; awaiting Areej|
| AF-R03 | ESTABLISHED under stated timing rule |1 ->1, text corrected|Unchanged; awaiting Areej|
| AR-05 | ESTABLISHED under stated timing rule |1 ->3|Unchanged; awaiting Areej|

Dossiers: evidence/cutoff-dossier/INDEX.md. Their determinations use source timing/structure only. Archive search hits from other issues are explicitly excluded; no claim of complete Jira history.

Blocked for authoritative release: packet/configuration/scoring-definition approvals and final merged develop SHA. C9@4 missing-attribution reproducer is disclosed for owner review; zero measured affected mapped functions in this cohort. New collection bytes differ intentionally through metadata, though replay/flag-off outcomes match.

Three next actions for Saleha: (1) send the local release index and dossiers to Areej for candidate/three-packet/definition/C9 disposition; (2) explicitly authorize publication of the two prepared local PR sets when ready; (3) after approved merges, pin develop, recheck its tree and request exact-SHA authoritative run/scoring approval. Nothing pushed.


## Pre-review squash and reproduction update

RELEASE-BLOCKING: Areej approval of patch25 squash evidence-acceptance contract. AR02 keys13798/14596 depend on it;11259 independently appears in branch/title. Refusing squash makes the actual loader reject AR02(exit4), with C1/C6 NOT RUN. The separate three-criterion11259-only projection is DERIVED, not a valid frozen collection. See evidence/squash-review.md and ar02-squash-refusal-sensitivity.json.

Original27 commits plus test-only patch28;17 topology/squash tests passed including wrong Closes, wrong content, extra file, actual conflict and rebase. Runtime unchanged from readiness b07af2a. Review HEAD d5a506c; fix HEAD e85589a. External helpers and committed governance release scorer are delivered in hashed tooling-review-v1.zip; REPRODUCTION.md provides hashes/path requirements. No posted PR or push exists. Exit2 means completed REVIEW/UNKNOWN, not process failure. Prediction matching is same-evidence internal consistency, not independent validation.
