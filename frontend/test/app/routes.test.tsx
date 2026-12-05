import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import cases from "../fixtures/cases.json";
import { renderApp } from "../support/render";

const failHash = cases[0].bundle_hash;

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
    [`/cases/${failHash}`, "Overview"],
    [`/cases/${failHash}/requirements/SBX-2`, "Timeline"],
    [`/cases/${failHash}/links`, "Trace links"],
    [`/cases/${failHash}/graph`, "Graph"],
    [`/cases/${failHash}/replay`, "Replay"],
  ])("%s opens the case with the %s tab current", async (path, tab) => {
    renderApp(path, { [`/api/cases/${failHash}`]: { body: { summary: cases[0], change: {}, verdict: {}, collection_notes: [] } } });
    const tabs = await screen.findByRole("navigation", { name: "Case sections" });
    expect(within(tabs).getByRole("link", { name: tab })).toHaveAttribute("aria-current", "page");
    expect(screen.getByText("This screen is not built yet")).toBeInTheDocument();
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
