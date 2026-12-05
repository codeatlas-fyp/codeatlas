# Reproduction delivery and hashes

No new PR exists: nothing is pushed. governance_release.py is committed locally in evaluator8f09dc82d745077241d8f52a86cb77fa682d862e and delivered in eval-pr/01-8f09dc82d745.patch. run_official.py and recheck_after_merge.py are external session tools, not repository commits or posted PRs. They and required sibling imports are now delivered in tooling-review-v1.zip with internal/external per-file manifests. The archive has no raw source, bundle or labels. It contains case-ID cohorts and configuration paths/hashes only.

Areej should extract to a NEW scratch folder, verify every MANIFEST.json file hash, and inspect the pinned source/patch series before execution. Do not extract over the frozen dataset. Tools currently use Saleha's Windows CA/EV/P/WK paths; another machine requires an explicit path remap, a newly frozen config/runner hash, matching private inputs and dependency environment. This package does not pretend those inputs or absolute paths are portable. The config points at historical readiness SHA b07af2a, whereas review HEAD d5a506c adds tests only. Check src/dependency diff is empty before treating readiness evidence as applicable.

Authoritative reproduction is a fresh approved run, not a forced resume of finished readiness. AUTHORITATIVE_COMMANDS.md supplies isolated-Python bootstraps and exact approval-file gates; fill the future approved merged SHA/config only after merge/tree review. The package does not grant official execution approval or supply the private dataset. No real governance scoring was performed for this review.

File SHA-256 values:

- `C:\Users\4STAR\Documents\cf2check\phasee\tools\run_official.py` — `3e557ff12c7a212b89904e7fabc766238c845ed94dad80350a92061c2f777bec`
- `C:\Users\4STAR\Documents\cf2check\phasee\tools\recheck_after_merge.py` — `b9fd642b2819b72c36532708391471a2051e5f06dc6077e75e47fe398741d49b`
- `D:\cf2check-work\eval-integration\scripts\governance_release.py` — `8611bcd2754a61af62b96cbacc7b7708aefc74d7f7800a63caea04de810c6d0e`
- `C:\Users\4STAR\Documents\cf2check\phasee\plan\governance28.csv` — `ef8788115ec9436755f8197ff82c02c3e30b21923dfe0efb32e010a1007a8f7d`
- `C:\Users\4STAR\Documents\cf2check\phasee\plan\original18.csv` — `66a74961ed21b63bee01933e7a503ce8f0c2fbdc0966f20704328ed32dfa5346`

Package `C:\Users\4STAR\Documents\cf2check\phasee\release-candidate\tooling-review-v1.zip` — SHA-256 `00d317eb0a3531408c8dc52c4905a9029bbb69f9dca29a3af73cf7237b4d7611`.
External manifest SHA-256 `9da5dbad37f0179985a1ff68d08bbed346a3707daa2f07132ac19cff936e58e5`.
