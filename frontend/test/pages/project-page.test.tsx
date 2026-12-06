import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import setupFixtures from "../fixtures/setup-fixtures.json";
import setupLive from "../fixtures/setup-live.json";
import { calledPaths, json, type Stub } from "../support/api";
import { renderApp } from "../support/render";

const projects = [{ key: "SBX", name: "Fixture project SBX" }];
const repos = [{ full_name: "codeatlas-fyp/codeatlas-sandbox", name: "codeatlas-sandbox", private: "false" }];
const main = () => screen.getByRole("main");
const form = () => within(main()).getByRole("form", { name: "Project selection" });
/** Live mode with both connections, so the catalogs are read. */
const connected = { ...setupLive, github: { connected: true, mode: "valid", display_name: "sandbox-bot" }, project: null };
const open = (routes: Record<string, Stub> = {}) => renderApp("/project", {
  "/api/setup": json(connected), "/api/jira/projects": json(projects), "/api/github/repositories": json(repos), ...routes,
});

describe("Project page", () => {
  it("in live mode without both connections, asks to connect first and never reads the catalogs", async () => {
    const { fetchSpy } = open({ "/api/setup": json({ ...setupLive, project: null }) });
    const card = await within(main()).findByRole("region", { name: "Connect Jira and GitHub first" });
    expect(within(card).getByRole("link", { name: "Open Connections" })).toHaveAttribute("href", "/connections");
    expect(card).toHaveTextContent("jira.connected: true (valid) · github.connected: false");
    expect(within(main()).queryByRole("form", { name: "Project selection" })).toBeNull();
    expect(within(await within(main()).findByRole("region", { name: "Connections in use" })).getByText("not connected")).toBeInTheDocument();
    const paths = calledPaths(fetchSpy);
    expect(paths).not.toContain("/api/jira/projects");
    expect(paths).not.toContain("/api/github/repositories");
  });

  it("waits for /api/setup before reading the catalogs", async () => {
    const { fetchSpy } = open({ "/api/setup": "pending" });
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(calledPaths(fetchSpy).filter((p) => p.startsWith("/api/jira") || p.startsWith("/api/github"))).toEqual([]);
  });

  it("shows the connections in use and the catalogs from the API", async () => {
    open();
    const uses = await within(main()).findByRole("region", { name: "Connections in use" });
    expect(within(uses).getByText(setupLive.jira.display_name)).toBeInTheDocument();
    expect(within(uses).getByText("sandbox-bot")).toBeInTheDocument();
    expect(within(uses).getByRole("link", { name: "Manage connections" })).toHaveAttribute("href", "/connections");
    const jira = await within(form()).findByRole("combobox", { name: "Jira project" });
    await waitFor(() => expect(jira).toBeEnabled());
    expect(within(jira).getByRole("option", { name: "Fixture project SBX (SBX)" })).toBeInTheDocument();
    expect(within(form()).getByRole("option", { name: repos[0].full_name })).toBeInTheDocument();
    expect(within(form()).getByRole("button", { name: "Save project" })).toBeDisabled();
  });

  it("preselects the saved project", async () => {
    open({ "/api/setup": json(setupFixtures) });
    await waitFor(() => expect(within(form()).getByRole("combobox", { name: "Jira project" })).toHaveValue("SBX"));
    expect(within(form()).getByRole("combobox", { name: "Repository" })).toHaveValue(repos[0].full_name);
    expect(within(main()).getByText("Current project:")).toBeInTheDocument();
  });

  it("saves through PUT /api/project-config and says what was saved", async () => {
    const { fetchSpy } = open({ "/api/project-config": json({ id: "p1", name: "Default project", jira_project: "SBX", github_repository: repos[0].full_name }) });
    const jira = await within(form()).findByRole("combobox", { name: "Jira project" });
    await waitFor(() => expect(jira).toBeEnabled());
    fireEvent.change(jira, { target: { value: "SBX" } });
    fireEvent.change(within(form()).getByRole("combobox", { name: "Repository" }), { target: { value: repos[0].full_name } });
    fireEvent.click(within(form()).getByRole("button", { name: "Save project" }));
    expect(await within(form()).findByText(`Saved SBX and ${repos[0].full_name}.`)).toBeInTheDocument();
    const put = fetchSpy.mock.calls.find(([, init]) => init?.method === "PUT")!;
    expect(String(put[0])).toBe("/api/project-config");
    expect(JSON.parse(String(put[1]?.body))).toEqual({ jira_project: "SBX", github_repository: repos[0].full_name });
  });

  it("shows the API's save error as sent", async () => {
    open({ "/api/project-config": json({ error: { code: "fixture_selection_invalid", message: "Fixture mode supports the recorded SBX project and sandbox repository.", details: {} } }, 422) });
    const jira = await within(form()).findByRole("combobox", { name: "Jira project" });
    await waitFor(() => expect(jira).toBeEnabled());
    fireEvent.change(jira, { target: { value: "SBX" } });
    fireEvent.change(within(form()).getByRole("combobox", { name: "Repository" }), { target: { value: repos[0].full_name } });
    fireEvent.click(within(form()).getByRole("button", { name: "Save project" }));
    const alert = await within(form()).findByRole("alert");
    expect(alert).toHaveTextContent("fixture_selection_invalid");
    expect(alert).toHaveTextContent("Fixture mode supports the recorded SBX project and sandbox repository.");
  });

  it("shows catalog errors as sent with a way to Connections", async () => {
    open({ "/api/jira/projects": json({ error: { code: "connection_required", message: "Connect a valid Jira account first.", details: {} } }, 409) });
    expect(await within(form()).findByText("Connect a valid Jira account first.")).toBeInTheDocument();
    expect(within(form()).getByRole("link", { name: "Open Connections" })).toHaveAttribute("href", "/connections");
    expect(within(form()).getByRole("combobox", { name: "Jira project" })).toBeDisabled();
  });
});
