# Live evaluations: how the pull request's commits are checked

In live mode the worker fetches two refs from GitHub into the managed repository cache
(`integrations/repositories.py`): the PR's base branch (`refs/heads/<base_ref>`) and the PR head
(`refs/pull/<N>/head`). It then checks them against the `base_sha` and `head_sha` GitHub reported
for the pull request when the evaluation was submitted.

| Check | Rule | When it fails |
|---|---|---|
| Head | The fetched PR head must equal `head_sha` exactly. | `sha_mismatch`: "The pull request changed while it was being prepared. Refresh the PR list and retry." |
| Base | `base_sha` must be on the base branch: the fetched branch tip, or an ancestor of it. | `base_not_in_history`: "The pull request's base commit is no longer on `<base_ref>`. Update the branch on GitHub and refresh." |

The base branch moves on in a working team, and GitHub does not change a pull request's
`base.sha` when it does. Requiring the branch tip to equal `base_sha` (the earlier rule) refused
every open pull request as soon as anyone merged to the base branch. Now a base branch that has
moved ahead is accepted. The evaluation still uses `base_sha` exactly, never the newer tip, and
the bundle's collection notes say so, for example:

> Base branch main has 2 newer commits than the pull request's base; evaluated against the PR's
> recorded base `<base_sha>`.

A `base_sha` that is no longer in the branch's history (a force-push or rewritten history) is
refused with `base_not_in_history`; updating the pull request's branch on GitHub gives it a base
on the current branch. The Run page shows the message and a "Refresh pull requests" link
(`/api/evaluation-stages` maps the code to `refresh_prs`). No other check is changed: both
commits must still resolve in the fetched snapshot, and the size and time limits still apply.

Frozen cases (`codeatlas collect-frozen`) do not use this path.
