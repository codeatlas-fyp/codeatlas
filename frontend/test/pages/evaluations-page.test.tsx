import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { EvaluationJob } from "../../src/api/types";
import { compareHref } from "../../src/pages/EvaluationsPage";
import evaluationStages from "../fixtures/evaluation-stages.json";
import jobsFixture from "../fixtures/jobs.json";
import { json, type Stub } from "../support/api";
import { renderApp } from "../support/render";

const jobs = jobsFixture as EvaluationJob[];
const main = () => screen.getByRole("main");
const rows = () => within(within(main()).getByRole("table")).getAllByRole("row").slice(1);
const failedJob: EvaluationJob = {
  ...jobs[0], id: "ev-failed", status: "failed", stage: "resolve_change", bundle_hash: null, verdict: null,
  safe_error_code: "github_auth", error: "GitHub rejected the saved token. Reconnect GitHub and retry.", completed_at: null,
};
const open = (list: Stub) => renderApp("/evaluations", { "/api/evaluations": list, "/api/evaluation-stages": json(evaluationStages) });

describe("Evaluations page", () => {
  it("lists every job as sent: PR, status, attempt, stage label, time and verdict, with Run and Case links", async () => {
    open(json(jobs));
    await within(main()).findByRole("table");
    expect(rows()).toHaveLength(jobs.length);
    const first = rows()[0];
    const job = jobs[0];
    expect(within(first).getByText(`${job.repository} · PR #${job.pull_request_number}`)).toBeInTheDocument();
    expect(within(first).getByText(job.status)).toHaveClass("tag");
    expect(within(first).getByText(`attempt ${job.attempt}`)).toBeInTheDocument();
    expect(within(first).getByText(evaluationStages.stages.find((s) => s.id === job.stage)!.label)).toBeInTheDocument();
    expect(within(first).getByText(job.verdict!)).toHaveClass("stamp");
    expect(within(first).getByRole("link", { name: /^Run of PR/ })).toHaveAttribute("href", `/evaluations/${job.id}`);
    expect(within(first).getByRole("link", { name: /^Case of PR/ })).toHaveAttribute("href", `/cases/${job.bundle_hash}`);
  });

  it("shows a failed job's code and message as sent, with no case link or compare box", async () => {
    open(json([failedJob, ...jobs]));
    await within(main()).findByRole("table");
    const failed = rows()[0];
    expect(within(failed).getByText("github_auth")).toHaveClass("tag", "fail");
    expect(within(failed).getByText(failedJob.error!)).toBeInTheDocument();
    expect(within(failed).queryByRole("link", { name: /^Case of/ })).toBeNull();
    expect(within(failed).queryByRole("checkbox")).toBeNull();
  });

  it("selects two finished evaluations and links to Compare with their cases", async () => {
    open(json(jobs));
    await within(main()).findByRole("table");
    expect(within(main()).getByText("Select two finished evaluations to compare (0/2)")).toBeInTheDocument();
    fireEvent.click(within(rows()[0]).getByRole("checkbox"));
    fireEvent.click(within(rows()[1]).getByRole("checkbox"));
    expect(within(main()).getByRole("link", { name: "Compare 2 selected" })).toHaveAttribute("href", compareHref(jobs[0].bundle_hash!, jobs[1].bundle_hash!));
  });

  it("shows loading, empty and error states", async () => {
    const loading = open("pending");
    expect(within(main()).getByText("Loading evaluations…")).toBeInTheDocument();
    loading.unmount();
    const empty = open(json([]));
    expect(await within(main()).findByRole("heading", { name: "No evaluations yet" })).toBeInTheDocument();
    empty.unmount();
    open(json({ error: { code: "internal_error", message: "History is unavailable.", details: {} } }, 500));
    expect(await within(main()).findByText("History is unavailable.")).toBeInTheDocument();
  });

  it("builds the compare link from case hashes", () => {
    expect(compareHref("a/b", "c")).toBe("/compare?a=a%2Fb&b=c");
  });
});
