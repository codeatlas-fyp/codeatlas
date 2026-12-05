"""Acceptance-criteria splitter (spec §6 `analyze.criteria`, step-12/13).

Given a requirement's description text + version, produce one `Criterion`
per acceptance criterion. Versioned extractors exist; the caller picks one and the bundle
records which (`extractor_versions["criteria"]`).

criteria@0.1.0 (`EXTRACTOR_VERSION`, the default, unchanged):

- If the description contains an explicit "Acceptance Criteria" (or similar)
  heading followed by bullets/numbered list, each bullet is one Criterion.
- Else, split the description's sentences; each sentence is one Criterion,
  flagged `derived_from_description=True`.

criteria@0.2.0 (`WIKI_EXTRACTOR_VERSION`, TECH-017, opt-in):

- The AC-heading path is the same as 0.1.0.
- Without one, a Jira wiki or markdown list (`*`, `**`, `#`, `-`, `+`, `•`, `1.`, `1)`,
  indented or not) with at least `MIN_LIST_ITEMS` items gives one Criterion per item, in
  document order, with the item text exactly as the AC-heading path would emit it (marker and
  surrounding spaces removed, no "." added). A non-blank line right after an item, with no
  blank line between, continues that item (joined with "\\n"); a blank line ends it. Text
  outside the list keeps the 0.1.0 sentence rule. All are `derived_from_description=True`,
  because none sits under an AC heading.
- Text with fewer than `MIN_LIST_ITEMS` list items gives exactly the 0.1.0 result.
- Jira `#` is a numbered-list marker, so a markdown heading line `# Title` is read as an item.
- Jira wiki blocks `{code}`, `{noformat}` and `{quote}` (with or without `:parameters`): a line
  inside one, or a line that starts with a block token, is never a list item; it is prose.
  An unclosed block runs to the end of the text. (Syntax rule added after the first B1b run.)
  Mail-archive `was:` blocks and `>` quoting get no rule (open question Q4).

0.2.0 changes the criteria of some existing case packets (built with 0.1.0), so it is not the
default anywhere; switching any run or protocol to it is Areej's decision.

criteria@0.2.1 removes a retained Jira mail previous-value suffix only when its
anchored notice grammar matches; 0.1.0 and 0.2.0 are unchanged.

Pure function. No I/O.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from codeatlas.schema import Criterion

EXTRACTOR_VERSION = "criteria@0.1.0"
WIKI_EXTRACTOR_VERSION = "criteria@0.2.0"
CLEAN_WIKI_EXTRACTOR_VERSION = "criteria@0.2.1"
MIN_LIST_ITEMS = 2

_AC_HEADER_RE = re.compile(
    r"(?im)^\s*(?:acceptance\s+criteria|acceptance|ac|criteria)\s*:?\s*$",
)
_BULLET_RE = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+(.*?)\s*$", re.MULTILINE)
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")
# 0.2.0 list item: Jira `*`/`**`/`#`/`##`, markdown `-`/`+`/`•`, or `1.`/`1)`; then a space.
_WIKI_ITEM_RE = re.compile(r"^\s*(?:\*+|#+|[-+•]|\d+[.)])\s+(\S.*?)\s*$")
# 0.2.0 Jira wiki block token: `{code}`, `{code:java}`, `{noformat}`, `{quote}`, ...
_WIKI_BLOCK_RE = re.compile(r"\{(code|noformat|quote)(?::[^}]*)?\}")


def split_criteria(
    *,
    requirement_key: str,
    version_no: int,
    description: str,
    extractor_version: str = EXTRACTOR_VERSION,
) -> list[Criterion]:
    """Return the ordered acceptance criteria for one requirement version."""
    try:
        split = _SPLITTERS[extractor_version]
    except KeyError:
        raise ValueError(f"unknown criteria extractor version: {extractor_version}") from None
    return split(requirement_key, version_no, description)


def _criteria(key: str, version_no: int, texts: list[str], derived: bool) -> list[Criterion]:
    return [
        Criterion(
            criterion_id=f"{key}:v{version_no}:ac{i}",
            key=key,
            version_no=version_no,
            text=text,
            derived_from_description=derived,
        )
        for i, text in enumerate(texts, start=1)
    ]


def _split_0_1_0(requirement_key: str, version_no: int, description: str) -> list[Criterion]:
    if not description or not description.strip():
        return []

    bullets = _extract_bullets_after_ac_header(description)
    if bullets:
        return _criteria(requirement_key, version_no, bullets, derived=False)

    # No AC section — fall back to sentence split of the whole description.
    return _criteria(requirement_key, version_no, _split_sentences(description), derived=True)


def _split_0_2_0(requirement_key: str, version_no: int, description: str) -> list[Criterion]:
    if not description or not description.strip():
        return []
    if _extract_bullets_after_ac_header(description):
        return _split_0_1_0(requirement_key, version_no, description)
    segments = _wiki_segments(description)
    if sum(1 for is_item, _ in segments if is_item) < MIN_LIST_ITEMS:
        return _split_0_1_0(requirement_key, version_no, description)
    texts: list[str] = []
    for is_item, text in segments:
        texts += [text] if is_item else _split_sentences(text)
    return _criteria(requirement_key, version_no, texts, derived=True)


def _active_notice_text(description: str) -> str:
    """Remove a retained Jira mail notice's previous-value suffix, never inline prose.

    The indented standalone marker must be outside wiki literal blocks and followed
    by a quoted Jira key header and quoted title underline. Older extractors do not
    use this function, so their recorded output stays reproducible.
    """
    lines = description.splitlines(keepends=True)
    block: str | None = None
    for index, line in enumerate(lines):
        literal = block is not None or _WIKI_BLOCK_RE.match(line.lstrip()) is not None
        for token in _WIKI_BLOCK_RE.finditer(line):
            if block is None:
                block = token.group(1)
            elif block == token.group(1):
                block = None
        if literal or re.fullmatch(r"[ \t]{2,}was:[ \t]*(?:\r?\n)?", line) is None:
            continue
        suffix = "".join(lines[index + 1 :])
        if re.search(r"(?m)^>[ \t]+Key:[ \t]+[A-Z][A-Z0-9_]*-\d+[ \t]*$", suffix) and re.search(
            r"(?m)^>[ \t]+-{3,}[ \t]*$", suffix
        ):
            return "".join(lines[:index]).rstrip()
    return description


def _split_0_2_1(requirement_key: str, version_no: int, description: str) -> list[Criterion]:
    return _split_0_2_0(requirement_key, version_no, _active_notice_text(description))


_SPLITTERS: dict[str, Callable[[str, int, str], list[Criterion]]] = {
    EXTRACTOR_VERSION: _split_0_1_0,
    WIKI_EXTRACTOR_VERSION: _split_0_2_0,
    CLEAN_WIKI_EXTRACTOR_VERSION: _split_0_2_1,
}
EXTRACTOR_VERSIONS = frozenset(_SPLITTERS)  # every version split_criteria accepts


def _wiki_segments(description: str) -> list[tuple[bool, str]]:
    """The description as (is_list_item, text) pieces in document order."""
    segments: list[tuple[bool, str]] = []
    prose: list[str] = []
    item: list[str] | None = None

    def flush_prose() -> None:
        text = "\n".join(prose)
        if text.strip():
            segments.append((False, text))
        prose.clear()

    def flush_item() -> None:
        nonlocal item
        if item is not None:
            segments.append((True, "\n".join(item)))
        item = None

    block: str | None = None  # the Jira wiki block open at the start of the line
    for line in description.splitlines():
        in_block = block is not None or _WIKI_BLOCK_RE.match(line.lstrip()) is not None
        for token in _WIKI_BLOCK_RE.finditer(line):
            if block is None:
                block = token.group(1)
            elif block == token.group(1):
                block = None
        match = None if in_block else _WIKI_ITEM_RE.match(line)
        if in_block:
            flush_item()  # block lines are never items, nor item continuations
            prose.append(line)
        elif match:
            flush_prose()
            flush_item()
            item = [match.group(1)]
        elif not line.strip():
            flush_item()
            prose.append(line)
        elif item is not None:
            item.append(line.strip())  # continuation of the item above
        else:
            prose.append(line)
    flush_prose()
    flush_item()
    return segments


def _extract_bullets_after_ac_header(description: str) -> list[str]:
    """Find an 'Acceptance Criteria' header and return bullets that follow it."""
    match = _AC_HEADER_RE.search(description)
    if match is None:
        return []
    tail = description[match.end() :]
    # Stop at the next heading-ish line (something ending with ':' at column 0
    # and not itself a bullet).
    end_match = re.search(r"\n\s*\n\s*\w[^\n]*:\s*\n", tail)
    section = tail[: end_match.start()] if end_match else tail
    bullets = [m.group(1).strip() for m in _BULLET_RE.finditer(section)]
    return [b for b in bullets if b]


def _split_sentences(text: str) -> list[str]:
    """Simple sentence splitter — good enough for mid-eval."""
    cleaned = text.strip()
    if not cleaned:
        return []
    chunks = _SENTENCE_RE.split(cleaned)
    return [c.strip().rstrip(".") + "." for c in chunks if c.strip()]
