# Phase A: failing-first regression evidence

Revision `5cd6d8f` introduced focused synthetic regressions for wiki-list collapse, silent missing-object handling and the all-commits fallback. A complete-attribution guard accompanied them. Initial strict expected failures were removed as their fixes landed [measured in the progress record].

Primary file: `tests/integration/test_frozen_fix_xfail.py`.

Named scenarios include:
- `test_tech017_each_jira_wiki_bullet_is_its_own_criterion`
- `test_cf2_missing_blob_of_a_pr_commit_fails_closed`
- `test_cf1_no_silent_fallback_to_all_commits_for_an_untouched_file`
- `test_attribution_with_complete_commits_lists_only_the_touching_commit`

Fixtures are synthetic repositories and invented requirement text. They do not copy private case evidence. The tests establish specific failure modes; they do not establish real-case accuracy or complete integrated acceptance. Candidate test execution will be reported separately [predicted].
