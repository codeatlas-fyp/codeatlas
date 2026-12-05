# Acceptance A–J

Candidate readiness is complete; authoritative release is not approved. Every PASS is limited to the evidence stated.

| Condition | Disposition | Evidence |
|---|---|---|
| A | PASS | [verified by running/read from code] 28/28 collected, schema-valid, strict-preflight complete and replayed; results/matrix.json |
| B | PASS | [verified by running/read from code] Approved D2 A; 56 C1/C6 outcomes reconcile, no prediction differences; results/history-reconciliation.md; archive-chain-invariance.json |
| C | BLOCKED_OFFICIAL_INPUT_APPROVAL | [verified by running/read from code] Candidate text ESTABLISHED for all3; official packets unchanged; evidence/cutoff-dossier/INDEX.md; Areej must approve replacements |
| D | PASS | [verified by running/read from code] 28 complete preflights plus real incomplete negative control; no fabricated mapped-function attribution; evidence/cf2-negative-real.json |
| E | BLOCKED_REVIEW_DECISION | [verified by running/read from code] C9@4 synthetic missing-attribution limitation, zero affected mapped functions measured; evidence/c9-missing-attribution-reproducer.json; no silent version/policy change |
| F | PASS_SYNTHETIC_ONLY | [verified by running/read from code] Scorer identity/revision/policy/definition/denominator safeguards tested; evidence/w7-tests.xml; no real governance scoring |
| G | PASS_WITH_DECLARED_BYTE_CHANGE | [verified by running/read from code] Both SHAs/config pinned; 18 V1 replays and28 new replays match; SP02 flag-off outcomes/ruleset equal; newly collected metadata bytes intentionally differ |
| H | PASS | [verified by running/read from code] Original frozen evidence/official packets/reference/V1 unchanged; evaluator status35 hash unchanged; outbox/hygiene.md |
| I | PASS | [verified by running/read from code] 1342 full-suite tests; final quality checks and focused tests; final-suite-summary.json; final-quality-rechecks.json |
| J | BLOCKED_FINAL_APPROVAL | [verified by running/read from code] Candidate/definitions/three packets/C9 limitation require final owner review; no authoritative run approval |


## Mandatory squash-approval gate

RELEASE-BLOCKING: Areej must approve patch25 squash corroboration before official use. A (28-case coverage) and I (integration) are candidate measurements CONDITIONAL on this rule. J remains BLOCKED; B/F do not independently validate the new evidence-acceptance policy. Rejecting squash makes AR02 refused(exit4), C1/C6 NOT RUN, not mislabeled mismatches at the rule-execution stage. Conditional independent-key projection is DERIVED ONLY. evidence/ar02-squash-refusal-sensitivity.json and squash-review.md provide the distinction. Additional negative tests17/17 pass; source behavior unchanged, review test-only HEADs recorded in INDEX.
