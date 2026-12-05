# Problem and historical baseline

Published governance V1 used revision `bd13777`, frozen contract v4, BM25-only retrieval and C9 v3. Cases used the evidence cutoff at PR merge.

Published results: 18/28 real cases ran and 10 were refused [measured, published]. The completed verdicts were 14 REVIEW and 4 UNKNOWN [measured, published]. Published verdict agreement was 6/18; 56/59 rule mismatches were structural [measured, published; quoted, not recomputed here]. These describe the frozen runner's limitations, not general system accuracy. The sandbox challenge is a separate cohort.

Diagnosis:
- F1: cutoff text was stored but the frozen path skipped requirement-version reconstruction, leaving criteria and candidates empty.
- F2: required frozen-rule abstentions made PASS unreachable for keyed cases.
- F3: C9 treated missing candidates as unexplained changes.
- F4: loader refusals restricted coverage.
- F5: Jira wiki lists could collapse into a single criterion (TECH-017).
- F6: missing Git objects could silently remove commit attribution (CF2).
- F7: a file-level fallback attributed every PR commit to an untouched path (CF1).
- F8: historical Jira evidence remained partial (TECH-006).
- F9: the snapshot lacked explicit retained text-source/fingerprint metadata; manifest integrity checks already existed.

Source: the published governance V1 report and the frozen-pipeline investigation. Baselines and existing reference answers remain unchanged.
