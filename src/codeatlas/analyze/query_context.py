"""Exploratory query option: give each criterion its requirement's title as context.

Criteria come from splitting the issue text into sentences or bullets, so many of them lose
the topic ("Use sphinx is a better way.", "This can confuse the users ..."). The first line of
a requirement's first criterion (ac1) is the issue title, for example "Use sphinx render in
tutorial.rst". With this option each other criterion of the same requirement version is
ranked with the query "<title>\\n<criterion text>".

Only the query the rankers read changes. Criterion ids, the stored criterion text, the
export and the labels stay as they are. The option is off by default; results on a reference
it was chosen on are post-hoc and exploratory.

Pure, deterministic.
"""

from __future__ import annotations

from codeatlas.schema import Criterion


def requirement_titles(criteria: list[Criterion]) -> dict[tuple[str, int], str]:
    """(key, version) -> first non-empty line of that version's ac1 criterion."""
    titles: dict[tuple[str, int], str] = {}
    for criterion in criteria:
        if not criterion.criterion_id.endswith(":ac1"):
            continue
        first = next((ln.strip() for ln in criterion.text.splitlines() if ln.strip()), "")
        if first:
            titles[(criterion.key, criterion.version_no)] = first
    return titles


def with_requirement_title(criteria: list[Criterion]) -> list[Criterion]:
    """The same criteria, each one's text prefixed with its requirement's title.

    A criterion whose text already starts with the title (ac1 itself) and a requirement
    with no ac1 are left unchanged."""
    titles = requirement_titles(criteria)
    out: list[Criterion] = []
    for criterion in criteria:
        title = titles.get((criterion.key, criterion.version_no))
        if title is None or criterion.text.strip().startswith(title):
            out.append(criterion)
        else:
            out.append(criterion.model_copy(update={"text": f"{title}\n{criterion.text}"}))
    return out


__all__ = ["requirement_titles", "with_requirement_title"]
