# V2 acceptance plan and decisions

The integrator's direction supersedes the earlier exploratory run matrix. The final pipeline must incorporate validated correctness fixes, rather than leave them disabled only to preserve prior outputs.

Acceptance conditions:
- Every real case loads or has a justified exclusion.
- Corrected historical evaluation (TECH-006) is exercised.
- CF2 rejects missing Git evidence and accepts complete evidence.
- Cutoff-text and extractor decisions follow historical correctness.
- C9 attribution remains grounded in evidence.
- The frozen configuration and results are reproducible, with the original completed cohort and full eligible cohort reported separately.

Plan: hydrate copies of all source repositories; combine PRs #62/#63 and the code branch in a local-only candidate; run existing checks and a bounded set of targeted cases; map evidence to the conditions; present the proposed documented/default configuration and blockers. Existing records are reused. No authoritative full run starts before the decision and configuration freeze.

Open decisions include archive previous-value text, derived packet/ID changes, required history-review evidence, C9 treatment of unknown attribution, the approved integration revision and ownership/location of official scoring. The local candidate is never pushed. This documentation branch is the only authorized publication.
