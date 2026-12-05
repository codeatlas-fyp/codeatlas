import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { RequirementView } from "../../src/api/types";
import { groupByBand } from "../../src/pages/case/TimelineTab";
import caseView from "../fixtures/case-view.json";
import replayMatch from "../fixtures/replay-match.json";
import requirementView from "../fixtures/requirement-view.json";
import { json, type Stub } from "../support/api";
import { caseRoutes, caseTabRoutes, renderApp } from "../support/render";

const hash = caseView.bundle_hash;
const key = requirementView.key;
const base = requirementView as RequirementView;
const main = () => screen.getByRole("main");
const open = async (requirement: Stub) => {
  renderApp(`/cases/${hash}/requirements/${key}`, { ...caseRoutes(hash, json(caseView), json(replayMatch)), ...caseTabRoutes(hash, key, { requirement }) });
};

/** A frozen6-style variant: a problem event, a second version, unresolved names, provenance and both notes. */
const rich: RequirementView = {
  ...base,
  events: [
    ...base.events,
    { index: 3, at: "2026-10-09T04:00:00Z", at_label: "2026-10-09 04:00 UTC", kind: "edit", kind_label: "Requirement edit", title: "Description edited (frozen history)", detail: "author unknown", evidence_id: "jira:9", problem: true },
  ],
  bands: [...base.bands, { version_no: 2, label: "Version 2 · not approved", approved: false, first_event_index: 3, last_event_index: 3 }],
  rows: [{ ...base.rows[0], approved_by: ["user-03"], implementers: [{ name: "user-01", resolved: true }, { name: "ghost-author", resolved: false }] }],
  diff: [{ tag: "same", text: "The fee is rounded." }, { tag: "removed", text: "Up to the euro." }, { tag: "added", text: "To the cent." }],
  diff_title: "from v1 to v2",
  criteria: [{ ...base.criteria[0], source: "frozen_cutoff_snapshot", cutoff: "2026-10-12T12:00:00Z", text_sha256: "447374278ed7aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", timeline_complete: false, provenance: "frozen cutoff snapshot", derived_from_description: true }],
  flagged_cases: { C3: "fail", C4: "review" },
  unresolved_note: "1 implementer is not in the identity map.",
  history_note: "Partial history: only summary and description edits were recovered.",
  history_provenance: { partial_history: true, author: "unknown", fields: ["summary", "description"], time: "notification email time" },
};

describe("groupByBand", () => {
  it("groups events by the API's band indices and lists the rest outside any version", () => {
    expect(groupByBand(base).map((g) => [g.label, g.events.map((e) => e.index)])).toEqual([[base.bands[0].label, [0, 1, 2]]]);
    const outside = { ...base, bands: [{ ...base.bands[0], last_event_index: 1 }] };
    expect(groupByBand(outside).map((g) => [g.label, g.events.map((e) => e.index)])).toEqual([[base.bands[0].label, [0, 1]], [null, [2]]]);
  });
});

