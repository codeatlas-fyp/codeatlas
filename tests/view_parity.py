"""Parity checks between the JSON view API (plan A1) and the view models the Jinja pages render.

`assert_view_parity` loads a stored case twice: through the HTTP API and directly through
`codeatlas.views`. Every fact, label, reason and order in the JSON must equal what the page
shows. Layout values (positions, CSS columns, bar widths) are the only things left out.
"""

import re
from typing import Any

from fastapi.testclient import TestClient

from codeatlas.api.cases import CaseStore, frozen_history
from codeatlas.views import (
    LINK_LABELS,
    VERDICT_RULES,
    EvidenceChip,
    case_detail,
    history_provenance,
    links_view,
    requirement_view,
)

SECRET_FIELDS = ("api_token", "personal_access_token", "authorization", "encrypted_credential")
_HREF = re.compile(r"^https?://")


def _chips(chips: list[EvidenceChip]) -> list[dict[str, Any]]:
    return [
        {"evidence_id": c.evidence_id, "kind": c.kind, "ref": c.ref, "note": c.note, "href": c.href}
        for c in chips
    ]


def _walk_hrefs(value: Any) -> list[str]:
    if isinstance(value, dict):
        found = [v for k, v in value.items() if k == "href" and v is not None]
        return found + [h for v in value.values() for h in _walk_hrefs(v)]
    if isinstance(value, list):
        return [h for v in value for h in _walk_hrefs(v)]
    return []


def assert_safe(body: dict[str, Any]) -> None:
    text = repr(body).lower()
    for field in SECRET_FIELDS:
        assert field not in text, field
    for href in _walk_hrefs(body):
        assert _HREF.match(href), href
    for layout in ("col_start", "col_end", "path", "x", "y", "width", "height", "bar", "above"):
        assert f"'{layout}':" not in repr(body), layout


def assert_case_view(client: TestClient, store: CaseStore, bundle_hash: str) -> dict[str, Any]:
    case = store.get(bundle_hash)
    view = case_detail(case)
    body: dict[str, Any] = client.get(f"/api/cases/{bundle_hash}/view").json()
    assert body["schema_version"] == "case-view-v1"
    assert body["verdict"] == case.verdict.value
    assert body["verdict_hash"] == case.verdict.verdict_hash
    assert body["ruleset_version"] == case.verdict.ruleset_version
    assert body["deciding_rule"] == view.rule_applied
    assert (
        body["deciding_rule"]
        == {"FAIL": 1, "REVIEW": 2, "UNKNOWN": 3, "PASS": 4}[case.verdict.value]
    )
    assert [(r["index"], r["text"], r["applied"]) for r in body["rules"]] == [
        (i, t, i == view.rule_applied) for i, t in enumerate(VERDICT_RULES, start=1)
    ]
    assert body["reason"] == view.reason
    assert body["counts"] == view.counts
    raw = {r.case: r for r in case.verdict.results}
    assert [
        (
            c["case"],
            c["name"],
            c["group"],
            c["tone"],
            c["outcome_label"],
            c["severity_label"],
            c["message"],
            c["evidence"],
        )
        for c in body["checks"]
    ] == [
        (
            c.case,
            c.name,
            c.group,
            c.tone,
            c.outcome_label,
            c.severity_label,
            c.message,
            _chips(c.evidence),
        )
        for c in view.checks
    ]
    for check in body["checks"]:
        result = raw.get(check["case"])
        expected = (
            (result.outcome, result.severity, result.required) if result else (None, None, None)
        )
        assert (check["outcome"], check["severity"], check["required"]) == expected
    assert [(e["name"], e["count"]) for e in body["evidence_counts"]] == list(
        view.evidence_counts.items()
    )
    assert [
        (
            r["key"],
            r["versions"],
            r["latest_approved"],
            r["versions_label"],
            r["approval_label"],
            r["frozen_history"],
        )
        for r in body["requirements"]
    ] == [
        (
            r.key,
            r.versions,
            r.latest_approved,
            r.versions_label,
            r.approval_label,
            frozen_history(case.bundle, r.key) is not None,
        )
        for r in view.requirements
    ]
    assert body["collection_notes"] == view.notes
    assert body["summary"] == case.summary.model_dump(mode="json")
    assert body["c9_rule_version"] == case.bundle.c9_rule_version
    assert_safe(body)
    return body


