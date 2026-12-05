# Synthetic frozen cutoff evidence (frozen fix, criteria from cutoff text)

Nothing in this folder or in `tests/frozen_cutoff_builder.py` comes from a real case: no
`sources/`, packet, contributor name, email or Jira URL is copied. Keys use the `SBX` prefix and
module names are invented.

`tests/frozen_cutoff_builder.py` writes, into a test's `tmp_path`, the two contract-v4 files
`FrozenJira.fetch_cutoff_snapshot` reads for a key:

- `sources/jira_<KEY>_at_cutoff.txt`: a header (`key`, `source: synthetic`, `cutoff`,
  `reconstruction_status`, `reconstruction_note`), a `---` line, then the requirement text
  (title line, blank line, description). Unavailable statuses have an empty body.
- `sources/jira_<KEY>_state_at_cutoff.json`: the same key and cutoff, `status_category`
  unavailable, and status/priority/assignee/resolution all `unavailable` with no value.

`snapshot(...)` then reads those files back through the real loader method, so tests get exactly
what a frozen run stores in `frozen_jira_cutoff[key]`.

Default text (`WIKI_TEXT`): a title, an intro line ending in `:`, and three ` * ` items naming
`pkg.mod.alpha`, `pkg.mod.beta` and `pkg.mod.gamma`, the Jira wiki list shape behind TECH-017.
Variants used by the tests: `created_text_only`, `unverifiable` (empty body), an empty
`reconstructed` body, and a snapshot dict marked invalid.
