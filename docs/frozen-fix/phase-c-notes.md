# Phase C: CF1 and CF2

The frozen collector enables strict Git-evidence preflight. Required commits and trees are read; required blobs are existence-checked, not content-verified. Missing evidence raises GitEvidenceIncomplete with exit 3 and prevents a completed bundle [measured in synthetic regression records]. Live collection retains its earlier tolerant default; that is a distinct scope.

The historical investigation identified 8 exposed V1 cases [measured]: AF-01, AF-04, AR-03, AR-07, SP-01, SP-05, SP-06 and SP-07. That investigation covered only cases V1 completed. It does not establish completeness of newly loadable cases.

CF1 replaces the file fallback with an empty list when no listed commit touched the path. Attribution remains path-keyed: an edit before a later rename is not followed to the renamed path. Function attribution and file-level attribution must be distinguished; C9 skips module-level changes.

Implementation: `collect/git/preflight.py`, `collect/git/repo.py`, `errors.py` and the collection pipeline. Tests: `test_git_preflight.py`, `test_file_attribution.py`, the frozen-fix regressions and existing function-attribution tests.

Acceptance requires both a fail-closed result on incomplete evidence and successful preflight on complete copied evidence. Pin presence alone is not a blob-completeness proof.
