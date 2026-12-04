# Frozen C1/C6 from rebuilt requirement history (frozen6, TECH-006)

Status: **proposed**, waiting for Areej's design review (TECH-006 Phase 6). Not part of the FYP-1 release.

## Why

`FrozenCutoffRule` (`-frozen4`) answers `INSUFFICIENT_EVIDENCE` for C1 and C6 on every frozen case, because a
cutoff snapshot alone does not show when the requirement was edited. Most frozen cases do keep the dated text
edits up to the cutoff. PR #60 (https://github.com/codeatlas-fyp/codeatlas/pull/60) proposed `-frozen5` to use
them. It ran the ordinary C1/C6 rule over the whole bundle and accepted a combined `VIOLATED` without checking
which key it came from. As a result, an edit on a key whose history was not rebuilt gave a false `VIOLATED`. The
Phase 1 audit has the details (`TECH-006_Phase1_Audit.md`).

## What changes

| Part | Behaviour |
|---|---|
| `codeatlas collect-frozen --frozen-history` | Opt-in. For each key, rebuilds summary/description up to the cutoff from the frozen issue (code ported from PR #60). The rebuilt text at the cutoff must match `jira_<KEY>_at_cutoff.txt`. Writes a schema-6 marker into `frozen_jira_cutoff[key]["history"]`: `status` (`rebuilt` or `unavailable` + `reason`), `source`, `changelog_complete` (from the frozen state file), `text_edits`. |
| Without the flag | Identical to before: no marker, no versions, no change events, frozen4 rules. Old bundles replay with the same verdict, hash and ruleset. |
| `FrozenHistoryRule` (`C1@1-frozen6`, `C6@1-frozen6`) | Chosen only when a bundle carries the schema-6 marker. C3, C4 and C8 stay frozen4. |
| Criteria, semantic ranking, C9, C2, C5, C7 | Unchanged. Rebuilt history is used for C1/C6 only, so a frozen6 run builds the same criteria (none) and candidates as a frozen4 run. |

## Per-key rule

For each Jira key, the unchanged C1/C6 rule runs on a bundle that holds only that key's work items, change
events, versions and lifecycle facts (all commits are kept). The outcomes are combined after every key is
judged (`combine`: any VIOLATED, else any INSUFFICIENT, else SATISFIED).

| Key outcome | Only when |
|---|---|
| VIOLATED | The key's history was rebuilt and a dated summary/description edit **of that key** falls after the first commit (C1) or the last commit (C6). For a mail-archive key, the edit must be more than 10 minutes after the commit, because the archive time is when the notification email was sent (D2). |
| SATISFIED | The key's history was rebuilt, it has no such edit, its version chain is resolved, and its changelog is known to be complete: a REST copy whose frozen state says `changelog_complete: true`. The mail archive never gives SATISFIED (D1), and neither does a REST copy without a recorded length (D3). |
| INSUFFICIENT_EVIDENCE | Everything else, with the reason: no or unavailable history, edit events after the cutoff, non-text events in a text-only history, an event count that differs from the rebuilt history, missing lifecycle facts, or an unresolved version chain. |

D1 to D3 are the Phase 1 recommendations. They are open until Areej confirms them. D4: keys found only in the PR
body (AR-02) are a loader change, outside TECH-006.

## Tests

- `tests/unit/test_frozen6_rule.py` uses the real C1/C6 rules. It covers a complete history; edits before,
  during and after the implementation; edits after the cutoff; several keys with mixed completeness; a verified
  violation next to an unverifiable key; PR #60's exact false-VIOLATED scenario; missing, inconsistent and
  conflicting changelogs; selection; determinism; and frozen4 compatibility.
- `tests/integration/test_frozen6.py` runs `collect-frozen --frozen-history` on a synthetic v4 case (REST and
  archive). It checks the cutoff text cross-check, that a run without the flag is the frozen4 run, that only C1
  and C6 change, and that the results replay.

## Evaluation (Phase 5)

Run frozen4 and frozen6 on the same frozen cases. Report the verdict changes per case and rule against the
adjudicated reference (`silver-reference-fyp1-v1`), separately from every frozen4 result. Never pool the two.
