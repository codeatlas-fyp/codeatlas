# Guarded V2 evaluator and challenge scorer fixes

This branch BUILDS ON codeatlas-eval PR #11, current reviewed base3d0b5e042995fbcef56e6e231f0787ae0c0ee28c, targeting its resulting scorer lineage. It is not a replacement for PR #11 and preserves Yusra's commits. Local correction commit8f09dc8 remains unpushed.

Challenge corrections: reject unknown manifest categories; preserve missing/malformed run records as full-denominator mismatches while refusing publishable invalid identities/revisions/policies. Keep separate verdict agreement, deciding-rule overlap and exact-set measures. Original published artifacts remain unchanged; derived challenge rescoring is explicitly revisioned.

Governance: add governance_release.py as a separate guarded V2 entrypoint. Validate exact cohort/case identity, application/evaluator revisions, policy hashes and fixed scoring-definition hash before reading references. Full denominator is primary; original18/full28 separate, decided/coverage/completed-only secondary, with Wilson intervals. Published V1 scorer behavior stays unchanged.

Validation:54 tests and41 subtests using synthetic governance fixtures and authorized challenge-only rescoring. No real governance scoring. Authoritative scoring and final definitions still require Areej approval. Tools/configuration reproduction is in the hashed local package documented in REPRODUCTION.md; nothing has been pushed or posted.
