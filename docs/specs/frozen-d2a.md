# Frozen history timing, D2 option A

New collections mark history.timing_policy=notification-upper-bound-v1 and C1/C6@1-frozen6-d2a. Notification-only archive times bound the edit from above only, never proving post-commit ordering. Retained frozen evidence provides no independent event clock or validated interval, so archive C1/C6 abstain. REST completeness and event-time behavior remain unchanged. Timing provenance separates observed notification, verified edit, inferred interval and ordering confidence. No versions or lifecycle facts are stored.

Compatibility: stored schema-6 bundles without the timing_policy marker select the original C1/C6@1-frozen6 notification-margin rules; stored frozen4 bundles remain frozen4. Previous-D2 sensitivity is an explicitly DERIVED in-memory reevaluation with timing_policy removed, never a new official collection.
