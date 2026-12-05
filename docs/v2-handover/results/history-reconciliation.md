# Historical C1/C6 reconciliation

[verified by running] Final application b07af2a; every current result from the completed stored bundles, no labels read.

- Original report: 25 runnable keyed cases x 2 = 50 outcomes; 30 decided. Across all 27 runnable cases x 2 = 54 outcomes: 30 decided +24 abstentions. AR02 contributed two not-run rows in the 28-case/56-row CSV. Those are rule outcomes, not case verdict counts.
- Derived previous-D2 reevaluation of the final bundles, excluding AR02: {"INSUFFICIENT_EVIDENCE": 24, "VIOLATED": 5, "SATISFIED": 25} over 54 outcomes; keyed subset {"INSUFFICIENT_EVIDENCE": 20, "VIOLATED": 5, "SATISFIED": 25} over 50.
- Current approved D2 A, all28: 27 SATISFIED +3 VIOLATED +26 INSUFFICIENT_EVIDENCE =56. Thirty decided outcomes. AR02 now adds two SATISFIED case-level aggregates over its three independent keys. AF-R03 changes two old notification-only violations to insufficient evidence.
- Current final case verdicts: 17 REVIEW and11 UNKNOWN. More decided rules do not mean more PASS.

B2: SATISFIED as independent reproduction of predicted-outcome table and reconciliation, not label agreement. The old notification-only AF-R03 claim is superseded by approved D2 A. Archive chain_resolved null consumer/in-memory checks: SATISFIED, all11 archive cases unchanged with None/True/False. Source-based REST completeness is not independent proof of perfect history.