def assert_requirement_view(
    client: TestClient, store: CaseStore, bundle_hash: str, key: str
) -> dict[str, Any]:
    case = store.requirement(bundle_hash, key)
    view = requirement_view(case, key)
    body: dict[str, Any] = client.get(f"/api/cases/{bundle_hash}/requirements/{key}/view").json()
    assert body["schema_version"] == "requirement-view-v1"
    assert [
        (
            e["index"],
            e["at_label"],
            e["kind"],
            e["kind_label"],
            e["title"],
            e["detail"],
            e["evidence_id"],
            e["problem"],
        )
        for e in body["events"]
    ] == [
        (e.index, e.at, e.kind, e.kind_label, e.title, e.detail, e.evidence_id, e.problem)
        for e in view.events
    ]
    assert [e["index"] for e in body["events"]] == list(range(len(body["events"])))
    assert [
        (b["version_no"], b["label"], b["approved"], b["first_event_index"], b["last_event_index"])
        for b in body["bands"]
    ] == [(b.version_no, b.label, b.approved, b.col_start - 1, b.col_end - 2) for b in view.bands]
    assert [
        (
            r["version_no"],
            r["window"],
            r["current"],
            r["requester"],
            r["approved_by"],
            r["priority"],
            r["priority_by"],
            r["assignee"],
            [(i["name"], i["resolved"]) for i in r["implementers"]],
        )
        for r in body["rows"]
    ] == [
        (
            r.version_no,
            r.window,
            r.current,
            r.requester,
            r.approved_by,
            r.priority,
            r.priority_by,
            r.assignee,
            [tuple(i) for i in r.implementers],
        )
        for r in view.rows
    ]
    assert [(d["tag"], d["text"]) for d in body["diff"]] == [(d.tag, d.text) for d in view.diff]
    assert body["diff_title"] == (view.diff_title or None)
    assert body["criteria_now"] == view.criteria_now
    assert body["flagged_cases"] == view.flagged_cases
    # The page shows one note; the JSON keeps both, and together they give the page's note.
    assert view.unresolved_note == (body["history_note"] or body["unresolved_note"])
    assert body["history_provenance"] == history_provenance(case.bundle, key)
    assert [c["criterion_id"] for c in body["criteria"]] == sorted(
        c.criterion_id for c in case.bundle.criteria if c.key == key
    )
    assert_safe(body)
    return body


def assert_links_view(client: TestClient, store: CaseStore, bundle_hash: str) -> dict[str, Any]:
    case, links = store.links(bundle_hash)
    view = links_view(case, links)
    body: dict[str, Any] = client.get(f"/api/cases/{bundle_hash}/links/view").json()
    assert body["schema_version"] == "links-view-v1"
    assert body["suggestions_are_unverified"] is True
    assert [(r["key"], r["versions_label"]) for r in body["requirements"]] == [
        (n.node_id, n.sub) for n in view.left
    ]
    assert [(e["entity_id"], e["label"], e["location"]) for e in body["entities"]] == [
        (n.node_id, n.label, n.sub or None) for n in view.right
    ]
    assert [
        (
            link["key"],
            link["criterion_id"],
            link["entity_id"],
            link["state"],
            link["state_label"],
            link["reasons"],
            link["evidence"],
        )
        for link in body["links"]
    ] == [
        (r.key, r.criterion_id, r.entity, r.state, r.state_label, r.reasons, _chips(r.evidence))
        for r in view.links
    ]
    assert body["state_counts"] == view.state_counts
    assert body["state_labels"] == LINK_LABELS
    assert [(c["criterion_id"], c["key"], c["text"]) for c in body["criteria"]] == [
        (c.criterion_id, c.key, c.text) for c in view.criteria
    ]
    for got, want in zip(body["criteria"], view.criteria, strict=True):
        assert [
            (
                r["rank"],
                r["entity_id"],
                r["label"],
                r["bm25_rank"],
                r["dense_rank"],
                r["fused_score"],
                r["state"],
                r["state_label"],
            )
            for r in got["candidates"]
        ] == [
            (
                r.rank,
                r.entity_id,
                r.entity,
                r.bm25_rank,
                r.dense_rank,
                r.fused_score,
                r.state,
                r.state_label,
            )
            for r in want.rows
        ]
    assert body["top_k"] == view.top_k
    assert body["model_ids"] == view.model_ids
    if view.c9 is None:
        assert body["c9"] is None
    else:
        assert (body["c9"]["case"], body["c9"]["name"], body["c9"]["message"]) == (
            view.c9.case,
            view.c9.name,
            view.c9.message,
        )
    assert_safe(body)
    return body


def assert_view_parity(client: TestClient, store: CaseStore, bundle_hash: str) -> None:
    """Every view endpoint equals the page's view model for this stored case."""
    assert_case_view(client, store, bundle_hash)
    for key in store.get(bundle_hash).summary.keys:
        assert_requirement_view(client, store, bundle_hash, key)
    assert_links_view(client, store, bundle_hash)
