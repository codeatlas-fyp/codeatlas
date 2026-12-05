import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { caseTabs } from "../../src/app/CaseTabs";
import { replayState } from "../../src/app/replay";
import caseView from "../fixtures/case-view.json";
import bundleCorrupt from "../fixtures/error-bundle-corrupt.json";
import replayMatch from "../fixtures/replay-match.json";
import { json } from "../support/api";
import { caseRoutes, renderApp } from "../support/render";

const hash = caseView.bundle_hash;
const refused = { ...replayMatch, match: false, refused: true, stored_verdict_hash: null, recomputed_verdict_hash: null, message: "Stored evaluation data failed validation." };
const mismatch = { ...replayMatch, match: false, recomputed_verdict_hash: "0".repeat(64), message: "recomputed verdict differs" };

describe("caseTabs", () => {
  it("has one Timeline tab per key, named by key when there are several", () => {
    expect(caseTabs("h", ["SBX-2"]).map((tab) => tab.label)).toEqual(["Overview", "Timeline", "Trace links", "Graph", "Replay"]);
    expect(caseTabs("h", ["SBX-4", "SBX-9"]).map((tab) => tab.label)).toEqual(["Overview", "Timeline · SBX-4", "Timeline · SBX-9", "Trace links", "Graph", "Replay"]);
    expect(caseTabs("a/b", ["K 1"])[1].to).toBe("/cases/a%2Fb/requirements/K%201");
  });
});

describe("replayState", () => {
  it("names the API's two booleans as on the classic pages", () => {
    expect(replayState(replayMatch)).toEqual({ label: "MATCH", tone: "pass" });
    expect(replayState(mismatch)).toEqual({ label: "MISMATCH", tone: "fail" });
    expect(replayState(refused)).toEqual({ label: "REFUSED", tone: "muted" });
  });
});

describe("case layout", () => {
  it("shows the case header from the case view", async () => {
    renderApp(`/cases/${hash}`, caseRoutes(hash, json(caseView), json(replayMatch)));
    const main = screen.getByRole("main");
    expect(await within(main).findByRole("heading", { level: 1, name: caseView.summary.title as string })).toBeInTheDocument();
    expect(within(main).getAllByText(caseView.verdict)[0]).toHaveClass("stamp--unknown", "stamp--lg");
    expect(within(main).getByText(`SBX-4 · PR #${caseView.change.pr_number} · ${caseView.change.repo}`)).toBeInTheDocument();
    expect(within(main).getByText(new RegExp(`head ${caseView.change.head_sha.slice(0, 7)} → base ${caseView.change.base_sha.slice(0, 7)}`))).toBeInTheDocument();
    const findings = within(main).getByLabelText("Findings");
    const expected = Object.entries(caseView.summary.findings).filter(([, n]) => n > 0).map(([k, n]) => `${k} ${n}`);
    expect(within(findings).getAllByText(/\d$/).map((tag) => tag.textContent)).toEqual(expected);
    expect(within(main).getByRole("navigation", { name: "Breadcrumb" })).toHaveTextContent(`Cases›${hash.slice(0, 12)}…`);
  });

  it("tags the Replay tab with the replay result", async () => {
    renderApp(`/cases/${hash}`, caseRoutes(hash, json(caseView), json(replayMatch)));
    const tabs = await screen.findByRole("navigation", { name: "Case sections" });
    const replayTab = within(tabs).getByRole("link", { name: /Replay/ });
    expect(await within(replayTab).findByText("MATCH")).toHaveClass("stamp--pass", "stamp--sm");
    expect(within(tabs).getAllByRole("link").map((link) => link.textContent)).toEqual(["Overview", "Timeline", "Trace links", "Graph", "Replay MATCH"]);
  });

  it("shows MISMATCH on the tab when the API says the hashes differ", async () => {
    renderApp(`/cases/${hash}`, caseRoutes(hash, json(caseView), json(mismatch)));
    const tabs = await screen.findByRole("navigation", { name: "Case sections" });
    expect(await within(tabs).findByText("MISMATCH")).toHaveClass("stamp--fail");
  });

  it("shows 'No title recorded' and one tab per key", async () => {
    const twoKeys = { ...caseView, summary: { ...caseView.summary, title: null, keys: ["SBX-4", "SBX-9"] } };
    renderApp(`/cases/${hash}/links`, caseRoutes(hash, json(twoKeys), json(replayMatch)));
    expect(await screen.findByRole("heading", { level: 1, name: "No title recorded" })).toHaveClass("missing");
    const tabs = screen.getByRole("navigation", { name: "Case sections" });
    const names = within(tabs).getAllByRole("link").map((link) => link.firstChild?.textContent);
    expect(names).toEqual(["Overview", "Timeline · SBX-4", "Timeline · SBX-9", "Trace links", "Graph", "Replay"]);
    expect(within(tabs).getByRole("link", { name: "Trace links" })).toHaveClass("on");
  });

  it("shows a corrupt case's API error as is, and REFUSED on the Replay tab", async () => {
    renderApp(`/cases/${hash}/replay`, caseRoutes(hash, json(bundleCorrupt, 422), json(refused)));
    const main = screen.getByRole("main");
    const alert = await within(main).findByRole("alert");
    expect(alert).toHaveTextContent("bundle_corrupt");
    expect(alert).toHaveTextContent("Stored evaluation data failed validation.");
    const tabs = within(main).getByRole("navigation", { name: "Case sections" });
    expect(await within(tabs).findByText("REFUSED")).toHaveClass("stamp--muted");
    expect(within(tabs).getByRole("link", { name: /Replay/ })).toHaveAttribute("aria-current", "page");
  });

  it("shows loading while the case is fetched", () => {
    renderApp(`/cases/${hash}`, caseRoutes(hash, "pending", "pending"));
    expect(screen.getByText("Loading case…")).toBeInTheDocument();
  });
});
