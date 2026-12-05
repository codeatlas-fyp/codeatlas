"""Error types and their exit codes (spec §5, §7.8, §15; step-3 spec "Errors").

§7.8 and §15 name the same errors differently; the §7.8 names are the classes and the §15 names
are aliases. Missing evidence is data, not an exception: it becomes UNKNOWN or UNRESOLVED.
"""

from collections.abc import Iterable
from dataclasses import dataclass


class CodeAtlasError(Exception):
    """Base for every CodeAtlas error. `exit_code` is what the CLI exits with."""

    exit_code: int = 4


class CollectionError(CodeAtlasError):
    """Jira or GitHub failed. Raised by collectors; nothing above `collect/` sees httpx errors."""

    exit_code = 3

    def __init__(
        self, source: str, *, status: int | None, retryable: bool, detail: str = ""
    ) -> None:
        self.source = source
        self.status = status
        self.retryable = retryable
        message = f"{source} request failed"
        if status is not None:
            message += f" with HTTP {status}"
        if detail:
            message += f": {detail}"
        super().__init__(message)


class SourceUnavailable(CollectionError):
    """The source could not be reached at all (network error, timeout, retries exhausted)."""


class HistoricalCutoffUnavailable(CollectionError):
    """Current source data cannot be safely treated as a submission-time snapshot."""

    code = "historical_source_changed"

    def __init__(self) -> None:
        super().__init__(
            "jira", status=None, retryable=False, detail="historical snapshot unavailable"
        )


@dataclass(frozen=True, order=True)
class MissingGitObject:
    """One git object the analysis must read that the local clone does not have (CF2).

    Names the object, never its content: the kind ("commit", "tree" or "blob"), its id, the
    commit it was needed for, the path in that commit ("" for a commit or a root tree) and
    the stage that needs it.
    """

    commit: str
    path: str
    kind: str
    oid: str
    needed_for: str

    def describe(self) -> str:
        where = f" at {self.path}" if self.path else ""
        return f"{self.kind} {self.oid[:12]}{where} (commit {self.commit[:12]}, {self.needed_for})"


class GitEvidenceIncomplete(CollectionError):
    """Git objects the analysis must read are missing from the local clone (CF2, exit 3).

    Raised before analysis when strict git evidence is on, so no bundle is written. Lists
    every missing object, not only the first.
    """

    def __init__(self, missing: Iterable[MissingGitObject], detail: str = "") -> None:
        self.missing = tuple(sorted(set(missing)))
        message = "evidence incomplete"
        if self.missing:
            shown = "; ".join(m.describe() for m in self.missing)
            message += (
                f": {len(self.missing)} object(s) the analysis reads are missing from the "
                f"local clone: {shown}"
            )
        if detail:
            message += f" ({detail})"
        super().__init__("git", status=None, retryable=False, detail=message)


class ConfigError(CodeAtlasError):
    """Invalid policy, identity map or settings."""

    exit_code = 4


class EvidenceValidationError(CodeAtlasError):
    """Evidence fails schema validation, or a store operation would leave it inconsistent."""

    exit_code = 4


class ReplayMismatchError(CodeAtlasError):
    """A stored bundle or verdict does not match what its bytes recompute to (tampering)."""

    exit_code = 5


EvidenceInvalid = EvidenceValidationError
ReplayMismatch = ReplayMismatchError
