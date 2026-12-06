import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { EvaluationComparison, EvaluationJob } from "../../src/api/types";
import { compareEvaluationsHref, fieldText, previousEvaluation } from "../../src/pages/EvaluationComparePage";
import evaluationStages from "../fixtures/evaluation-stages.json";
import jobsFixture from "../fixtures/jobs.json";
import { calledPaths, json } from "../support/api";
import { renderApp } from "../support/render";

const base = (jobsFixture as EvaluationJob[])[0];
const older: EvaluationJob = { ...base, id: "aaaaaaaa-0000-4000-8000-000000000001", created_at: "2026-12-01T10:00:00Z", bundle_hash: "a".repeat(64) };
const newer: EvaluationJob = { ...base, id: "bbbbbbbb-0000-4000-8000-000000000002", created_at: "2026-12-05T10:00:00Z", bundle_hash: "b".repeat(64) };
const otherPr: EvaluationJob = { ...older, id: "cccccccc-0000-4000-8000-000000000003", pull_request_number: base.pull_request_number + 1 };
const failedEarlier: EvaluationJob = { ...older, id: "dddddddd-0000-4000-8000-000000000004", created_at: "2026-12-03T10:00:00Z", bundle_hash: null };
const side = (job: EvaluationJob, verdict: string) => ({
  evaluation_id: job.id, bundle_hash: job.bundle_hash as string, repo: job.repository, pr_number: job.pull_request_number,
  source_mode: "fixtures", verdict, ruleset_version: "C1@1,C9@6", graph: { entities: 12, edges: 30 }, policy_source: null,
});
const comparison: EvaluationComparison = {
  before: side(older, "FAIL"), after: side(newer, "PASS"), directly_comparable: false,
  limitations: ["Different collection cutoffs; external source states may differ."],
  findings: [
    { case: "C3", change: "resolved", before: { outcome: "VIOLATED", severity: "block" }, after: { outcome: "SATISFIED", severity: "block" } },
    { case: "C7", change: "not_comparable", before: null, after: { outcome: "SATISFIED", severity: "review" } },
  ],
  graph_note: "Legacy graph counts are shown; missing edge provenance prevents a reliable graph difference.",
  semantic_note: "Legacy rankings lack gate and corpus provenance; semantic decisions cannot be compared.",
};
const main = () => screen.getByRole("main");

describe("previousEvaluation", () => {
  it("picks the newest earlier evaluation of the same PR that has a bundle", () => {
    expect(previousEvaluation([newer, failedEarlier, otherPr, older], newer)?.id).toBe(older.id);
    expect(previousEvaluation([newer, older], older)).toBeNull();
    expect(previousEvaluation([newer, older], { ...newer, bundle_hash: null })).toBeNull();
    expect(previousEvaluation([newer, otherPr], newer)).toBeNull();
  });

  it("builds the compare link and prints fields as returned", () => {
    expect(compareEvaluationsHref("a b", "c")).toBe("/evaluations/compare?before=a%20b&after=c");
    expect(fieldText({ entities: 12, edges: 30 })).toBe("entities: 12 · edges: 30");
    expect(fieldText(null)).toBe("null");
  });
});

describe("Compare with previous run", () => {
  it("is offered on the Evaluations list only where an earlier run exists", async () => {
    renderApp("/evaluations", { "/api/evaluations": json([newer, failedEarlier, older]), "/api/evaluation-stages": json(evaluationStages) });
    const links = await within(main()).findAllByRole("link", { name: /with the previous run$/ });
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAttribute("href", compareEvaluationsHref(older.id, newer.id));
  });

  it("is offered on the Run page of a finished run with an earlier one", async () => {
    renderApp(`/evaluations/${newer.id}`, {
      [`/api/evaluations/${newer.id}`]: json(newer), "/api/evaluations": json([newer, older]), "/api/evaluation-stages": json(evaluationStages),
    });
    const link = await within(main()).findByRole("link", { name: "Compare with previous run" });
    expect(link).toHaveAttribute("href", compareEvaluationsHref(older.id, newer.id));
  });

  it("shows every field, change label, limitation and note exactly as returned", async () => {
    const { fetchSpy } = renderApp(compareEvaluationsHref(older.id, newer.id), { "/api/evaluations/compare": json(comparison) });
    expect(await within(main()).findByText("Not directly comparable")).toBeInTheDocument();
    expect(within(main()).getByText("directly_comparable: false")).toBeInTheDocument();
    expect(within(within(main()).getByRole("list", { name: "Limitations" })).getByText(comparison.limitations[0])).toBeInTheDocument();
    for (const key of Object.keys(comparison.before)) expect(within(main()).getByRole("rowheader", { name: key })).toBeInTheDocument();
    expect(within(main()).getByRole("rowheader", { name: "graph" }).closest("tr")).toHaveTextContent("entities: 12 · edges: 30");
    expect(within(main()).getByText("resolved")).toHaveClass("tag");
    expect(within(main()).getByText("not_comparable")).toHaveClass("tag");
    expect(within(main()).getByRole("rowheader", { name: "C3" }).closest("tr")).toHaveTextContent("VIOLATED · blockSATISFIED · block");
    expect(within(main()).getByText(comparison.graph_note)).toBeInTheDocument();
    expect(within(main()).getByText(comparison.semantic_note)).toBeInTheDocument();
    expect(calledPaths(fetchSpy)).toContain(`/api/evaluations/compare?before=${older.id}&after=${newer.id}`);
  });

  it("shows the API's error as sent", async () => {
    renderApp(compareEvaluationsHref(older.id, newer.id), { "/api/evaluations/compare": json({ error: { code: "evaluation_incomplete", message: "The request was rejected.", details: {} } }, 409) });
    expect((await within(main()).findAllByText("The request was rejected.")).length).toBeGreaterThan(0);
  });
});
