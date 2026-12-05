"""Fail-closed check that the local clone holds every git object the analysis reads (CF2).

Reads commit and tree objects only. Every blob is checked with the object database's
existence test (`odb.exists`) and never read, and no git command is run: libgit2 does not
fetch, so a partial (blobless) clone cannot fetch a missing object over the network here.

The object set is the one the collection reads (frozen-fix design note, section 6a):

* every PR commit, its first parent, both root trees, every subtree that differs between
  them, and the blob on both sides of every changed entry (all file types; a mode-only
  change or an exact rename is read too, because generating the patch reads both sides);
* the same for the merge-base..head diff;
* at the PR base: the trees on each CODEOWNERS path up to the first one that is a file, and
  that file; every tree and every file under the ADR folder; the policy file;
* at head: every tree, and every file whose path ends in `.py` (the code corpus).

A gitlink (submodule) entry is never read, so it is never required. A root PR commit has no
first-parent diff (the analysis skips it); it is reported in `root_commits`, not as missing.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass

import pygit2

from codeatlas.errors import MissingGitObject

_FULL_SHA = re.compile(r"[0-9a-f]{40}")

PR_COMMIT = "PR commit"
PR_PARENT = "first parent of PR commit"
PR_DIFF = "PR commit diff"
CHANGE_DIFF = "merge-base..head diff"
GOVERNANCE = "governance at base"
CORPUS = "code at head"


@dataclass(frozen=True)
class GitEvidenceCheck:
    """What the preflight found: every missing object, and the PR commits that are roots."""

    missing: tuple[MissingGitObject, ...]
    root_commits: frozenset[str]


class _Checker:
    def __init__(self, repo: pygit2.Repository) -> None:
        self.repo = repo
        self.missing: set[MissingGitObject] = set()
        self.roots: set[str] = set()
        self._exists: dict[str, bool] = {}

    def result(self) -> GitEvidenceCheck:
        return GitEvidenceCheck(tuple(sorted(self.missing)), frozenset(self.roots))

    # ---- existence and the only reads (commits and trees) ----

    def exists(self, oid: str) -> bool:
        if oid not in self._exists:
            self._exists[oid] = bool(_FULL_SHA.fullmatch(oid)) and self.repo.odb.exists(oid)
        return self._exists[oid]

    def require(self, kind: str, oid: str, commit: str, path: str, needed_for: str) -> bool:
        if self.exists(oid):
            return True
        self.missing.add(MissingGitObject(commit, path, kind, oid, needed_for))
        return False

    def commit(self, oid: str, for_commit: str, needed_for: str) -> pygit2.Commit | None:
        if not self.require("commit", oid, for_commit, "", needed_for):
            return None
        obj = self.repo.get(oid)
        return obj if isinstance(obj, pygit2.Commit) else None

    def tree(self, oid: str, commit: str, path: str, needed_for: str) -> pygit2.Tree | None:
        if not self.require("tree", oid, commit, path, needed_for):
            return None
        obj = self.repo.get(oid)
        return obj if isinstance(obj, pygit2.Tree) else None

    def root_tree(
        self, commit: pygit2.Commit, for_commit: str, needed_for: str
    ) -> pygit2.Tree | None:
        return self.tree(str(commit.tree_id), for_commit, "", needed_for)

    # ---- what the analysis reads ----

    def diff(
        self,
        old: pygit2.Tree | None,
        new: pygit2.Tree | None,
        commit: str,
        needed_for: str,
        prefix: str = "",
    ) -> None:
        """Both sides of every entry a tree-to-tree diff reports (as patches read them)."""
        old_entries = {str(e.name): e for e in old} if old is not None else {}
        new_entries = {str(e.name): e for e in new} if new is not None else {}
        for name in sorted(old_entries.keys() | new_entries.keys()):
            before, after = old_entries.get(name), new_entries.get(name)
            if (
                before is not None
                and after is not None
                and before.id == after.id
                and before.filemode == after.filemode
            ):
                continue  # unchanged: the diff does not look inside it
            path = f"{prefix}{name}"
            sub_old = self._side(before, commit, path, needed_for)
            sub_new = self._side(after, commit, path, needed_for)
            if sub_old is not None or sub_new is not None:
                self.diff(sub_old, sub_new, commit, needed_for, f"{path}/")

    def _side(
        self, entry: pygit2.Object | None, commit: str, path: str, needed_for: str
    ) -> pygit2.Tree | None:
        """Require one side of a changed entry; return it when it is a tree to descend into."""
        if entry is None or entry.type_str == "commit":  # absent, or a gitlink (never read)
            return None
        if entry.type_str == "tree":
            return self.tree(str(entry.id), commit, path, needed_for)
        self.require("blob", str(entry.id), commit, path, needed_for)
        return None

    def walk(
        self,
        tree: pygit2.Tree,
        commit: str,
        needed_for: str,
        wanted: Callable[[str], bool],
        prefix: str = "",
    ) -> None:
        """Every tree under `tree`, and every file whose path `wanted` accepts."""
        for entry in tree:
            path = f"{prefix}{entry.name}"
            if entry.type_str == "tree":
                sub = self.tree(str(entry.id), commit, path, needed_for)
                if sub is not None:
                    self.walk(sub, commit, needed_for, wanted, f"{path}/")
            elif entry.type_str == "blob" and wanted(path):
                self.require("blob", str(entry.id), commit, path, needed_for)

    def lookup(
        self, root: pygit2.Tree, path: str, commit: str, needed_for: str
    ) -> pygit2.Object | None:
        """The entry at `path` (as `commit.tree[path]` finds it), requiring the trees on the way."""
        parts = path.strip("/").split("/")
        tree = root
        walked = ""
        for name in parts[:-1]:
            walked = f"{walked}{name}"
            if name not in tree:
                return None
            entry = tree[name]
            if entry.type_str != "tree":
                return None
            sub = self.tree(str(entry.id), commit, walked, needed_for)
            if sub is None:
                return None
            tree = sub
            walked += "/"
        return tree[parts[-1]] if parts[-1] in tree else None

    def read_file(self, root: pygit2.Tree, path: str, commit: str, needed_for: str) -> bool:
        """What `LocalRepo.file_bytes(commit, path)` reads; True if it returns the file."""
        entry = self.lookup(root, path, commit, needed_for)
        if entry is None:
            return False
        kind = {"blob": "blob", "tree": "tree"}.get(entry.type_str, "commit")
        self.require(kind, str(entry.id), commit, path, needed_for)  # file_bytes loads it
        return kind == "blob"

    # ---- the stages ----

    def pr_commit(self, sha: str) -> None:
        commit = self.commit(sha, sha, PR_COMMIT)
        if commit is None:
            return
        if not commit.parent_ids:
            self.roots.add(sha)  # no first-parent diff to read
            return
        parent = self.commit(str(commit.parent_ids[0]), sha, PR_PARENT)
        if parent is None:
            return
        self.diff(
            self.root_tree(parent, sha, PR_DIFF), self.root_tree(commit, sha, PR_DIFF), sha, PR_DIFF
        )


def check_commit_diff(repo: pygit2.Repository, sha: str) -> GitEvidenceCheck:
    """The objects of one PR commit's first-parent diff (what attribution reads for it)."""
    checker = _Checker(repo)
    checker.pr_commit(sha)
    return checker.result()


