import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CaseView, LinksView, ReplayOutcome } from "../../src/api/types";
import { compareRows } from "../../src/pages/ComparePage";
import caseView from "../fixtures/case-view.json";
import linksView from "../fixtures/links-view.json";
import replayMatch from "../fixtures/replay-match.json";
import { json } from "../support/api";
import { renderApp } from "../support/render";

const viewA = caseView as CaseView;
const hashA = viewA.bundle_hash;
const hashB = "b".repeat(64);
/** A second case: same evidence, but one check and the verdict differ, and replay mismatched. */
const viewB: CaseView = {
  ...viewA, bundle_hash: hashB, verdict: "FAIL", deciding_rule: 1, reason: "C3: a blocking check was violated.",
  rules: viewA.rules.map((r) => ({ ...r, applied: r.index === 1 })),
  checks: viewA.checks.map((c, i) => (i === 0 ? { ...c, outcome_label: "Violated", severity_label: "Blocking check" } : c)),
};
const replayB: ReplayOutcome = { ...replayMatch, bundle_hash: hashB, match: false, message: "recomputed verdict differs" };
const side = (view: CaseView, replay: ReplayOutcome) => ({ view, links: linksView as LinksView, replay });
const summaries = [{ ...viewA.summary, bundle_hash: hashA }, { ...viewA.summary, bundle_hash: hashB, verdict: "FAIL" }];
const routes = {
  "/api/cases": json(summaries),
  [`/api/cases/${hashA}/view`]: json(viewA), [`/api/cases/${hashA}/links/view`]: json(linksView), [`/api/cases/${hashA}/replay`]: json(replayMatch),
  [`/api/cases/${hashB}/view`]: json(viewB), [`/api/cases/${hashB}/links/view`]: json(linksView), [`/api/cases/${hashB}/replay`]: json(replayB),
};
const main = () => screen.getByRole("main");

describe("compareRows", () => {
  it("lists API values for both sides and only compares their text", () => {
    const rows = compareRows(side(viewA, replayMatch), side(viewB, replayB));
    const byLabel = Object.fromEntries(rows.map((r) => [r.label, r]));
    expect(byLabel.Verdict).toMatchObject({ a: viewA.verdict, b: "FAIL" });
    expect(byLabel.Replay).toMatchObject({ a: "MATCH", b: "MISMATCH" });
    expect(byLabel["Deciding rule"].b).toBe(`Rule 1: ${viewA.rules[0].text}`);
    const firstCheck = `${viewA.checks[0].case} ${viewA.checks[0].name}`;
    expect(byLabel[firstCheck]).toMatchObject({ a: `${viewA.checks[0].outcome_label} · ${viewA.checks[0].severity_label}`, b: "Violated · Blocking check" });
    expect(byLabel.Ruleset.a).toBe(byLabel.Ruleset.b);
    expect(rows.filter((r) => r.label.startsWith("Links: "))).toHaveLength(Object.keys(linksView.state_labels).length);
  });

  it("says when a check exists on one side only", () => {
    const fewer = { ...viewB, checks: viewB.checks.slice(1) };
    const row = compareRows(side(viewA, replayMatch), side(fewer, replayB)).find((r) => r.label.startsWith(viewA.checks[0].case))!;
    expect(row.b).toBe("not in this case");
  });
});

describe("Compare page", () => {
  it("shows two cases side by side from the URL and marks only rows that differ", async () => {
    renderApp(`/compare?a=${hashA}&b=${hashB}`, routes);
    const table = await within(main()).findByRole("table");
    const rows = within(table).getAllByRole("row").slice(1);
    const verdict = rows.find((r) => within(r).queryByRole("rowheader", { name: "Verdict" }))!;
    expect(within(verdict).getByText("Differs")).toHaveClass("tag", "review");
    expect(verdict).toHaveClass("differs");
    const ruleset = rows.find((r) => within(r).queryByRole("rowheader", { name: "Ruleset" }))!;
    expect(within(ruleset).queryByText("Differs")).toBeNull();
    const differing = rows.filter((r) => r.classList.contains("differs")).length;
    expect(within(main()).getByText(`${differing} of ${rows.length} rows differ`)).toBeInTheDocument();
    expect(within(table).getByRole("link", { name: `First · ${hashA.slice(0, 8)}…` })).toHaveAttribute("href", `/cases/${hashA}`);
  });

  it("picks cases with the selects and keeps them in the URL", async () => {
    renderApp("/compare", routes);
    expect(await within(main()).findByRole("heading", { name: "Pick two cases" })).toBeInTheDocument();
    fireEvent.change(within(main()).getByRole("combobox", { name: "First case" }), { target: { value: hashA } });
    fireEvent.change(within(main()).getByRole("combobox", { name: "Second case" }), { target: { value: hashB } });
    expect(await within(main()).findByRole("table")).toBeInTheDocument();
  });

  it("says when both sides are the same case, and shows API errors as sent", async () => {
    const same = renderApp(`/compare?a=${hashA}&b=${hashA}`, routes);
    expect(await within(main()).findByText("Both sides are the same case.")).toBeInTheDocument();
    same.unmount();
    renderApp(`/compare?a=${hashA}&b=${"0".repeat(64)}`, { ...routes, [`/api/cases/${"0".repeat(64)}/view`]: json({ error: { code: "case_not_found", message: "no case '000'", details: {} } }, 404) });
    expect(await within(main()).findByText("no case '000'")).toBeInTheDocument();
  });
});
