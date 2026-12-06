"""Read-only access to stored bundles, shared by the JSON API and the web pages (spec §7.6).

Nothing here writes, collects or calls Jira, GitHub or a model: every answer comes from
`<bundle_dir>/<bundle_hash>/{bundle,verdict}.json` written by the CLI or CI.
"""

import re
import threading
from collections import Counter, OrderedDict
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from codeatlas.bundle.hashing import verdict_hash
from codeatlas.bundle.replay import replay
from codeatlas.bundle.store import BUNDLE_FILE, VERDICT_FILE, load_bundle, load_verdict
from codeatlas.errors import CodeAtlasError, ReplayMismatchError
from codeatlas.evaluate.links import bundle_links
from codeatlas.evaluate.rules import default_rules, has_frozen_history, ruleset_version
from codeatlas.evaluate.rules.frozen_history import history_marker
from codeatlas.evaluate.verdict import decide, run_rules
from codeatlas.schema import CheckResult, EvidenceBundle, TraceLink, Verdict, VerdictValue

_HASH_RE = re.compile(r"^[0-9a-f]{64}$")

ErrorCode = Literal["case_not_found", "requirement_not_in_case", "bundle_corrupt", "internal_error"]
_STATUS: dict[ErrorCode, int] = {
    "case_not_found": 404,
    "requirement_not_in_case": 404,
    "bundle_corrupt": 422,
    "internal_error": 500,
}