def check_git_evidence(
    repo: pygit2.Repository,
    *,
    commits: Iterable[str],
    base_sha: str,
    merge_base_sha: str,
    head_sha: str,
    codeowners_paths: Iterable[str],
    adr_folder: str,
    policy_path: str,
) -> GitEvidenceCheck:
    """Every object a pull-request collection reads; see the module docstring."""
    checker = _Checker(repo)
    for sha in sorted(set(commits)):
        checker.pr_commit(sha)

    merge_base = checker.commit(merge_base_sha, head_sha, CHANGE_DIFF)
    head = checker.commit(head_sha, head_sha, CHANGE_DIFF)
    head_tree = None if head is None else checker.root_tree(head, head_sha, CHANGE_DIFF)
    if merge_base is not None and head_tree is not None:
        mb_tree = checker.root_tree(merge_base, head_sha, CHANGE_DIFF)
        if mb_tree is not None:
            checker.diff(mb_tree, head_tree, head_sha, CHANGE_DIFF)

    base = checker.commit(base_sha, base_sha, GOVERNANCE)
    base_tree = None if base is None else checker.root_tree(base, base_sha, GOVERNANCE)
    if base_tree is not None:
        for path in codeowners_paths:
            if checker.read_file(base_tree, path, base_sha, GOVERNANCE):
                break  # the analysis stops at the first CODEOWNERS file it finds
        folder = checker.lookup(base_tree, adr_folder, base_sha, GOVERNANCE)
        if folder is not None and folder.type_str == "tree":
            adr_tree = checker.tree(str(folder.id), base_sha, adr_folder, GOVERNANCE)
            if adr_tree is not None:
                prefix = f"{adr_folder.strip('/')}/"
                checker.walk(adr_tree, base_sha, GOVERNANCE, lambda _: True, prefix)
        checker.read_file(base_tree, policy_path, base_sha, GOVERNANCE)

    if head_tree is not None:
        checker.walk(head_tree, head_sha, CORPUS, lambda path: path.endswith(".py"))
    return checker.result()
