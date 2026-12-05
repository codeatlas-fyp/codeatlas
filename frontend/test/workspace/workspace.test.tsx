// The eight tests from the old test/application.test.mjs (node:test on an SSR build),
// ported to Vitest with the same assertions, plus one live-render check.
import { render, screen } from "@testing-library/react";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { request as api } from "../../src/api/client";
import { GraphVisualization } from "../../src/features/workspace/GraphVisualization";
import { evaluationRequest, findingLabel } from "../../src/features/workspace/helpers";
import { ProfileSelect } from "../../src/features/workspace/ProfileSelect";
import { SemanticProvenance } from "../../src/features/workspace/SemanticProvenance";
import { Workspace } from "../../src/features/workspace/Workspace";
import { json, stubApi } from "../support/api";

describe("existing workspace", () => {
  it("initial view identifies the real evaluation workflow", () => {
    const html = renderToStaticMarkup(<MemoryRouter><Workspace /></MemoryRouter>);
    expect(html).toMatch(/Start an evaluation/);
    expect(html).toMatch(/Select an evaluation to inspect its progress and evidence/);
    expect(html).toMatch(/<a class="btn ghost" href="\/classic">Classic view ↗<\/a>/);
    expect(html).toMatch(/Workspace navigation/);
    expect(html).toMatch(/href="#history"/);
    expect(html).not.toMatch(/href="#evidence"/);
    expect(html).toMatch(/At least two completed evaluations are needed/);
  });

  it("links to /app screens, never to the classic /setup page", () => {
    const html = renderToStaticMarkup(<MemoryRouter><Workspace /></MemoryRouter>);
    expect(html).toMatch(/href="\/connections"[^>]*>Connections<\/a>/);
    expect(html).not.toMatch(/href="\/setup"/);
    expect(html).not.toMatch(/Connections and classic view/);
  });

  it("comparison labels distinguish missing evidence and severity changes", () => {
    expect(findingLabel("not_comparable")).toBe("not comparable");
    expect(findingLabel("severity_changed")).toBe("severity changed");
  });

  it("graph displays recorded direction and uncertainty without inventing edges", () => {
    const graph = { status: "incomplete", limitations: [], nodes: [
      { id: "a", kind: "function", entity_id: "module.a" },
      { id: "b", kind: "function", entity_id: "module.b" },
    ], edges: [
      { id: "one", src: "a", dst: "b", kind: "CALLS", confident: false },
      { id: "missing", src: "a", dst: "unknown", kind: "CALLS", confident: true },
    ] };
    const html = renderToStaticMarkup(React.createElement(GraphVisualization, { graph }));
    expect(html).toMatch(/Showing 2 of 2 nodes and 1 of 2 edges/);
    expect(html).toMatch(/class="graph-edge uncertain"/);
    expect(html).toMatch(/CALLS: a to b/);
    expect(html).toMatch(/module\.a/);
    expect(html).not.toMatch(/a to unknown/);
  });

  it("API errors expose the server's safe message", async () => {
    stubApi({ "/api/evaluations": json({ error: { message: { message: "Reconnect GitHub." } } }, 409) });
    await expect(api("/api/evaluations")).rejects.toThrow(/Reconnect GitHub/);
  });

  it("verdict shows that semantic links are unverified and a provisional C9 next to it", () => {
    const c9 = { case: "C9", outcome: "SATISFIED", severity: "none", evidence_ids: [],
      message: "PROVISIONAL: all 1 changed non-test entities have a ticket key AND a semantic match, but 1 rest only on an unverified semantic suggestion: pkg.fees.calc (criterion SBX-4:v1:ac1, fused rank 2, gate review; commit abc; suggestion not accepted). Suggestions are not confirmed traceability." };
    const html = renderToStaticMarkup(React.createElement(SemanticProvenance, { checks: [c9], rulesetVersion: "C1@1,C9@4" }));
    expect(html).toMatch(/role="note"/);
    expect(html).toMatch(/aria-label="Semantic provenance"/);
    expect(html).toMatch(/unverified suggestions, not confirmed traceability/);
    expect(html).toMatch(/including PASS/);
    expect(html).toMatch(/PROVISIONAL: rests on an unverified semantic suggestion/);
    expect(html).toMatch(/criterion SBX-4:v1:ac1/);
    expect(html).not.toMatch(/cannot affect PASS|never decide PASS/);
    expect(html).not.toMatch(/earlier C9 version/);
    const none = renderToStaticMarkup(React.createElement(SemanticProvenance, { checks: [], rulesetVersion: "C1@1,C9@4" }));
    expect(none).toMatch(/no result recorded/);
  });

  it("an older C9 bundle never gets the PROVISIONAL label and says why", () => {
    const c9 = { case: "C9", outcome: "SATISFIED", severity: "none", evidence_ids: [],
      message: "All 1 changed non-test entities are explained by their commit's ticket or by semantic candidates." };
    const html = renderToStaticMarkup(React.createElement(SemanticProvenance, { checks: [c9], rulesetVersion: "C1@1,C9@3" }));
    expect(html).not.toMatch(/PROVISIONAL: rests on an unverified semantic suggestion/);
    expect(html).not.toMatch(/semantic-provenance provisional/);
    expect(html).toMatch(/earlier C9 version/);
    expect(html).toMatch(/unverified suggestions, not confirmed traceability/);
  });

  it("evaluation request sends a chosen profile and omits the default", () => {
    expect(evaluationRequest(3, "")).toEqual({ pull_request_number: 3 });
    expect(evaluationRequest(3, "team-a")).toEqual({ pull_request_number: 3, profile_id: "team-a" });
  });

  it("profile selector lists named profiles and disables invalid ones", () => {
    const profiles = [
      { id: null, label: "Built-in default policy, empty identity map", available: true },
      { id: "team-a", label: "Team A policy", policy_hash: "abcdef0123456789", people: 2, available: true },
      { id: "broken", label: "broken", available: false },
    ];
    const html = renderToStaticMarkup(React.createElement(ProfileSelect, { profiles, value: "", onChange: () => {} }));
    expect(html).toMatch(/Policy and identity profile/);
    expect(html).toMatch(/Team A policy · 2 people · policy abcdef012345/);
    expect(html).toMatch(/<option value="broken" disabled="">broken · unavailable/);
    expect((html.match(/Built-in default/g) || []).length).toBe(1);
  });

  it("in the browser, shows a failed load's API message as is", async () => {
    stubApi({ "/api/setup": json({ error: { code: "request_rejected", message: { code: "github_auth", message: "GitHub rejected the saved token. Reconnect GitHub and retry." } } }, 409) });
    render(<MemoryRouter><Workspace /></MemoryRouter>);
    expect(await screen.findByRole("alert")).toHaveTextContent("GitHub rejected the saved token. Reconnect GitHub and retry.");
  });
});

