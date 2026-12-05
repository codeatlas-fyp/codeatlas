import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { newIdempotencyKey } from "../../src/pages/EvaluatePage";
import evaluationStages from "../fixtures/evaluation-stages.json";
import jobs from "../fixtures/jobs.json";
import setupFixtures from "../fixtures/setup-fixtures.json";
import setupLive from "../fixtures/setup-live.json";
import { json, type Stub } from "../support/api";
import { renderApp } from "../support/render";

const repo = setupFixtures.project.github_repository;
const prsPath = `/api/github/repositories/${repo.split("/")[0]}/${repo.split("/")[1]}/pull-requests`;
const prs = [
  { number: 1, title: "SBX-4: round late fee display to cents", state: "open", author: "user-01", base_ref: "main", base_sha: "a".repeat(40), head_ref: "sbx-4", head_sha: "c".repeat(40), html_url: "https://github.com/codeatlas-fyp/codeatlas-sandbox/pull/1" },
  { number: 2, title: "SBX-5: hand over loans.py ownership", state: "open", author: "user-01", base_ref: "main", base_sha: "a".repeat(40), head_ref: "sbx-5", head_sha: "e".repeat(40), html_url: "javascript:alert(1)" },
];
const profiles = { configured: true, profiles: [
  { id: null, label: "Built-in default policy, empty identity map", policy_hash: "f".repeat(64), people: 0, available: true },
  { id: "team-a", label: "Team A policy", policy_hash: "abcdef0123456789", people: 2, available: true },
  { id: "broken", label: "broken", available: false },
] };
const accepted = { id: jobs[0].id, status: "queued", stage: "queued", created_at: jobs[0].created_at, poll_url: `/api/evaluations/${jobs[0].id}`, reused: false };
const main = () => screen.getByRole("main");
const open = (routes: Record<string, Stub> = {}) => renderApp("/evaluate", {
  "/api/setup": json(setupFixtures), [prsPath]: json(prs), "/api/evaluation-profiles": json(profiles),
  "/api/evaluations": json(accepted, 202), [`/api/evaluations/${jobs[0].id}`]: json(jobs[0]), "/api/evaluation-stages": json(evaluationStages), ...routes,
});

describe("newIdempotencyKey", () => {
  it("makes a different key each time", () => {
    expect(newIdempotencyKey()).not.toBe(newIdempotencyKey());
  });
});

describe("Evaluate page", () => {
  it("lists the project's open pull requests and the API's profiles", async () => {
    open();
    const table = await within(main()).findByRole("table", { name: "Open pull requests" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByText(prs[0].title)).toBeInTheDocument();
    expect(within(rows[0]).getByRole("link", { name: /#1/ })).toHaveAttribute("href", prs[0].html_url);
    expect(within(rows[1]).queryByRole("link")).toBeNull(); // not an http(s) link
    const select = within(main()).getByRole("combobox", { name: "Policy and identity profile" });
    await waitFor(() => expect(select).toBeEnabled());
    expect(within(select).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "Built-in default policy, empty identity map", "Team A policy · 2 people · policy abcdef012345", "broken · unavailable",
    ]);
    expect(within(select).getByRole("option", { name: "broken · unavailable" })).toBeDisabled();
  });

  it("says clearly that fixture mode uses sandbox data", async () => {
    open();
    expect(await within(main()).findByText("sandbox data")).toHaveClass("tag", "sage");
    expect(within(main()).getByRole("note")).toHaveTextContent("Fixture mode can evaluate only the recorded sandbox pull requests.");
  });

  it("submits the chosen pull request and profile with an Idempotency-Key, then opens the Run page", async () => {
    const { fetchSpy } = open();
    await within(main()).findByRole("table", { name: "Open pull requests" });
    const button = within(main()).getByRole("button", { name: "Select a pull request" });
    expect(button).toBeDisabled();
    fireEvent.click(within(main()).getByRole("radio", { name: "Select PR #1" }));
    const select = within(main()).getByRole("combobox", { name: "Policy and identity profile" });
    await waitFor(() => expect(select).toBeEnabled());
    fireEvent.change(select, { target: { value: "team-a" } });
    fireEvent.click(within(main()).getByRole("button", { name: "Evaluate PR #1" }));
    expect(await screen.findByRole("list", { name: "Evaluation stages" })).toBeInTheDocument();
    const post = fetchSpy.mock.calls.find(([url, init]) => String(url) === "/api/evaluations" && init?.method === "POST")!;
    expect(JSON.parse(String(post[1]?.body))).toEqual({ pull_request_number: 1, profile_id: "team-a" });
    expect((post[1]?.headers as Record<string, string>)["Idempotency-Key"]).toMatch(/.{8,}/);
  });

  it("sends no profile_id for the default profile and reuses the key when retrying the same choice", async () => {
    const { fetchSpy } = open({ "/api/evaluations": json({ error: { code: "network_hiccup", message: "Try again.", details: {} } }, 503) });
    await within(main()).findByRole("table", { name: "Open pull requests" });
    fireEvent.click(within(main()).getByRole("radio", { name: "Select PR #2" }));
    fireEvent.click(within(main()).getByRole("button", { name: "Evaluate PR #2" }));
    await within(main()).findByRole("alert");
    fireEvent.click(within(main()).getByRole("button", { name: "Evaluate PR #2" }));
    await waitFor(() => expect(fetchSpy.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(2));
    const posts = fetchSpy.mock.calls.filter(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(posts[0][1]?.body))).toEqual({ pull_request_number: 2 });
    const keys = posts.map(([, init]) => (init?.headers as Record<string, string>)["Idempotency-Key"]);
    expect(keys[0]).toBe(keys[1]);
  });

  it("shows every submit error code with its message as sent", async () => {
    open({ "/api/evaluations": json({ error: { code: "pull_request_not_open", message: "Pull request #1 is not open.", details: {} } }, 409) });
    await within(main()).findByRole("table", { name: "Open pull requests" });
    fireEvent.click(within(main()).getByRole("radio", { name: "Select PR #1" }));
    fireEvent.click(within(main()).getByRole("button", { name: "Evaluate PR #1" }));
    const alert = await within(main()).findByRole("alert");
    expect(alert).toHaveTextContent("pull_request_not_open");
    expect(alert).toHaveTextContent("Pull request #1 is not open.");
  });

  it("asks for a project first, says when there are no open pull requests, and shows list errors as sent", async () => {
    const none = open({ "/api/setup": json({ ...setupLive, project: null }) });
    expect(await within(main()).findByRole("heading", { name: "No project yet" })).toBeInTheDocument();
    expect(within(main()).getByRole("link", { name: "Choose a project" })).toHaveAttribute("href", "/project");
    none.unmount();
    const empty = open({ [prsPath]: json([]) });
    expect(await within(main()).findByRole("heading", { name: "No open pull requests" })).toBeInTheDocument();
    empty.unmount();
    open({ [prsPath]: json({ error: { code: "connection_required", message: "Connect a valid Github account first.", details: {} } }, 409) });
    expect(await within(main()).findByText("Connect a valid Github account first.")).toBeInTheDocument();
    expect(within(main()).getByRole("link", { name: "Open Connections" })).toHaveAttribute("href", "/connections");
  });
});