describe("Timeline tab", () => {
  it("shows every event in API order under its version band, with the API's labels", async () => {
    await open(json(base));
    expect(await within(main()).findByRole("heading", { name: `${key}: what happened, in order` })).toBeInTheDocument();
    const band = within(main()).getByRole("region", { name: base.bands[0].label });
    expect(within(band).getByText(base.bands[0].label)).toHaveClass("band");
    const rows = within(band).getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).getAllByRole("cell")[0].textContent)).toEqual(base.events.map((e) => e.at_label));
    expect(within(rows[0]).getByText(base.events[0].kind_label)).toHaveClass("tag");
    expect(within(rows[0]).getByText(base.events[0].title)).toBeInTheDocument();
  });

  it("filters to events behind a violation and marks them in text", async () => {
    await open(json(rich));
    const toggle = await within(main()).findByRole("checkbox", { name: /Only events behind a violation \(1\)/ });
    expect(within(main()).getByText("behind a violation")).toHaveClass("tag", "fail");
    fireEvent.click(toggle);
    expect(within(main()).getAllByText(/No event in this version is behind a violation/)).toHaveLength(1);
    expect(within(main()).getByText("Description edited (frozen history)")).toBeInTheDocument();
    expect(within(main()).queryByText(base.events[0].title)).toBeNull();
  });

  it("shows the lifecycle, never guessing unresolved people", async () => {
    await open(json(base));
    const lifecycle = await within(main()).findByRole("region", { name: "Who did what, per version" });
    expect(within(lifecycle).getByText("v1")).toBeInTheDocument();
    expect(within(lifecycle).getByText("current")).toHaveClass("tag", "info");
    expect(within(lifecycle).getByText("Not approved")).toBeInTheDocument();
    const unresolved = within(lifecycle).getByText("Unresolved");
    expect(unresolved).toHaveClass("tag", "unknown");
    // The recorded name is shown beside the label, as sent; it is never replaced by a guess.
    expect(unresolved.nextElementSibling).toHaveTextContent(base.rows[0].implementers[0].name);
    expect(unresolved.nextElementSibling).toHaveClass("mono");
  });

  it("shows flagged checks, both notes and the history provenance exactly as sent", async () => {
    await open(json(rich));
    const lifecycle = await within(main()).findByRole("region", { name: "Who did what, per version" });
    const flagged = within(lifecycle).getByLabelText("Checks flagged on this requirement");
    expect(within(flagged).getByText("C3")).toHaveClass("tag", "fail");
    expect(within(flagged).getByText("C4")).toHaveClass("tag", "review");
    expect(within(lifecycle).getByText("user-03")).toBeInTheDocument();
    expect(within(lifecycle).getByText("ghost-author")).toBeInTheDocument();
    expect(within(lifecycle).getByText("1 implementer is not in the identity map.")).toBeInTheDocument();
    const provenance = within(main()).getByRole("region", { name: "History provenance" });
    expect(within(provenance).getByText(rich.history_note as string)).toBeInTheDocument();
    for (const [label, value] of [["Partial history", "yes"], ["Author", "unknown"], ["Fields", "summary, description"], ["Time", "notification email time"]]) {
      expect(within(provenance).getByRole("rowheader", { name: label }).nextElementSibling).toHaveTextContent(value);
    }
  });

  it("shows the criteria diff only when the API sends one, and criterion provenance as sent", async () => {
    await open(json(rich));
    const criteria = await within(main()).findByRole("region", { name: /Acceptance criteria: what changed from v1 to v2/ });
    const diff = within(criteria).getByLabelText("Criteria changes");
    expect(diff).toHaveTextContent("removed: Up to the euro.");
    expect(diff).toHaveTextContent("added: To the cent.");
    expect(within(criteria).getByText("frozen_cutoff_snapshot")).toHaveClass("tag", "sage");
    expect(within(criteria).getByText("2026-10-12 12:00 UTC")).toBeInTheDocument();
    expect(within(criteria).getByText("447374278ed7…")).toBeInTheDocument();
    expect(within(criteria).getByText("not complete")).toHaveClass("tag", "unknown");
    expect(within(criteria).getByText("frozen cutoff snapshot")).toBeInTheDocument();
    expect(within(criteria).getByText("derived from the description")).toBeInTheDocument();
  });

  it("shows no diff block for the real case, and not recorded for missing criterion provenance", async () => {
    await open(json(base));
    const criteria = await within(main()).findByRole("region", { name: "Acceptance criteria" });
    expect(within(criteria).queryByLabelText("Criteria changes")).toBeNull();
    expect(within(criteria).getAllByText("not recorded").length).toBeGreaterThan(0);
    expect(within(criteria).getByText(base.criteria[0].criterion_id)).toBeInTheDocument();
  });

  it("says in plain words when history, versions or criteria are missing", async () => {
    await open(json({ ...base, events: [], bands: [], rows: [], criteria: [], criteria_now: [], diff: [] }));
    expect(await within(main()).findByText(`No Jira or code events were collected for ${key}. The history is missing, not empty.`)).toBeInTheDocument();
    expect(within(main()).getByText(`No requirement versions were rebuilt for ${key}.`)).toBeInTheDocument();
    expect(within(main()).getByText(`No acceptance criteria text for ${key}.`)).toBeInTheDocument();
  });

  it("shows loading and the API's requirement error as sent", async () => {
    await open("pending");
    expect(within(main()).getByText(`Loading the ${key} timeline…`)).toBeInTheDocument();
    document.body.innerHTML = "";
    await open(json({ error: { code: "requirement_not_in_case", message: `${key} is not part of this case`, details: {} } }, 404));
    const alert = await within(main()).findByRole("alert");
    expect(alert).toHaveTextContent("requirement_not_in_case");
    expect(alert).toHaveTextContent(`${key} is not part of this case`);
  });
});
