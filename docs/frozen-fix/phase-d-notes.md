# Phase D: opt-in C9 v5

C9 v5 distinguishes explained, unexplained and undetermined changed functions. Missing attribution, missing criteria/ranking or missing explanation provenance can produce undetermined. A known touching commit without a requirement key remains unexplained.

Case outcomes: any determinate unexplained function produces VIOLATED/REVIEW; otherwise undetermined produces required INSUFFICIENT_EVIDENCE/UNKNOWN; all explained produces SATISFIED; no non-test function produces NOT_APPLICABLE. Unaccepted semantic suggestions remain PROVISIONAL, not confirmed traceability.

The new rule is selected only by a bundle recording version 5. The current default remains C9 v4. The integrator currently prefers v4 unless acceptance review demonstrates a correctness defect; v5 remains unscored.

The progress record reports 33 added tests and a total of 1,239 passing tests [measured, developer-reported; full suite not independently rerun for this pack]. Tests include `test_c9_v5.py`, real collection through synthetic repositories, missing provenance and missing-object scenarios.

The saved default-run digests match before/after Phase D on a single synthetic case, comparing `8b5150f` with `f851f29` [measured]. This does not prove equality with develop. Revision `bc3ca93` corrected the v5 preview encoding and added an ASCII assertion [measured from the diff].
