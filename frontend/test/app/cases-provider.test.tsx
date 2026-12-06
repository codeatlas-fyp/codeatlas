import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CaseSummary, EvaluationJob } from "../../src/api/types";
import cases from "../fixtures/cases.json";
import evaluationStages from "../fixtures/evaluation-stages.json";
import jobsFixture from "../fixtures/jobs.json";
import { calledPaths, json } from "../support/api";
import { renderApp } from "../support/render";

const job = (jobsFixture as EvaluationJob[])[0];
const listed = cases as CaseSummary[];
const caseCalls = (spy: Parameters<typeof calledPaths>[0]) => calledPaths(spy).filter((p) => p === "/api/cases").length;
const nav = () => screen.getByRole("navigation", { name: "Main" });

describe("one shared case list", () => {
  it("loads GET /api/cases once for the sidebar, Overview, Cases and Compare", async () => {
    const { fetchSpy } = renderApp("/overview");
    await screen.findAllByText(listed[0].keys[0], { exact: false });
    fireEvent.click(within(nav()).getByRole("link", { name: /^Cases/ }));
    await screen.findByRole("heading", { level: 1, name: /Cases/ });
    fireEvent.click(within(nav()).getByRole("link", { name: /^Overview/ }));
    await screen.findByRole("heading", { level: 1 });
    expect(caseCalls(fetchSpy)).toBe(1);
  });

  it("never blocks a page: the sidebar shows a small loading state", async () => {
    renderApp("/connections", { "/api/cases": "pending" });
    expect(within(screen.getByRole("group", { name: "Recent cases" })).getByText("Loading…")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { level: 1 })).toBeInTheDocument();
  });

  it("reloads the list once when a finished evaluation's case is not in it", async () => {
    const fresh = { ...job, bundle_hash: "f".repeat(64) };
    const { fetchSpy } = renderApp(`/evaluations/${job.id}`, {
      [`/api/evaluations/${job.id}`]: json(fresh),
      "/api/evaluation-stages": json(evaluationStages),
    });
    await screen.findByRole("link", { name: "View result" });
    await waitFor(() => expect(caseCalls(fetchSpy)).toBe(2));
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(caseCalls(fetchSpy)).toBe(2); // once, not in a loop
  });

  it("does not reload when the finished case is already listed", async () => {
    const known = { ...job, bundle_hash: listed[0].bundle_hash };
    const { fetchSpy } = renderApp(`/evaluations/${job.id}`, {
      [`/api/evaluations/${job.id}`]: json(known),
      "/api/evaluation-stages": json(evaluationStages),
    });
    await screen.findByRole("link", { name: "View result" });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(caseCalls(fetchSpy)).toBe(1);
  });
});
