# D2 archive timing decision required

Status: BLOCKED pending Areej policy approval. No D2 behavior changed.

[read from code] D:/cf2check-work/eval-integration/scripts/jira_archive.py:188 assigns history.created from the archive email epoch. D:/cf2check-work/candidate/src/codeatlas/evaluate/rules/frozen_history.py:148 permits a violation when that notification time exceeds the commit by ten minutes. Notification delay has no established upper bound in the inspected frozen evidence.

[verified by running] evidence/amend2-notification-reproducer.json evaluates the actual integrated C1/C6 rules with notification-only events. At notification minute 31, with commits at minutes 10 and 20, both rules return VIOLATED despite no verified edit-event time. The same retained evidence is compatible with an edit before minute 10 and delayed notification; therefore ordering is not proven. Boundary minutes 19,20,21,30,31 are recorded. This is a reproducer of the defect, not a passing correctness test.

[read from source] AF-R03 jira_AIRFLOW-6101.json histories contain only archive_mid, created, items; items contain field and toString. No independent edit timestamp is retained. The archive metadata has message IDs, counts and permalink, not an edit-event clock. This finding is limited to retained frozen evidence; the raw external mail headers have not been independently inspected.

Proposed policy for approval: notification-only archive changes cannot establish post-commit ordering. Return INSUFFICIENT_EVIDENCE unless independent edit-event time or a validated event interval proves the edit is strictly after the relevant commit. Preserve observed notification time, verified event time (nullable), inferred interval (nullable), and ordering confidence separately. Keep archive no-SAT rule, REST completeness and per-key isolation. Do not infer a finite maximum delivery delay from ten minutes.

Expected impact [not verified by real-case run]: AF-R03 C1/C6 would become INSUFFICIENT_EVIDENCE rather than the old VIOLATED claim. Other ten archive cases already abstain; REST results should remain unchanged. On the old 27-case cohort this predicts 28 decided and 26 abstentions, not the old 30 and 24. AR02 and final integrated totals require fresh verification, not arithmetic passed off as measurement. Overall verdict effects are not verified. Frozen reference labels remain unchanged.

Decision requested: approve the conservative ordering rule above, or supply independently timestamped edit evidence and an approved alternative. No official run, scoring, input replacement or label change is authorized by this proposal.
