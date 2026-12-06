"""Reviewer pages show a move to the approval status by a non-approver as not approved (TECH-009).

C3 already requires an approver-group member. The reviewer pages counted every approval-status
transition, so a requirement moved to "Approved" by someone without authority was displayed as
approved while the verdict treated it as not approved.
"""

from datetime import timedelta

from codeatlas.api.cases import Case, _summary
from codeatlas.web.views import evidence_index, requirement_view
from tests.samples import APPROVAL, BUNDLE, LIFECYCLE, T1, VERDICT


def _case(by_approver_group: bool) -> Case:
    approval = APPROVAL.model_copy(
        update={"at": T1 + timedelta(hours=1), "by_approver_group": by_approver_group}
    )
    lifecycle = LIFECYCLE.model_copy(update={"approvals": [approval]})
    bundle = BUNDLE.model_copy(update={"lifecycle": [lifecycle]})
    return Case(summary=_summary("a" * 64, bundle, VERDICT), bundle=bundle, verdict=VERDICT)


def test_unauthorized_transition_is_not_shown_as_approved() -> None:
    view = requirement_view(_case(by_approver_group=False), "SBX-2")
    assert [band.approved for band in view.bands] == [False]
    assert "approval status set without authority" in view.bands[0].label
    assert all(row.approved_by == [] for row in view.rows)
    titles = [event.title for event in view.events if event.kind == "approval"]
    assert titles == ["Approval status set without authority"]
    note = evidence_index(_case(False).bundle)[APPROVAL.evidence_id]
    assert "without authority" in str(note)


def test_authorized_approval_is_still_shown_as_approved() -> None:
    view = requirement_view(_case(by_approver_group=True), "SBX-2")
    assert [band.approved for band in view.bands] == [True]
    assert view.bands[0].label.endswith("approved")
    assert any(row.approved_by for row in view.rows)
    assert [e.title for e in view.events if e.kind == "approval"] == ["Approved"]


def test_case_summary_latest_approved_follows_authority() -> None:
    """REP-011: the case summary said latest approved=True for an unauthorized-only move."""
    from codeatlas.web.views import case_detail

    unauthorized = {r.key: r.latest_approved for r in case_detail(_case(False)).requirements}
    authorized = {r.key: r.latest_approved for r in case_detail(_case(True)).requirements}
    assert unauthorized["SBX-2"] is False
    assert authorized["SBX-2"] is True
