# Areej's verdict on the frozen-fix decisions (5 Dec 2026, received about 14:05 PKT)

Source: Areej's reply to the 5-decision message, pasted by Saleha. Tag [C].

1. **Provisional V2 configuration approved:** frozen-history ON, cutoff criteria ON, strict Git checks, C9@4. The extractor version stays subject to the AF-R03 review. The selected configuration must be explicit and reproducible.
2. **Candidate first.** Validate a frozen candidate commit first. After the PRs are reviewed and merged in the proposed order (#62, #63, then the fix PR), the authoritative run uses the resulting pinned develop SHA. If the merged tree differs from the validated candidate, repeat the affected integration checks.
3. **AF-R03 `was:` block.** Investigate. If it is confirmed superseded text wrongly treated as an active criterion, a targeted extractor fix is allowed and the affected derived packets are regenerated. Document the criterion ID changes and check reference compatibility. Do not modify the frozen source dataset or the adjudicated labels. A known correctness defect is not retained just to keep 0.1.0 compatibility.
4. **Official run records** go outside the frozen dataset, use the existing schema where possible, and carry the exact commit SHA, configuration, versions and evidence references. Saleha handles scoring after checking the records against the scorer.
5. **Frozen-history is enabled for readiness testing.** The two outstanding #62 checks (Yusra's per-case dry-run table B2, and `chain_resolved = null` for archive history changing no verdict) must be resolved before the authoritative run. Yusra is unavailable: determine whether someone else can reproduce and independently verify them, and record the evidence rather than treating them as satisfied.

No additional exploratory runs. When these are resolved: a concise readiness report with the proposed final configuration, remaining blockers and the exact authoritative run command. The authoritative run is approved separately.

Consequence for earlier notes: the hidden options `--cutoff-criteria` and `--frozen-history` may now appear in the V2 configuration by Areej's decision. `--c9-rule-version 5` and every other hidden option stay out of official runs.
