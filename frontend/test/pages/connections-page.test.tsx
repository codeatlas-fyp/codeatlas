import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import setupFixtures from "../fixtures/setup-fixtures.json";
import setupLive from "../fixtures/setup-live.json";
import { calledPaths, json, type Stub } from "../support/api";
import { renderApp } from "../support/render";

// A made-up value for tests only. It must never appear in a URL, the page, storage or a log.
const TOKEN = "test-token-not-real-0000";
const main = () => screen.getByRole("main");
const jiraForm = () => within(main()).getByRole("form", { name: "Jira Cloud credentials" });
const githubForm = () => within(main()).getByRole("form", { name: "GitHub credentials" });
const live = { ...setupLive, jira: { connected: true, mode: "valid", display_name: "Sandbox Reader", updated_at: "2026-12-05T10:00:00Z", configuration: { base_url: "https://example.atlassian.net", email: "reader@example.test" } } };
const open = (routes: Record<string, Stub>) => renderApp("/connections", { "/api/setup": json(live), ...routes });
const fillJira = () => {
  fireEvent.change(within(jiraForm()).getByLabelText("Site URL"), { target: { value: "https://example.atlassian.net" } });
  fireEvent.change(within(jiraForm()).getByLabelText("Account email"), { target: { value: "reader@example.test" } });
  fireEvent.change(within(jiraForm()).getByLabelText("API token"), { target: { value: TOKEN } });
};

