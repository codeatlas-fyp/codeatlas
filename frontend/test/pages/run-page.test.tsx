import { act, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { EvaluationJob, EvaluationStages } from "../../src/api/types";
import { FIRST_DELAY, MAX_DELAY, nextDelay, usePolling } from "../../src/hooks/usePolling";
import { ACTION_LINKS, failureAction, isTerminal } from "../../src/pages/RunPage";
import evaluationStages from "../fixtures/evaluation-stages.json";
import jobsFixture from "../fixtures/jobs.json";
import { json } from "../support/api";
import { renderApp } from "../support/render";

const stages = evaluationStages as EvaluationStages;
const done = (jobsFixture as EvaluationJob[])[0];
const running: EvaluationJob = { ...done, status: "running", stage: "semantic", completed_at: null, bundle_hash: null, verdict: null,
  events: done.events.filter((e) => ["queued", "resolve_change", "semantic"].includes(e.stage)).slice(0, 4) };
const failed = (code: string, message: string): EvaluationJob => ({ ...running, status: "failed", safe_error_code: code, error: message, completed_at: "2026-12-05T17:02:00Z" });
const main = () => screen.getByRole("main");
const open = (job: unknown) => renderApp(`/evaluations/${done.id}`, { [`/api/evaluations/${done.id}`]: json(job), "/api/evaluation-stages": json(stages) });

afterEach(() => { vi.useRealTimers(); });

describe("polling helpers", () => {
  it("backs off from 1.8 s to at most 5 s", () => {
    expect(FIRST_DELAY).toBe(1800);
    expect(nextDelay(1800)).toBe(2700);
    expect(nextDelay(4000)).toBe(MAX_DELAY);
  });

  it("is terminal when the API lists the status as terminal or the job has completed", () => {
    expect(isTerminal(done, { state: "ready", data: stages })).toBe(true);
    expect(isTerminal(running, { state: "ready", data: stages })).toBe(false);
    expect(isTerminal({ ...running, completed_at: "2026-12-05T17:02:00Z" }, { state: "loading" })).toBe(true);
  });

  it("maps a failure code to the API's action, falling back to the fallback code", () => {
    expect(failureAction("github_auth", stages)?.action).toBe(stages.failure_codes.find((f) => f.code === "github_auth")!.action);
    expect(failureAction("not-a-known-code", stages)?.action).toBe(stages.failure_codes.find((f) => f.code === stages.fallback_failure_code)!.action);
  });
});

function Probe({ load, isDone }: { load: () => Promise<number>; isDone: (n: number) => boolean }) {
  const r = usePolling(() => load(), "k", isDone);
  return <p>{r.state === "ready" ? `value ${r.data}` : r.state}</p>;
}

describe("usePolling", () => {
  it("polls with back-off until the answer is final, then stops", async () => {
    vi.useFakeTimers();
    let n = 0;
    const load = vi.fn(async () => ++n);
    render(<Probe load={load} isDone={(v) => v >= 3} />);
    await act(async () => { await Promise.resolve(); });
    expect(load).toHaveBeenCalledTimes(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(FIRST_DELAY); });
    expect(load).toHaveBeenCalledTimes(2);
    await act(async () => { await vi.advanceTimersByTimeAsync(nextDelay(FIRST_DELAY)); });
    expect(load).toHaveBeenCalledTimes(3);
    expect(screen.getByText("value 3")).toBeInTheDocument();
    await act(async () => { await vi.advanceTimersByTimeAsync(MAX_DELAY * 3); });
    expect(load).toHaveBeenCalledTimes(3);
  });

  it("stops on unmount and while the tab is hidden, and resumes when visible", async () => {
    vi.useFakeTimers();
    const load = vi.fn(async () => 1);
    const { unmount } = render(<Probe load={load} isDone={() => false} />);
    await act(async () => { await Promise.resolve(); });
    Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true });
    await act(async () => { await vi.advanceTimersByTimeAsync(MAX_DELAY * 2); });
    const whileHidden = load.mock.calls.length;
    await act(async () => { await vi.advanceTimersByTimeAsync(MAX_DELAY * 2); });
    expect(load.mock.calls.length).toBe(whileHidden);
    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); await Promise.resolve(); });
    expect(load.mock.calls.length).toBe(whileHidden + 1);
    unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(MAX_DELAY * 3); });
    expect(load.mock.calls.length).toBe(whileHidden + 1);
  });
});

