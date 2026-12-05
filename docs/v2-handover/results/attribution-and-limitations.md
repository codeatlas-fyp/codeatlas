# Attribution and remaining limitations

[verified by running] All28 strict preflights, collections and replays pass. No mapped changed function has empty commit_shas. CF1/file/function attribution synthetic regressions pass; the fallback to all PR commits remains removed. Missing attribution is never backfilled. PR-body keys explain no commit/function.

[read from code; verified by synthetic reproducer] C9@4 calls a mapped function with empty attribution VIOLATED with an all-zero-commits/no-key message. It conflates missing attribution with known unkeyed commits; evidence/c9-missing-attribution-reproducer.json. No mapped readiness function has this state, so no affected real case is demonstrated. Recommendation: separately approve a versioned evidence-aware policy. C9@5 stays unscored; C9@4 unchanged.

[verified by running] AR04 contains two renames but zero mapped changed functions. The pre-rename path limitation is not exercised by a mapped function here; general rename correctness is not established. Module/unmapped changes remain skipped by C9, a declared design limitation.

[verified by running] Flag-off SP02 candidate/develop outcomes and ruleset are equal. All18 V1 bundles replay identically. New collection bytes intentionally differ through source/hash/provenance metadata; full byte identity to develop is not claimed.

[read from code] Custom challenge cohorts require an explicit policy; no unnecessary bypass was added. Governance V2 entrypoint is governance_release.py. Published V1 scoring remains unchanged. Official scoring definitions, packets and execution await approval.
