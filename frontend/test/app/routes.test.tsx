import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import caseView from "../fixtures/case-view.json";
import graph from "../fixtures/graph.json";
import linksView from "../fixtures/links-view.json";
import replayMatch from "../fixtures/replay-match.json";
import requirementView from "../fixtures/requirement-view.json";
import semanticRuns from "../fixtures/semantic-runs.json";
import { json } from "../support/api";
import { caseRoutes, caseTabRoutes, renderApp } from "../support/render";

const viewHash = caseView.bundle_hash;

// [path under /app, expected level-1 heading]
const pages: [string, string][] = [
  ["/overview", "Overview"],
  ["/evaluate", "Evaluations"], // the existing workspace keeps its own heading
  ["/evaluations", "Evaluations"],
  ["/evaluations/ev_3f1a0001", "Run"],
  ["/compare?before=ev_a&after=ev_b", "Compare two evaluations"],
  ["/cases", "Cases"],
  ["/connections", "Connections"],
  ["/project", "Project"],
];

describe("routes", () => {
  it.each(pages)("%s renders its page inside the shell", async (path, heading) => {
    renderApp(path, { "/api/evaluation-profiles": "pending", "/api/jira/projects": "pending", "/api/github/repositories": "pending" });
    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: "Main navigation" })).toBeInTheDocument();
    expect(screen.getByRole("main")).toBeInTheDocument();
  });

  it("/ lands on the Overview home", async () => {
    renderApp("/");
    expect(await screen.findByRole("heading", { level: 1, name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Overview" })).toHaveAttribute("aria-current", "page");
  });

  it("/evaluate still runs the existing workspace", async () => {
    renderApp("/evaluate", { "/api/evaluation-profiles": "pending", "/api/jira/projects": "pending", "/api/github/repositories": "pending" });
    expect(await screen.findByText("Start an evaluation")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Evaluate" })).toHaveAttribute("aria-current", "page");
  });

  it.each([
    [`/cases/${viewHash}`, "Overview", "Why this verdict"],
    [`/cases/${viewHash}/replay`, "Replay", "MATCH: same verdict, same hash"],
  ])("%s opens the case with the %s tab current and real content", async (path, tab, content) => {
    renderApp(path, caseRoutes(viewHash, json(caseView), json(replayMatch)));
    const tabs = await screen.findByRole("navigation", { name: "Case sections" });
    expect(within(tabs).getByRole("link", { name: new RegExp(`^${tab}`) })).toHaveAttribute("aria-current", "page");
    expect(await screen.findByText(content)).toBeInTheDocument();
    expect(screen.queryByText("This screen is not built yet")).toBeNull();
  });

  it.each([
    [`/cases/${viewHash}/requirements/SBX-4`, "Timeline", "SBX-4: what happened, in order"],
    [`/cases/${viewHash}/links`, "Trace links", "Every link and why"],
  ])("%s opens the %s tab with real content", async (path, tab, heading) => {
    renderApp(path, {
      ...caseRoutes(viewHash, json(caseView), json(replayMatch)),
      ...caseTabRoutes(viewHash, "SBX-4", { requirement: json(requirementView), links: json(linksView), runs: json(semanticRuns), graph: json(graph) }),
    });
    const tabs = await screen.findByRole("navigation", { name: "Case sections" });
    expect(within(tabs).getByRole("link", { name: tab })).toHaveAttribute("aria-current", "page");
    expect(await screen.findByRole("heading", { name: heading })).toBeInTheDocument();
    expect(screen.queryByText("This screen is not built yet")).toBeNull();
  });

  // Built in this batch's later commits; until then these tabs are placeholders.
  it.each([
    [`/cases/${viewHash}/graph`, "Graph"],
  ])("%s opens the case with the %s tab current", async (path, tab) => {
    renderApp(path, caseRoutes(viewHash, json(caseView), json(replayMatch)));
    const tabs = await screen.findByRole("navigation", { name: "Case sections" });
    expect(within(tabs).getByRole("link", { name: tab })).toHaveAttribute("aria-current", "page");
  });

  it.each(["/nope", "/cases/abc/unknown-tab", "/evaluations/1/2/3"])("%s shows Not found", async (path) => {
    renderApp(path);
    expect(await screen.findByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByText("This link does not match any page or stored case.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to Overview" })).toHaveAttribute("href", "/overview");
    expect(screen.getByRole("link", { name: "All cases" })).toHaveAttribute("href", "/cases");
  });

  it("placeholders name the API they will read", async () => {
    renderApp("/evaluations/ev_3f1a0001");
    expect(await screen.findByText("GET /api/evaluations/ev_3f1a0001")).toBeInTheDocument();
    expect(screen.getByText("GET /api/evaluation-stages")).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Breadcrumb" })).toHaveTextContent("Evaluations›ev_3f1a0…");
  });

  it("compare shows the selected evaluations from the query string", async () => {
    renderApp("/compare?before=ev_aaaaaaaaaa&after=ev_bbbbbbbbbb");
    expect(await screen.findByText("ev_aaaaa…")).toBeInTheDocument();
    expect(screen.getByText("ev_bbbbb…")).toBeInTheDocument();
  });
});
