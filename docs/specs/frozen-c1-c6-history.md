# Frozen C1/C6 from rebuilt requirement history (frozen6, TECH-006)

Status: **proposed**, draft PR #62 (https://github.com/codeatlas-fyp/codeatlas/pull/62), waiting for review
(TECH-006 Phase 6). Not part of the FYP-1 release. D1 to D4 below are the choices Areej approved on 4 Dec 2026.

## Why

`FrozenCutoffRule` (`-frozen4`) answers `INSUFFICIENT_EVIDENCE` for C1 and C6 on every frozen case, because a
cutoff snapshot alone does not show when the requirement was edited. Most frozen cases do keep the dated text
edits up to the cutoff. PR #60 (https://github.com/codeatlas-fyp/codeatlas/pull/60) proposed `-frozen5` to use
them. It ran the ordinary C1/C6 rule over the whole bundle and accepted a combined `VIOLATED` without checking
which key it came from. As a result, an edit on a key whose history was not rebuilt gave a false `VIOLATED`. The
Phase 1 audit (kept with the team's review records, not in this repository) reproduced it; the same scenario is
`test_pr60_unrebuilt_key_edit_never_makes_violated` in `tests/unit/test_frozen6_rule.py`.

## What changes

| Part | Behaviour |
|---|---|
| `codeatlas collect-frozen --frozen-history` | Opt-in. For each key, reads the summary/description edits up to the cutoff from the frozen issue (code ported from PR #60). The text they give at the cutoff must match `jira_<KEY>_at_cutoff.txt`, and the frozen issue's `source` must be `apache_mail_archive`, `jira_rest` or `jira_rest_cache` and equal the cutoff state's `source`; otherwise the history is `unavailable`. |
| What a frozen6 bundle stores for a key | Only (1) the dated text edits as ordinary `change_events` (`jira:<KEY>:history:<id>:<field>`), and (2) a schema-6 marker in `frozen_jira_cutoff[key]["history"]`: `status` (`rebuilt` or `unavailable` + `reason`), `source`, `changelog_complete` (from the frozen state file), `text_edits` (count), `chain_resolved` (every REST old value matched the text before it; `null` for the mail archive, whose emails carry no old value). A mail-archive edit keeps `from_value: null`: the email holds the new text only, and the old text is never filled in. |
| What it never stores | No `RequirementVersion` and no `LifecycleFacts` for a frozen key. Status, priority, assignee, approvals and labels at the cutoff are unknown, and the frozen-v4 rule that a frozen run never fabricates a historical requirement version still holds. The cutoff text stays the snapshot (`text`, `text_status`) exactly as in frozen4. |
| Web pages and API | A frozen6 key's edits are labelled as frozen history with an unknown author (the stored `actor_account_id` is null, which elsewhere means Jira automation), the requirement page says the history is partial (summary/description only; status, approvals, priority, assignee and labels are not part of it), and mail-archive times are called notification email times. The requirement API adds `change_events_provenance` (`partial_history`, `author: unknown`, `fields`, `time`). |
| Without the flag | Identical to before: no marker, no change events, frozen4 rules. Old bundles replay with the same verdict, hash and ruleset. |
| `FrozenHistoryRule` (`C1@1-frozen6`, `C6@1-frozen6`) | Chosen only when a bundle carries the schema-6 marker. C3, C4 and C8 stay frozen4. |
| Criteria, semantic ranking, C9, C2, C5, C7 | Unchanged. No requirement version is added, so `_criteria` sees exactly what a frozen4 run sees. |

**For other consumers of frozen evidence.** Verified cutoff text is `frozen_jira_cutoff[key]["text"]` with
`text_status` (`reconstructed` or `created_text_only`); it is present with or without the flag. Verified
historical edits are only the `change_events` of a key whose marker says `status: rebuilt`; anything else about
the lifecycle stays unknown. A consumer must not read a lifecycle or a version history out of either.

## Per-key rule

For each Jira key, the unchanged C1/C6 rule runs on an in-memory copy of the bundle that holds only that key's
work items and change events (all commits are kept). The C1/C6 rules need a facts entry to know the issue was
found, so the copy gets an empty `LifecycleFacts` (no status, approvals or labels); it is never stored, and C1/C6
read only its presence. The outcomes are combined after every key is
judged (`combine`: any VIOLATED, else any INSUFFICIENT, else SATISFIED).

| Key outcome | Only when |
|---|---|
| VIOLATED | The key's history was rebuilt and a dated summary/description edit **of that key** falls after the first commit (C1) or the last commit (C6). For a mail-archive key, the edit must be more than 10 minutes after the commit, because the archive time is when the notification email was sent (D2). |
| SATISFIED | The key's history was rebuilt, it has no such edit, `chain_resolved` is true, and its changelog is known to be complete: a REST copy whose frozen state says `changelog_complete: true`. The mail archive never gives SATISFIED (D1), and neither does a REST copy whose completeness is unknown (D3). |
| INSUFFICIENT_EVIDENCE | Everything else, with the reason: no or unavailable history, an unknown history source, edit events after the cutoff, non-text events in a text-only history, an event count that differs from the marker, stored versions or lifecycle facts for the key, or an unresolved old-value chain. |

**Decisions (approved by Areej, 4 Dec 2026).**
- D1: mail-archive history can support VIOLATED, never SATISFIED.
- D2: archive margin 10 minutes, provisional. An archive edit is dated by its notification email, which is sent
  after the edit, so an email within 10 minutes after the commit does not show the edit came after it. The
  value was proposed in the Phase 1 audit, before the Phase 5 dry run, and was not tuned on it: the only
  archive violation (AF-R03) is about four hours after the code. Boundary tests: an archived edit 5 or exactly 10
  minutes after the commit is INSUFFICIENT, 11 minutes is VIOLATED, and a REST edit inside the margin is still
  VIOLATED.
- D3: REST completeness must be recorded (`changelog_complete: true`) before SATISFIED; a dated edit can still
  prove VIOLATED without it.
- D4: keys found only in the PR body (AR-02) are a separate loader fix, outside TECH-006.

**Malformed frozen files.** A malformed timestamp in `jira_<KEY>.json` stops the whole case with a
`ConfigError`, as for every other frozen file, instead of making only that key INSUFFICIENT: a corrupt frozen
source is never evaluated. A well-formed issue whose history cannot be rebuilt (missing old text, text that does
not match the cutoff text, unknown source) makes only that key unavailable.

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

Read-only dry run on the 28 real frozen cases (27 run; AR-02 needs the separate PR-body key fix):

| Result | C1/C6 results | Cases |
|---|---|---|
| Decided, agrees with the reference | 30 | REST SATISFIED/SATISFIED: AR-01, AR-03, AR-04, AR-06, AR-07, AR-08, AR-R01, SP-02, SP-05, SP-06, SP-07, SP-08. VIOLATED/VIOLATED: AR-05 (REST), AF-R03 (archive). SP-01: C1 VIOLATED, C6 SATISFIED (REST). |
| False VIOLATED / unsupported SATISFIED | 0 / 0 | |
| Abstains | 24 | The other 10 Airflow cases (of 11; archive, D1) × 2, and SP-03, SP-04 (no key) × 2. |

frozen4 decides none of them. No other rule result, criterion, candidate or overall verdict changes, and every
bundle replays. The C1/C6 reference was derived from the same frozen changelogs (Labelling Guidelines v1 §4), so
agreement shows the rule is implemented as specified; it does not prove that a history is complete, which is why
D1 and D3 gate SATISFIED. SP-01's C1 violation rests on a REST edit 6.6 minutes after the first commit, so a
clock difference between git and Jira is a stated risk.