class CaseError(Exception):
    """An API error with the single error shape of spec §7.6."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        details: dict[str, str] | None = None,
        status: int | None = None,
    ):
        super().__init__(message)
        self.code: ErrorCode = code
        self.message = message
        self.details = details or {}
        self.status = status or _STATUS[code]

    def body(self) -> dict[str, object]:
        return {"error": {"code": self.code, "message": self.message, "details": self.details}}


class _Out(BaseModel):
    model_config = ConfigDict(frozen=True)


TitleSource = Literal["requirement_version", "cutoff_text"]
Origin = Literal["frozen", "live", "fixture", "unknown"]

# Shown next to a title that is not a requirement version's summary (UI audit 2.2).
TITLE_NOTES: dict[TitleSource, str] = {"cutoff_text": "summary at cutoff"}
# Where a stored case's evidence came from (UI audit 2.3); the pages and React print these.
ORIGIN_LABELS: dict[Origin, str] = {
    "frozen": "Frozen historical (offline)",
    "live": "Live",
    "fixture": "Fixture (sandbox)",
    "unknown": "Origin not recorded",
}
_SOURCE_MODE_NOTE = "explicit source mode: "


class Findings(_Out):
    """Check results counted the way the case list shows them."""

    PASS: int = 0
    FAIL: int = 0
    REVIEW: int = 0
    UNKNOWN: int = 0


class CaseSummary(_Out):
    bundle_hash: str
    repo: str | None
    pr_number: int | None
    keys: list[str]
    verdict: VerdictValue | None  # None when the bundle is corrupt
    evaluated_at: datetime | None  # the bundle's collected_at
    title: str | None
    # requirement_version: the newest version's summary; cutoff_text: the first line of the
    # frozen cutoff snapshot (frozen bundles rebuild no versions); null: no title recorded.
    title_source: TitleSource | None
    title_note: str | None  # TITLE_NOTES[title_source], e.g. "summary at cutoff"
    author_login: str | None
    findings: Findings
    corrupt: bool
    error: str | None
    # frozen: the bundle holds a frozen Jira cutoff snapshot; live / fixture: the source mode the
    # evaluation recorded; unknown: neither (never guessed from the repository name).
    origin: Origin
    origin_label: str  # ORIGIN_LABELS[origin]


class Case(_Out):
    summary: CaseSummary
    bundle: EvidenceBundle
    verdict: Verdict


class ReplayOutcome(_Out):
    bundle_hash: str
    stored_verdict_hash: str | None
    recomputed_verdict_hash: str | None
    match: bool
    refused: bool  # True when the bundle or verdict failed its integrity check
    message: str
    limitations: list[str] = Field(default_factory=list)


def check_hash(bundle_hash: str) -> None:
    """Only 64 lowercase hex characters can name a case, so a path can never escape the store."""
    if not _HASH_RE.match(bundle_hash):
        raise CaseError("case_not_found", f"no case {bundle_hash!r}")


def evaluate_stored(bundle: EvidenceBundle, bundle_hash: str) -> Verdict:
    """The replay evaluator: the same steps as `pipeline.evaluate_bundle`.

    `api` cannot import `pipeline`, because `pipeline` imports `collect` (contract K2). A unit
    test checks both give identical verdicts on every fixture bundle.
    """
    rules = default_rules(
        legacy_c5="pr_author_login" not in bundle.model_fields_set,
        complete_file_inventory="changed_files" in bundle.model_fields_set,
        semantic_run=bundle.semantic_run is not None,
        evidence_aware_c9=bundle.c9_rule_version == "5",
        attribution_aware_c9=bundle.c9_rule_version == "6",
        advisory_c9=bundle.c9_rule_version == "3",
        labelled_c9=bundle.c9_rule_version == "4",
        frozen_cutoff=bundle.frozen_jira_cutoff is not None,
        frozen_history=has_frozen_history(bundle),
        conservative_frozen_timing=any(
            isinstance(snapshot, dict)
            and isinstance(snapshot.get("history"), dict)
            and snapshot["history"].get("timing_policy") == "notification-upper-bound-v1"
            for snapshot in (bundle.frozen_jira_cutoff or {}).values()
        ),
    )
    results = run_rules(rules, bundle, bundle_links(bundle))
    value = decide(results)
    version = ruleset_version(rules)
    return Verdict(
        value=value,
        results=results,
        ruleset_version=version,
        bundle_hash=bundle_hash,
        verdict_hash=verdict_hash(bundle_hash, version, results, value),
    )


def findings(results: list[CheckResult]) -> Findings:
    counts: Counter[str] = Counter()
    for result in results:
        if result.outcome == "SATISFIED":
            counts["PASS"] += 1
        elif result.outcome == "VIOLATED":
            counts["FAIL" if result.severity == "block" else "REVIEW"] += 1
        elif result.outcome == "INSUFFICIENT_EVIDENCE" and result.required:
            counts["UNKNOWN"] += 1
    return Findings(**counts)


def _title(bundle: EvidenceBundle) -> tuple[str | None, TitleSource | None]:
    """The case title and where it came from.

    The summary of the newest version of the first key that has one. A frozen bundle rebuilds no
    versions, so it falls back to the first non-empty line of the first key's cutoff text.
    """
    keys = sorted({item.key for item in bundle.work_items})
    for key in keys:
        versions = sorted((v for v in bundle.versions if v.key == key), key=lambda v: v.version_no)
        if versions and versions[-1].summary:
            return versions[-1].summary, "requirement_version"
    snapshot = (bundle.frozen_jira_cutoff or {}).get(keys[0]) if keys else None
    text = snapshot.get("text") if isinstance(snapshot, dict) else None
    if isinstance(text, str):
        line = next((line.strip() for line in text.splitlines() if line.strip()), None)
        if line:
            return line, "cutoff_text"
    return None, None


def source_mode(bundle: EvidenceBundle) -> str | None:
    """The source mode the evaluation recorded in its notes ("live" or "fixtures"), or None."""
    modes = {
        note.removeprefix(_SOURCE_MODE_NOTE)
        for note in bundle.collection_notes
        if note.startswith(_SOURCE_MODE_NOTE)
        and note.removeprefix(_SOURCE_MODE_NOTE) in {"live", "fixtures"}
    }
    return next(iter(modes)) if len(modes) == 1 else None


def origin(bundle: EvidenceBundle) -> Origin:
    if bundle.frozen_jira_cutoff is not None:
        return "frozen"
    mode = source_mode(bundle)
    return "live" if mode == "live" else "fixture" if mode == "fixtures" else "unknown"


def _author(bundle: EvidenceBundle) -> str | None:
    """Use recorded PR identity; preserve historical display for legacy bundles."""
    if "pr_author_login" in bundle.model_fields_set:
        return bundle.pr_author_login
    names = Counter(c.author_login or c.author_email for c in bundle.commits)
    if not names:
        return None
    return sorted(names.items(), key=lambda item: (-item[1], item[0]))[0][0]


def _summary(bundle_hash: str, bundle: EvidenceBundle, verdict: Verdict) -> CaseSummary:
    title, title_source = _title(bundle)
    where = origin(bundle)
    return CaseSummary(
        bundle_hash=bundle_hash,
        repo=bundle.change.repo,
        pr_number=bundle.change.pr_number,
        keys=sorted({item.key for item in bundle.work_items}),
        verdict=verdict.value,
        evaluated_at=bundle.collected_at,
        title=title,
        title_source=title_source,
        title_note=TITLE_NOTES.get(title_source) if title_source else None,
        author_login=_author(bundle),
        findings=findings(verdict.results),
        corrupt=False,
        error=None,
        origin=where,
        origin_label=ORIGIN_LABELS[where],
    )


def _corrupt(bundle_hash: str, error: str) -> CaseSummary:
    return CaseSummary(
        bundle_hash=bundle_hash,
        repo=None,
        pr_number=None,
        keys=[],
        verdict=None,
        evaluated_at=None,
        title=None,
        title_source=None,
        title_note=None,
        author_login=None,
        findings=Findings(),
        corrupt=True,
        error=error,
        origin="unknown",
        origin_label=ORIGIN_LABELS["unknown"],
    )


# Summary cache for `list_cases` (UI audit 2.1). Loading and hash-checking every ~10 MB bundle
# on every call made the list take 10-24 s on 33 real cases. Bundles are hash-addressed and
# never rewritten, so a summary stays valid while both files keep their size and modification
# time. Any change to either file (a tampered byte included) misses the cache, and the bundle
# is loaded and verified again. The stamp is taken before loading, so a file that changes while
# it is read is verified again on the next call.
_Stamp = tuple[int, int, int, int]
_SUMMARIES: dict[tuple[str, str], tuple[_Stamp, "CaseSummary"]] = {}
_SUMMARIES_LOCK = threading.Lock()


def _stamp(folder: Path) -> _Stamp | None:
    try:
        bundle, verdict = (folder / BUNDLE_FILE).stat(), (folder / VERDICT_FILE).stat()
    except OSError:
        return None
    return (bundle.st_size, bundle.st_mtime_ns, verdict.st_size, verdict.st_mtime_ns)


# The last few loaded cases, for the tabs of the case being viewed (UI audit 4b). Opening one
# tab of a ~7 MB bundle called view, replay, links and semantic runs, and each loaded and
# hash-checked the bundle again (~0.7 s each; ~26 MB once loaded). Same rule as the summaries:
# a case is reused only while both files keep their size and modification time, and a bundle
# that fails its check is never kept. Replay never uses it: it always reads the files again.
_CASE_LIMIT = 4
_CASES: "OrderedDict[str, tuple[_Stamp, Case]]" = OrderedDict()


def clear_summary_cache() -> None:
    """Forget every cached summary and loaded case (tests)."""
    with _SUMMARIES_LOCK:
        _SUMMARIES.clear()
        _CASES.clear()


class CaseStore:
    """Read-only view of a bundle store folder."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def _summary_of(self, folder: Path) -> CaseSummary:
        """The case-list summary of one folder, from the cache while its files are unchanged."""
        stamp = _stamp(folder)
        key = (str(folder.resolve()), folder.name)
        with _SUMMARIES_LOCK:
            cached = _SUMMARIES.get(key)
        if stamp is not None and cached is not None and cached[0] == stamp:
            return cached[1]
        try:
            summary = self.get(folder.name).summary
        except CaseError as error:
            summary = _corrupt(folder.name, error.message)
        if stamp is not None:
            with _SUMMARIES_LOCK:
                _SUMMARIES[key] = (stamp, summary)
        return summary

    def _folder(self, bundle_hash: str) -> Path:
        check_hash(bundle_hash)
        folder = self.root / bundle_hash
        if not (folder / BUNDLE_FILE).is_file() or not (folder / VERDICT_FILE).is_file():
            raise CaseError("case_not_found", f"no case {bundle_hash}")
        return folder

    def list_cases(self) -> list[CaseSummary]:
        """Every stored case, newest first; corrupt bundles are listed, never hidden."""
        if not self.root.is_dir():
            return []
        found: list[CaseSummary] = []
        for folder in self.root.iterdir():
            if not _HASH_RE.match(folder.name) or not (folder / BUNDLE_FILE).is_file():
                continue
            found.append(self._summary_of(folder))
        good = sorted(
            (c for c in found if not c.corrupt),
            key=lambda c: (c.evaluated_at, c.bundle_hash),
            reverse=True,
        )
        return good + sorted((c for c in found if c.corrupt), key=lambda c: c.bundle_hash)

    def get(self, bundle_hash: str) -> Case:
        folder = self._folder(bundle_hash)
        stamp = _stamp(folder)
        key = str(folder.resolve())
        with _SUMMARIES_LOCK:
            cached = _CASES.get(key)
            if stamp is not None and cached is not None and cached[0] == stamp:
                _CASES.move_to_end(key)
                return cached[1]
        case = self._load(folder, bundle_hash)
        if stamp is not None:
            with _SUMMARIES_LOCK:
                _CASES[key] = (stamp, case)
                _CASES.move_to_end(key)
                while len(_CASES) > _CASE_LIMIT:
                    _CASES.popitem(last=False)
        return case

    def _load(self, folder: Path, bundle_hash: str) -> Case:
        """Load and verify a case from its files (the bundle hash is checked on load)."""
        try:
            bundle = load_bundle(folder)
            verdict = load_verdict(folder)
        except ReplayMismatchError as error:
            raise CaseError("bundle_corrupt", str(error), {"bundle_hash": bundle_hash}) from error
        if verdict.bundle_hash != bundle_hash:
            raise CaseError(
                "bundle_corrupt",
                "verdict.json belongs to another bundle",
                {"bundle_hash": bundle_hash},
            )
        return Case(summary=_summary(bundle_hash, bundle, verdict), bundle=bundle, verdict=verdict)

    def requirement(self, bundle_hash: str, key: str) -> Case:
        case = self.get(bundle_hash)
        if key not in case.summary.keys:
            raise CaseError(
                "requirement_not_in_case",
                f"{key} is not linked to this case",
                {"bundle_hash": bundle_hash, "key": key},
            )
        return case

    def links(self, bundle_hash: str) -> tuple[Case, list[TraceLink]]:
        case = self.get(bundle_hash)
        return case, bundle_links(case.bundle)

    def replay(self, bundle_hash: str) -> ReplayOutcome:
        """Recompute offline; a tampered bundle is reported as refused, never raised."""
        folder = self._folder(bundle_hash)
        try:
            result = replay(folder, evaluate_stored, strict=False)
        except ReplayMismatchError as error:
            return ReplayOutcome(
                bundle_hash=bundle_hash,
                stored_verdict_hash=None,
                recomputed_verdict_hash=None,
                match=False,
                refused=True,
                message=str(error),
            )
        except CodeAtlasError as error:
            raise CaseError("internal_error", str(error)) from error
        return ReplayOutcome(
            bundle_hash=bundle_hash,
            stored_verdict_hash=result.stored_verdict_hash,
            recomputed_verdict_hash=result.recomputed_verdict_hash,
            match=result.match,
            refused=False,
            message="recomputed verdict is identical" if result.match else "verdict differs",
            limitations=list(result.limitations),
        )


def frozen_history(bundle: EvidenceBundle, key: str) -> dict[str, Any] | None:
    """The schema-6 marker of a key whose text edits were read from frozen evidence, or None.

    Such edits have no verified author (`actor_account_id` is None, which elsewhere means Jira
    automation), and a mail-archive edit is dated by its notification email. The pages and the
    API label them so instead of showing them as automation or as a complete history.
    """
    history = history_marker((bundle.frozen_jira_cutoff or {}).get(key))
    return history if history is not None and history.get("status") == "rebuilt" else None
