# V2 team review handover

Read [PHASE1_RELEASE_STATUS.md](PHASE1_RELEASE_STATUS.md) first for the current correction proposal and remaining gates.

Start with release-candidate/INDEX.md, ACCEPTANCE.md and REPRODUCTION.md. plan/ contains definitions/cohorts/predictions and issue tracking; decisions are under inbox/ and evidence/. results/ and outbox/ contain label-free readiness outputs, not official evaluation scores. config/ pins the preserved readiness configuration. tools/ contains review tooling; paths refer to Saleha's Windows machine and require reviewed remapping/new config hashes on another machine.

Merge order: application #62, #63, then fix PR; evaluator #11, then scorer-guard PR. Never merge frozen5 PR60. This docs branch adds files only and changes no runtime defaults. Approved: candidate readiness, D2 Option A, BM25, provisional official C9@4; C9@5 opt-in/unscored. Pending: squash contract approval, official3-case packet replacements, final configuration/definitions and authoritative run/scoring. No raw dossiers/archive/labels/stores are included; full dossiers remain private for the Project library.

Historical files are copied byte-for-byte and retain their own dates/claims; latest release-index addenda supersede old checkpoints. Private raw evidence is deliberately absent. The original D:/cf2check-work/docs contains preserved handoff inputs, so the new worktree is D:/cf2check-work/docs-v2-handover. Pinned code branches are unchanged.
