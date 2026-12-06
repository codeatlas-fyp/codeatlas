import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CaseView, EvaluationComparison, EvaluationJob } from "../../src/api/types";
import { evaluationFor } from "../../src/pages/ComparePage";
import caseView from "../fixtures/case-view.json";
import jobsFixture from "../fixtures/jobs.json";
import linksView from "../fixtures/links-view.json";
import replayMatch from "../fixtures/replay-match.json";
import { calledPaths, json, type Stub } from "../support/api";
import { renderApp } from "../support/render";

const viewA = caseView as CaseView;
const hashA = viewA.bundle_hash;
const hashB = "b".repeat(64);
const viewB: CaseView = { ...viewA, bundle_hash: hashB, summary: { ...viewA.summary, bundle_hash: hashB } };
const [jobA, jobB]: EvaluationJob[] = [
  { ...(jobsFixture as EvaluationJob[])[0], id: "11111111-aaaa-4aaa-8aaa-111111111111", bundle_hash: hashA },
  { ...(jobsFixture as EvaluationJob[])[0], id: "22222222-bbbb-4bbb-8bbb-222222222222", bundle_hash: hashB },
];
const side = (job: EvaluationJob) => ({ evaluation_id: job.id, bundle_hash: job.bundle_hash as string });
const comparison = (directly_comparable: boolean, limitations: string[]): EvaluationComparison => ({
  before: side(jobA), after: side(jobB), directly_comparable, limitations, findings: [], graph_note: "g", semantic_note: "s",
});
const main = () => screen.getByRole("main");
const gate = async () => {
  const heading = await within(main()).findByRole("heading", { name: "Comparability" });
  return heading.closest("section") as HTMLElement;
};

function open(jobs: Stub, compare?: Stub) {
  return renderApp(`/compare?a=${hashA}&b=${hashB}`, {
    "/api/cases": json([viewA.summary, viewB.summary]),
    "/api/evaluations": jobs,
    ...(compare ? { "/api/evaluations/compare": compare } : {}),
    [`/api/cases/${hashA}/view`]: json(viewA), [`/api/cases/${hashA}/links/view`]: json(linksView), [`/api/cases/${hashA}/replay`]: json(replayMatch),
    [`/api/cases/${hashB}/view`]: json(viewB), [`/api/cases/${hashB}/links/view`]: json(linksView), [`/api/cases/${hashB}/replay`]: json({ ...replayMatch, bundle_hash: hashB }),
  });
}

describe("evaluationFor", () => {
  it("finds the evaluation that carries the bundle hash, in API order", () => {
    expect(evaluationFor([jobA, jobB], hashB)).toBe(jobB.id);
    expect(evaluationFor([jobA, { ...jobA, id: "later" }], hashA)).toBe(jobA.id);
    expect(evaluationFor([jobA], hashB)).toBeNull();
    expect(evaluationFor([{ ...jobA, bundle_hash: null }], hashA)).toBeNull();
  });
});

describe("Compare comparability gate", () => {
  it("shows a compatible answer from GET /api/evaluations/compare", async () => {
    const { fetchSpy } = open(json([jobA, jobB]), json(comparison(true, [])));
    const section = await gate();
    expect(await within(section).findByText("Directly comparable")).toBeInTheDocument();
    expect(within(section).getByText("directly_comparable: true")).toBeInTheDocument();
    expect(within(section).queryByRole("list", { name: "Limitations" })).toBeNull();
    expect(calledPaths(fetchSpy)).toContain(`/api/evaluations/compare?before=${jobA.id}&after=${jobB.id}`);
    expect(await within(main()).findByRole("heading", { name: "Side by side" })).toBeInTheDocument();
  });

  it("shows an incompatible answer with every limitation exactly as returned", async () => {
    const limitations = ["Different repository or pull request.", "Source mode is missing or ambiguous for at least one evaluation.", "Different identity map content."];
    open(json([jobA, jobB]), json(comparison(false, limitations)));
    const section = await gate();
    expect(await within(section).findByText("Not directly comparable")).toBeInTheDocument();
    expect(within(section).getByText("directly_comparable: false")).toBeInTheDocument();
    const items = within(within(section).getByRole("list", { name: "Limitations" })).getAllByRole("listitem").map((li) => li.textContent);
    expect(items).toEqual(limitations);
    expect(section.textContent).not.toMatch(/Directly comparable(?!:)/);
  });

  it("cannot verify when either case has no evaluation id, and never calls compare", async () => {
    for (const jobs of [[jobA], [jobB], []]) {
      document.body.innerHTML = "";
      const { fetchSpy } = open(json(jobs));
      const section = await gate();
      expect(await within(section).findByText("Comparability cannot be verified")).toBeInTheDocument();
      expect(section.textContent).not.toMatch(/Directly comparable/);
      expect(calledPaths(fetchSpy).some((p) => p.startsWith("/api/evaluations/compare"))).toBe(false);
      expect(await within(main()).findByRole("heading", { name: "Side by side" })).toBeInTheDocument();
    }
  });

  it.each([
    ["404 evaluation_not_found", 404, "evaluation_not_found"],
    ["409 evaluation_incomplete", 409, "evaluation_incomplete"],
    ["500 internal_error", 500, "internal_error"],
  ])("cannot verify when the compare request fails (%s)", async (_name, status, code) => {
    // The API's flat error shape (api/app._flat_error): a coded HTTPException without a message.
    open(json([jobA, jobB]), json({ error: { code, message: "The request was rejected.", details: {} } }, status));
    const section = await gate();
    expect(await within(section).findByText("Comparability cannot be verified")).toBeInTheDocument();
    expect(section.textContent).toContain(code);
    expect(section.textContent).not.toMatch(/Directly comparable/);
  });

  it("cannot verify when the evaluation history fails to load", async () => {
    open(json({ error: { code: "internal_error", message: "database is locked", details: {} } }, 500));
    const section = await gate();
    expect(await within(section).findByText("Comparability cannot be verified")).toBeInTheDocument();
    expect(section).toHaveTextContent("database is locked");
  });
});
