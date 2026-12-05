import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { caseTabs } from "../../src/app/CaseTabs";
import cases from "../fixtures/cases.json";
import bundleCorrupt from "../fixtures/error-bundle-corrupt.json";
import { json } from "../support/api";
import { renderApp } from "../support/render";

const [failCase, twoKeyCase, corruptCase] = cases;
const detail = (summary: (typeof cases)[number]) => json({ summary, change: {}, verdict: {}, collection_notes: [] });

describe("caseTabs", () => {
  it("has one Timeline tab per key, named by key when there are several", () => {
    expect(caseTabs("h", ["SBX-2"]).map((tab) => tab.label)).toEqual(["Overview", "Timeline", "Trace links", "Graph", "Replay"]);
    expect(caseTabs("h", ["SBX-4", "SBX-9"]).map((tab) => tab.label)).toEqual(["Overview", "Timeline · SBX-4", "Timeline · SBX-9", "Trace links", "Graph", "Replay"]);
    expect(caseTabs("a/b", ["K 1"])[1].to).toBe("/cases/a%2Fb/requirements/K%201");
  });
});

describe("case layout", () => {
  it("shows the case header from the API", async () => {
    renderApp(`/cases/${failCase.bundle_hash}`, { [`/api/cases/${failCase.bundle_hash}`]: detail(failCase) });
    expect(await screen.findByRole("heading", { level: 1, name: "Return a book" })).toBeInTheDocument();
    const main = screen.getByRole("main");
    expect(within(main).getByText("FAIL")).toHaveClass("stamp--fail", "stamp--lg");
    expect(within(main).getByText("SBX-2 · PR #2 · codeatlas-fyp/codeatlas-sandbox")).toBeInTheDocument();
    expect(within(main).getByText("user-02 · 2026-10-04 04:00 UTC")).toBeInTheDocument();
    const findings = within(main).getByLabelText("Findings");
    expect(within(findings).getAllByText(/\d$/).map((tag) => tag.textContent)).toEqual(["PASS 2", "FAIL 1", "REVIEW 3", "UNKNOWN 3"]);
    expect(within(main).getByRole("navigation", { name: "Breadcrumb" })).toHaveTextContent("Cases›cb973272d317…");
  });

  it("shows 'No title recorded' and one tab per key", async () => {
    renderApp(`/cases/${twoKeyCase.bundle_hash}/links`, { [`/api/cases/${twoKeyCase.bundle_hash}`]: detail(twoKeyCase) });
    expect(await screen.findByRole("heading", { level: 1, name: "No title recorded" })).toHaveClass("missing");
    const tabs = screen.getByRole("navigation", { name: "Case sections" });
    expect(within(tabs).getAllByRole("link").map((link) => link.textContent)).toEqual(["Overview", "Timeline · SBX-4", "Timeline · SBX-9", "Trace links", "Graph", "Replay"]);
    expect(within(tabs).getByRole("link", { name: "Trace links" })).toHaveClass("on");
  });

  it("shows a corrupt case's API error as is and still offers Replay", async () => {
    renderApp(`/cases/${corruptCase.bundle_hash}/replay`, { [`/api/cases/${corruptCase.bundle_hash}`]: json(bundleCorrupt, 422) });
    const main = screen.getByRole("main");
    const alert = await within(main).findByRole("alert");
    expect(alert).toHaveTextContent("bundle_corrupt");
    expect(alert).toHaveTextContent("Stored evaluation data failed validation.");
    const tabs = within(main).getByRole("navigation", { name: "Case sections" });
    expect(within(tabs).getAllByRole("link").map((link) => link.textContent)).toEqual(["Overview", "Trace links", "Graph", "Replay"]);
    expect(within(tabs).getByRole("link", { name: "Replay" })).toHaveAttribute("aria-current", "page");
  });

  it("shows loading while the case is fetched", () => {
    renderApp(`/cases/${failCase.bundle_hash}`, { [`/api/cases/${failCase.bundle_hash}`]: "pending" });
    expect(screen.getByText("Loading case…")).toBeInTheDocument();
  });
});
