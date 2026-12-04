import test from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { App, GraphVisualization, SemanticProvenance, api, findingLabel } from "../.test-build/main.js";

test("initial view identifies the real evaluation workflow", () => {
  const html = renderToStaticMarkup(React.createElement(App));
  assert.match(html, /Start an evaluation/);
  assert.match(html, /Select an evaluation to inspect its progress and evidence/);
  assert.match(html, /Connections and classic view/);
  assert.match(html, /Workspace navigation/);
  assert.match(html, /href="#history"/);
  assert.doesNotMatch(html, /href="#evidence"/);
  assert.match(html, /At least two completed evaluations are needed/);
});

test("comparison labels distinguish missing evidence and severity changes", () => {
  assert.equal(findingLabel("not_comparable"), "not comparable");
  assert.equal(findingLabel("severity_changed"), "severity changed");
});

test("graph displays recorded direction and uncertainty without inventing edges", () => {
  const graph = { status: "incomplete", limitations: [], nodes: [
    { id: "a", kind: "function", entity_id: "module.a" },
    { id: "b", kind: "function", entity_id: "module.b" },
  ], edges: [
    { id: "one", src: "a", dst: "b", kind: "CALLS", confident: false },
    { id: "missing", src: "a", dst: "unknown", kind: "CALLS", confident: true },
  ] };
  const html = renderToStaticMarkup(React.createElement(GraphVisualization, { graph }));
  assert.match(html, /Showing 2 of 2 nodes and 1 of 2 edges/);
  assert.match(html, /class="graph-edge uncertain"/);
  assert.match(html, /CALLS: a to b/);
  assert.match(html, /module\.a/);
  assert.doesNotMatch(html, /a to unknown/);
});

test("API errors expose the server's safe message", async () => {
  const previous = globalThis.fetch;
  globalThis.fetch = async () => new Response(
    JSON.stringify({ error: { message: { message: "Reconnect GitHub." } } }),
    { status: 409, headers: { "Content-Type": "application/json" } },
  );
  try {
    await assert.rejects(api("/api/evaluations"), /Reconnect GitHub/);
  } finally {
    globalThis.fetch = previous;
  }
});

test("verdict shows that semantic links are unverified and a provisional C9 next to it", () => {
  const c9 = { case: "C9", outcome: "SATISFIED", severity: "none", evidence_ids: [],
    message: "PROVISIONAL: all 1 changed non-test entities have a ticket key AND a semantic match, but 1 rest only on an unverified semantic suggestion: pkg.fees.calc (criterion SBX-4:v1:ac1, fused rank 2, gate review; commit abc; suggestion not accepted). Suggestions are not confirmed traceability." };
  const html = renderToStaticMarkup(React.createElement(SemanticProvenance, { checks: [c9], rulesetVersion: "C1@1,C9@4" }));
  assert.match(html, /role="note"/);
  assert.match(html, /aria-label="Semantic provenance"/);
  assert.match(html, /unverified suggestions, not confirmed traceability/);
  assert.match(html, /including PASS/);
  assert.match(html, /PROVISIONAL: rests on an unverified semantic suggestion/);
  assert.match(html, /criterion SBX-4:v1:ac1/);
  assert.doesNotMatch(html, /cannot affect PASS|never decide PASS/);
  assert.doesNotMatch(html, /earlier C9 version/);
  const none = renderToStaticMarkup(React.createElement(SemanticProvenance, { checks: [], rulesetVersion: "C1@1,C9@4" }));
  assert.match(none, /no result recorded/);
});

test("an older C9 bundle never gets the PROVISIONAL label and says why", () => {
  const c9 = { case: "C9", outcome: "SATISFIED", severity: "none", evidence_ids: [],
    message: "All 1 changed non-test entities are explained by their commit's ticket or by semantic candidates." };
  const html = renderToStaticMarkup(React.createElement(SemanticProvenance, { checks: [c9], rulesetVersion: "C1@1,C9@3" }));
  assert.doesNotMatch(html, /PROVISIONAL: rests on an unverified semantic suggestion/);
  assert.doesNotMatch(html, /semantic-provenance provisional/);
  assert.match(html, /earlier C9 version/);
  assert.match(html, /unverified suggestions, not confirmed traceability/);
});

test("evaluation request sends a chosen profile and omits the default", async () => {
  const { evaluationRequest } = await import("../.test-build/main.js");
  assert.deepEqual(evaluationRequest(3, ""), { pull_request_number: 3 });
  assert.deepEqual(evaluationRequest(3, "team-a"), { pull_request_number: 3, profile_id: "team-a" });
});

test("profile selector lists named profiles and disables invalid ones", async () => {
  const { ProfileSelect } = await import("../.test-build/main.js");
  const profiles = [
    { id: null, label: "Built-in default policy, empty identity map", available: true },
    { id: "team-a", label: "Team A policy", policy_hash: "abcdef0123456789", people: 2, available: true },
    { id: "broken", label: "broken", available: false },
  ];
  const html = renderToStaticMarkup(React.createElement(ProfileSelect, { profiles, value: "", onChange: () => {} }));
  assert.match(html, /Policy and identity profile/);
  assert.match(html, /Team A policy · 2 people · policy abcdef012345/);
  assert.match(html, /<option value="broken" disabled="">broken · unavailable/);
  assert.equal((html.match(/Built-in default/g) || []).length, 1);
});
