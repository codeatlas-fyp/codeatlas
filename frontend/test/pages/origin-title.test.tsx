import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CaseSummary, CaseView } from "../../src/api/types";
import { FIXTURE_BANNER } from "../../src/app/Shell";
import { filterCases, originFilters } from "../../src/pages/CasesPage";
import caseView from "../fixtures/case-view.json";
import cases from "../fixtures/cases.json";
import linksView from "../fixtures/links-view.json";
import replayMatch from "../fixtures/replay-match.json";
import setupFixtures from "../fixtures/setup-fixtures.json";
import { json } from "../support/api";
import { caseRoutes, renderApp } from "../support/render";

const listed = cases as CaseSummary[];
const view = caseView as CaseView;
const main = () => screen.getByRole("main");
/** A frozen case titled from its cutoff text, as the API sends it. */
const frozen: CaseSummary = { ...listed[1], title: "Add a retry limit", title_source: "cutoff_text", title_note: "summary at cutoff" };
const withFrozen = [listed[0], frozen, listed[2]];

describe("origin filter helpers", () => {
  it("lists each origin the API returned, with its label and count", () => {
    expect(originFilters(listed)).toEqual([
      { value: "all", label: "All origins", count: 3 },
      { value: "fixture", label: "Fixture (sandbox)", count: 1 },
      { value: "frozen", label: "Frozen historical (offline)", count: 1 },
      { value: "unknown", label: "Origin not recorded", count: 1 },
    ]);
    expect(filterCases(listed, "all", "", "newest", "frozen").map((c) => c.bundle_hash)).toEqual([listed[1].bundle_hash]);
  });

  it("shows any origin label the API sends, without a fixed list", () => {
    const odd = { ...listed[0], origin: "replayed", origin_label: "Replayed elsewhere" };
    expect(originFilters([odd])[1]).toEqual({ value: "replayed", label: "Replayed elsewhere", count: 1 });
  });
});

describe("Cases page", () => {
  it("tags every row with its origin and notes a cutoff title", async () => {
    renderApp("/cases", { "/api/cases": json(withFrozen) });
    const table = await within(main()).findByRole("table");
    for (const summary of withFrozen) expect(within(table).getAllByText(summary.origin_label).length).toBeGreaterThan(0);
    const row = within(table).getByText("Add a retry limit").closest("tr") as HTMLElement;
    expect(row).toHaveTextContent("Add a retry limit · summary at cutoff");
    expect(within(table).getAllByText(/summary at cutoff/)).toHaveLength(1); // only the cutoff title
  });

  it("filters by origin", async () => {
    renderApp("/cases", { "/api/cases": json(withFrozen) });
    const group = await within(main()).findByRole("group", { name: "Filter by origin" });
    fireEvent.click(within(group).getByRole("button", { name: /^Frozen historical \(offline\)/ }));
    const rows = within(within(main()).getByRole("table")).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toHaveTextContent("Add a retry limit");
    expect(within(group).getByRole("button", { name: /^Frozen historical/ })).toHaveAttribute("aria-pressed", "true");
  });
});

describe("case header, Overview and Compare", () => {
  it("shows the origin tag and the title note in the case header", async () => {
    const frozenView: CaseView = { ...view, summary: { ...view.summary, origin: "frozen", origin_label: "Frozen historical (offline)", title_source: "cutoff_text", title_note: "summary at cutoff" } };
    renderApp(`/cases/${view.bundle_hash}`, caseRoutes(view.bundle_hash, json(frozenView), json(replayMatch)));
    const heading = await within(main()).findByRole("heading", { level: 1, name: new RegExp(view.summary.title as string) });
    expect(heading).toHaveTextContent(`${view.summary.title} · summary at cutoff`);
    expect(within(main()).getAllByText("Frozen historical (offline)")[0]).toHaveClass("tag");
  });

  it("tags Overview case cards with their origin", async () => {
    renderApp("/overview", { "/api/cases": json(withFrozen) });
    await within(main()).findByText("Add a retry limit", { exact: false });
    for (const summary of withFrozen) expect(within(main()).getAllByText(summary.origin_label).length).toBeGreaterThan(0);
  });

  it("shows each Compare column's origin and an Origin row", async () => {
    const hashB = "b".repeat(64);
    const viewB: CaseView = { ...view, bundle_hash: hashB, summary: { ...view.summary, bundle_hash: hashB, origin: "frozen", origin_label: "Frozen historical (offline)" } };
    renderApp(`/compare?a=${view.bundle_hash}&b=${hashB}`, {
      "/api/cases": json([view.summary, viewB.summary]),
      [`/api/cases/${view.bundle_hash}/view`]: json(view), [`/api/cases/${view.bundle_hash}/links/view`]: json(linksView), [`/api/cases/${view.bundle_hash}/replay`]: json(replayMatch),
      [`/api/cases/${hashB}/view`]: json(viewB), [`/api/cases/${hashB}/links/view`]: json(linksView), [`/api/cases/${hashB}/replay`]: json({ ...replayMatch, bundle_hash: hashB }),
    });
    const table = await within(main()).findByRole("table");
    const head = within(table).getAllByRole("columnheader");
    expect(head[1]).toHaveTextContent(view.summary.origin_label);
    expect(head[2]).toHaveTextContent("Frozen historical (offline)");
    const origin = within(table).getByRole("rowheader", { name: "Origin" }).closest("tr") as HTMLElement;
    expect(origin).toHaveTextContent("Differs");
  });
});

describe("fixture banner", () => {
  it("says fixture mode is for new evaluations and stored cases keep their origin", async () => {
    expect(FIXTURE_BANNER).toBe("Fixture mode: new evaluations use recorded sandbox data. Stored cases keep their own origin.");
    renderApp("/overview", { "/api/setup": json(setupFixtures) });
    expect(await screen.findByText(FIXTURE_BANNER)).toBeInTheDocument();
  });
});
