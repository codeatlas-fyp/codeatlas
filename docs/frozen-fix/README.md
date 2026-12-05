# Frozen pipeline fix context

The fix connects validated historical cutoff text to criteria and ranking, protects Git evidence completeness, and distinguishes missing C9 evidence. It comes from `feature/frozen-requirements-c9`, local only for now, head `bc3ca93` [measured]. Nothing in this fix is merged. Nothing here is the official V2 until Areej approves. V2 has not run.

How to read these files:
- README.md: scope, status and waiting decisions.
- 00-problem-and-baseline.md: published V1 diagnosis and limitations.
- phase-a-notes.md: failing-first regression tests.
- phase-b-notes.md: cutoff criteria, provenance and extractor evidence.
- phase-c-notes.md: CF1 attribution and CF2 completeness safeguards.
- phase-d-notes.md: opt-in evidence-aware C9 and its limits.
- evaluation-status.md: measured smoke/scout evidence and pending checks.
- v2-plan-and-decisions.md: acceptance conditions and remaining decisions.

Five decisions await Areej:
1. Freeze flags and cutoff criteria: which validated fixes enter the documented official configuration?
2. Merge path and develop SHA: approve the integration route and one final revision.
3. Extractor version: decide historical correctness, including superseded archive text and packet/ID effects.
4. Run records: decide the official location and scoring owner; existing evidence stays unchanged.
5. Open history-review evidence: B2 and the archive chain_resolved confirmation remain open items with Yusra.

No reference scoring is performed here. Private evidence and local run stores are excluded. Historical measurements are attributed; predictions and open decisions are identified.