describe("Run page", () => {
  it("builds the stepper from /api/evaluation-stages and shows a finished run with its result", async () => {
    open(done);
    const list = await within(main()).findByRole("list", { name: "Evaluation stages" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(stages.stages.length);
    expect(items.map((li) => li.querySelector("span:nth-child(2)")?.firstChild?.textContent)).toEqual(stages.stages.map((s) => s.label));
    expect(items.every((li) => li.classList.contains("done"))).toBe(true);
    expect(within(main()).getByRole("heading", { level: 1, name: stages.stages.find((s) => s.id === done.stage)!.label })).toBeInTheDocument();
    expect(within(main()).getByRole("link", { name: "View result" })).toHaveAttribute("href", `/cases/${done.bundle_hash}`);
    expect(within(main()).getByText(done.verdict!)).toHaveClass("stamp");
    expect(within(main()).getByRole("heading", { name: `Event log ${done.events.length}` })).toBeInTheDocument();
    expect(within(main()).queryByRole("button", { name: /retry|cancel/i })).toBeNull();
  });

  it("marks the current stage while running and keeps polling until the job finishes", async () => {
    let calls = 0;
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/evaluation-stages")) return new Response(JSON.stringify(stages), { status: 200 });
      if (url.endsWith(`/api/evaluations/${done.id}`)) { calls += 1; return new Response(JSON.stringify(calls < 2 ? running : done), { status: 200 }); }
      return new Response(JSON.stringify({ setup: true, source_mode: "live", jira: { connected: false }, github: { connected: false }, project: null }), { status: url.endsWith("/api/setup") ? 200 : 404 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const { MemoryRouter } = await import("react-router");
    const { AppRoutes } = await import("../../src/app/router");
    render(<MemoryRouter initialEntries={[`/evaluations/${done.id}`]}><AppRoutes /></MemoryRouter>);
    const current = await within(main()).findByText((_, el) => el?.tagName === "LI" && el.classList.contains("now"));
    expect(current).toHaveTextContent(stages.stages.find((s) => s.id === "semantic")!.label);
    expect(current).toHaveAttribute("aria-current", "step");
    await waitFor(() => expect(within(main()).getByRole("link", { name: "View result" })).toBeInTheDocument(), { timeout: 6000 });
    expect(calls).toBe(2);
  });

  it("shows a failure's code and message as sent, with the API's action as a link", async () => {
    open(failed("github_auth", "GitHub rejected the saved token. Reconnect GitHub and retry."));
    const alert = await within(main()).findByRole("alert");
    expect(within(alert).getByText("github_auth")).toHaveClass("tag", "fail");
    expect(within(alert).getByText("GitHub rejected the saved token. Reconnect GitHub and retry.")).toBeInTheDocument();
    const action = stages.failure_codes.find((f) => f.code === "github_auth")!.action;
    expect(within(alert).getByRole("link", { name: ACTION_LINKS[action].label })).toHaveAttribute("href", ACTION_LINKS[action].to);
    const list = within(main()).getByRole("list", { name: "Evaluation stages" });
    expect(list.querySelector("li.failed")).toHaveTextContent(stages.stages.find((s) => s.id === running.stage)!.label);
  });

  it("shows base_not_in_history with its message and a way to refresh the pull requests", async () => {
    const message = stages.failure_codes.find((f) => f.code === "base_not_in_history")!.message;
    open(failed("base_not_in_history", message));
    const alert = await within(main()).findByRole("alert");
    expect(within(alert).getByText("base_not_in_history")).toHaveClass("tag", "fail");
    expect(within(alert).getByText(message)).toBeInTheDocument();
    expect(within(alert).getByRole("link", { name: ACTION_LINKS.refresh_prs.label })).toHaveAttribute("href", "/evaluate");
  });

  it("shows worker_lost as a terminal failure with no action button", async () => {
    open(failed("worker_lost", "The worker stopped repeatedly before finishing this evaluation."));
    const alert = await within(main()).findByRole("alert");
    expect(within(alert).getByText("worker_lost")).toBeInTheDocument();
    expect(within(alert).queryByRole("link")).toBeNull();
  });

  it("says when no worker has picked the job up for 20 seconds", async () => {
    const queued = { ...running, stage: "queued", started_at: null, events: running.events.slice(0, 1), created_at: new Date(Date.now() - 60_000).toISOString() };
    open(queued);
    expect(await within(main()).findByText(/Waiting for a worker: no worker has picked up this evaluation for \d+ s/)).toBeInTheDocument();
  });

  it("shows loading and the API's error as sent", async () => {
    const loading = renderApp(`/evaluations/${done.id}`, { [`/api/evaluations/${done.id}`]: "pending", "/api/evaluation-stages": json(stages) });
    expect(within(main()).getByText("Loading the evaluation…")).toBeInTheDocument();
    loading.unmount();
    renderApp(`/evaluations/missing`, { "/api/evaluations/missing": json({ error: { code: "evaluation_not_found", message: "No such evaluation.", details: {} } }, 404), "/api/evaluation-stages": json(stages) });
    expect((await screen.findAllByText("No such evaluation.")).length).toBeGreaterThan(0);
  });
});