describe("Connections page", () => {
  it("shows each connection's status from /api/setup without any email or token", async () => {
    open({});
    const jira = await within(main()).findByRole("region", { name: "Jira Cloud" });
    expect(within(jira).getByText("connected")).toHaveClass("tag", "pass");
    expect(within(jira).getByText("Sandbox Reader")).toBeInTheDocument();
    expect(within(jira).getByText("https://example.atlassian.net")).toBeInTheDocument();
    expect(main().textContent).not.toContain("reader@example.test");
    const github = within(main()).getByRole("region", { name: "GitHub" });
    expect(within(github).getByText("not connected")).toHaveClass("tag");
  });

  it("uses the classic fields, with tokens in password inputs", async () => {
    open({});
    await within(main()).findByRole("form", { name: "Jira Cloud credentials" });
    expect(within(jiraForm()).getByLabelText("Site URL")).toHaveAttribute("type", "url");
    expect(within(jiraForm()).getByLabelText("Account email")).toHaveAttribute("type", "email");
    expect(within(jiraForm()).getByLabelText("API token")).toHaveAttribute("type", "password");
    expect(within(githubForm()).getByLabelText("Personal access token")).toHaveAttribute("type", "password");
  });

  it("hides the credential forms in fixture mode", async () => {
    renderApp("/connections", { "/api/setup": json(setupFixtures) });
    expect(await within(main()).findByRole("note")).toHaveTextContent("saving a project sets up the fixture connections");
    expect(within(main()).queryByRole("form")).toBeNull();
    expect(within(main()).getByText("Fixture Jira")).toBeInTheDocument();
  });

  it("tests credentials without saving, then clears the token", async () => {
    const { fetchSpy } = open({ "/api/connections/jira/validate": json({ valid: true, display_name: "Sandbox Reader" }) });
    await within(main()).findByRole("form", { name: "Jira Cloud credentials" });
    fillJira();
    fireEvent.click(within(jiraForm()).getByRole("button", { name: "Test connection" }));
    expect(await within(jiraForm()).findByText("Credentials are valid for Sandbox Reader. Nothing was saved.")).toBeInTheDocument();
    expect(calledPaths(fetchSpy)).not.toContain("/api/connections/jira");
    expect(within(jiraForm()).getByLabelText("API token")).toHaveValue("");
  });

  it("validates, saves and refreshes the status; the token goes only in the POST body", async () => {
    const setItem = vi.spyOn(Storage.prototype, "setItem");
    const logs = (["log", "info", "warn", "error", "debug"] as const).map((name) => vi.spyOn(console, name));
    const { fetchSpy } = open({
      "/api/connections/jira/validate": json({ valid: true, display_name: "Sandbox Reader" }),
      "/api/connections/jira": json({ provider: "jira", connected: true, display_name: "Sandbox Reader" }, 201),
    });
    await within(main()).findByRole("form", { name: "Jira Cloud credentials" });
    fillJira();
    fireEvent.click(within(jiraForm()).getByRole("button", { name: "Validate and save Jira" }));
    expect(await within(jiraForm()).findByText("Connection validated and encrypted for storage as Sandbox Reader.")).toBeInTheDocument();
    const posts = fetchSpy.mock.calls.filter(([, init]) => init?.method === "POST");
    expect(posts.map(([url]) => String(url))).toEqual(["/api/connections/jira/validate", "/api/connections/jira"]);
    for (const [url, init] of posts) {
      expect(String(url)).not.toContain(TOKEN);
      expect(JSON.parse(String(init?.body))).toEqual({ base_url: "https://example.atlassian.net", email: "reader@example.test", api_token: TOKEN });
    }
    await waitFor(() => expect(calledPaths(fetchSpy).filter((p) => p === "/api/setup").length).toBeGreaterThanOrEqual(2));
    expect(within(jiraForm()).getByLabelText("API token")).toHaveValue("");
    expect(document.body.innerHTML).not.toContain(TOKEN);
    expect(setItem).not.toHaveBeenCalled();
    for (const log of logs) for (const call of log.mock.calls) expect(JSON.stringify(call)).not.toContain(TOKEN);
  });

  it("shows the API's validation error as sent and still clears the token", async () => {
    open({ "/api/connections/jira/validate": json({ error: { code: "invalid_jira_url", message: "Use the HTTPS URL of a Jira Cloud site.", details: {} } }, 422) });
    await within(main()).findByRole("form", { name: "Jira Cloud credentials" });
    fillJira();
    fireEvent.click(within(jiraForm()).getByRole("button", { name: "Validate and save Jira" }));
    const alert = await within(jiraForm()).findByRole("alert");
    expect(alert).toHaveTextContent("invalid_jira_url");
    expect(alert).toHaveTextContent("Use the HTTPS URL of a Jira Cloud site.");
    expect(within(jiraForm()).getByLabelText("API token")).toHaveValue("");
  });

  it("saves GitHub with its single token field", async () => {
    const { fetchSpy } = open({
      "/api/connections/github/validate": json({ valid: true, display_name: "sandbox-bot" }),
      "/api/connections/github": json({ provider: "github", connected: true, display_name: "sandbox-bot" }, 201),
    });
    await within(main()).findByRole("form", { name: "GitHub credentials" });
    fireEvent.change(within(githubForm()).getByLabelText("Personal access token"), { target: { value: TOKEN } });
    fireEvent.click(within(githubForm()).getByRole("button", { name: "Validate and save GitHub" }));
    expect(await within(githubForm()).findByText("Connection validated and encrypted for storage as sandbox-bot.")).toBeInTheDocument();
    const body = fetchSpy.mock.calls.find(([url]) => String(url) === "/api/connections/github")![1]?.body;
    expect(JSON.parse(String(body))).toEqual({ personal_access_token: TOKEN });
  });

  it("does not submit an empty form, and shows loading and setup errors as sent", async () => {
    const { fetchSpy } = open({});
    await within(main()).findByRole("form", { name: "Jira Cloud credentials" });
    fireEvent.click(within(jiraForm()).getByRole("button", { name: "Test connection" }));
    expect(fetchSpy.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(0);
    document.body.innerHTML = "";
    renderApp("/connections", { "/api/setup": json({ error: { code: "internal_error", message: "Setup is unavailable.", details: {} } }, 500) });
    expect(await within(main()).findByText("Setup is unavailable.")).toBeInTheDocument();
  });
});
