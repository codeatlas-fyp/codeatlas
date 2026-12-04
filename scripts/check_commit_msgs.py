"""Enforce the branch and commit rules in CONTRIBUTING.md (spec step 1, amendments A1 and A2).

Usage:
    python scripts/check_commit_msgs.py <base_ref> <head_ref> [branch_name]

Every non-merge commit subject in base..head must be a Conventional Commit:
`type(scope): message`, with type feat, fix, docs, chore, test or refactor and an optional
lowercase scope. A trailing `(#n)` is allowed, because GitHub adds the PR number to squash
commits. If branch_name is given, it must be develop or feature|fix|docs/<kebab-name>.

Grandfathered history: commits reachable from a commit in GRANDFATHERED were written before
this rule was enforced on their branch and are merged with their history unchanged (rewording
them would rewrite other members' commits). They are not checked. Every other non-merge commit
in the range, including every commit made after them, still is. A grandfathered commit that is
missing from the clone exempts nothing, so its history is checked like any other.
"""

import re
import subprocess
import sys

COMMIT_RE = re.compile(r"^(feat|fix|docs|chore|test|refactor)(\([a-z0-9-]+\))?: \S.*$")
BRANCH_RE = re.compile(r"^(develop|(feature|fix|docs)/[a-z0-9]+(-[a-z0-9]+)*)$")

# Team decision of 4 Dec 2026 (PR #61, option 2): the verified FYP-1 demo tree, PR #59's merge
# commit on integration/fyp1-verified, is merged into develop with its full history. Only that
# history is exempt. Add a commit here only with the team's approval in a reviewed pull request.
GRANDFATHERED = ("aefd533ab3f4b5881516304301ba85ac2a6716f2",)


def check_branch(name: str) -> str | None:
    """Return an error message if the branch name breaks the rule, else None."""
    if BRANCH_RE.match(name):
        return None
    return f"branch '{name}' must match feature|fix|docs/<kebab-name>"


def check_subject(sha: str, subject: str) -> str | None:
    """Return an error message if the commit subject is not a Conventional Commit, else None."""
    if COMMIT_RE.match(subject):
        return None
    return (
        f"commit {sha} '{subject}' must look like 'type(scope): message' "
        "with type feat, fix, docs, chore, test or refactor"
    )


def present(commits: tuple[str, ...]) -> list[str]:
    """The given commits that exist in the current clone."""
    found = []
    for sha in commits:
        result = subprocess.run(
            ["git", "cat-file", "-e", f"{sha}^{{commit}}"], capture_output=True, check=False
        )
        if result.returncode == 0:
            found.append(sha)
    return found


def main(argv: list[str], grandfathered: tuple[str, ...] = GRANDFATHERED) -> int:
    base, head = argv[0], argv[1]
    branch = argv[2] if len(argv) > 2 else None
    errors = []

    if branch is not None:
        errors.append(check_branch(branch))

    exempt = present(grandfathered)
    log = subprocess.run(
        [
            "git",
            "log",
            "--no-merges",
            "--format=%h %s",
            f"{base}..{head}",
            *(f"^{sha}" for sha in exempt),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    for line in log.splitlines():
        sha, _, subject = line.partition(" ")
        errors.append(check_subject(sha, subject))

    for sha in exempt:
        print(f"::notice::history reachable from {sha[:7]} is grandfathered and not checked")
    found = [error for error in errors if error is not None]
    for error in found:
        print(f"::error::{error}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