describe("workspace result", () => {
  it("opens the evidence in the React case page", async () => {
    const hash = "c".repeat(64);
    stubApi({
      "/api/setup": json({ project: { jira_project: "P", github_repository: "o/r" }, source_mode: "fixtures" }),
      "/api/evaluations": json([{ id: "e1", repository: "o/r", pull_request_number: 1, status: "succeeded", stage: "complete", created_at: "2026-12-05T10:00:00Z", verdict: "PASS", error: null, events: [] }]),
      "/api/evaluations/e1": json({ id: "e1", repository: "o/r", pull_request_number: 1, status: "succeeded", stage: "complete", created_at: "2026-12-05T10:00:00Z", verdict: "PASS", error: null, events: [] }),
      "/api/evaluations/e1/case": json({ bundle_hash: hash, verdict: { value: "PASS", results: [], ruleset_version: "C1@1" }, bundle: { policy_source: null }, collection_notes: [] }),
      "/api/evaluation-profiles": json({ configured: false, profiles: [] }),
      "/api/jira/projects": json([]), "/api/github/repositories": json([]), "/api/github/repositories/o/r/pull-requests": json([]),
    });
    render(<MemoryRouter><Workspace /></MemoryRouter>);
    const history = await screen.findByRole("button", { name: /o\/r · #1/ });
    history.click();
    const link = await screen.findByRole("link", { name: "Open detailed evidence" });
    expect(link).toHaveAttribute("href", `/cases/${hash}`);
  });
});
