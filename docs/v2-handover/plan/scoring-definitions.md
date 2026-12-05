# Governance V2 scoring definitions

DEFINITION FIXED BEFORE SCORING

Primary agreement uses the full eligible cohort denominator, retaining missing, refused, failed and invalid runs as mismatches. Report the original V1 18-case cohort separately from all 28 governance cases; quote published V1 6/18 as published, never a newly reproduced result. Completed-only agreement is secondary context.

Rule level: decided means SATISFIED or VIOLATED; abstained means INSUFFICIENT_EVIDENCE; NOT_APPLICABLE is separate. Use the frozen estimability and reference-projection policy without alteration. Primary rule agreement denominator includes every reference-eligible case/rule, including failed or invalid predictions. Missing/invalid outputs are no-result, never silently dropped. Reference-side exclusions are reported with reasons and raw counts.

Verdict level: decided means PASS, FAIL or REVIEW; abstained means UNKNOWN. Primary verdict agreement uses every reference-eligible cohort member including failed/refused/invalid runs. Secondary agreement among decided outputs uses matching decided outputs divided by all decided outputs; coverage is decided divided by the full eligible denominator. Failed/refused/invalid runs are not decided. Use the existing scorer Wilson 95% interval (z=1.96) for every proportion. Zero denominators are not estimable, never zero or one by convention.

No-key cases remain in coverage and use the existing reference projection and rule-estimability policy. Report rule NOT_APPLICABLE counts separately from decided and abstained. Keep challenge and governance cohorts separate. Original artifacts are immutable. These definitions are approved for implementation and synthetic verification; final wording and authoritative scoring require Areej sign-off.
