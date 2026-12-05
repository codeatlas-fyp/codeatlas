import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SAFE_ACCESS_TEXT } from "../../src/app/SafeAccess";
import { FIXTURE_BANNER } from "../../src/app/Shell";
import { recentLabel } from "../../src/app/Sidebar";
import cases from "../fixtures/cases.json";
import setupFixtures from "../fixtures/setup-fixtures.json";
import { json } from "../support/api";
import { renderApp } from "../support/render";

const sidebar = () => screen.getByRole("complementary", { name: "Main navigation" });
/** The visible label of a nav link, without the case count. */
const label = (link: HTMLElement) => link.querySelector(".grow")?.textContent ?? "";

describe("sidebar", () => {
  it("has the logo and the mock-up's navigation in order", async () => {
    renderApp("/cases");
    const nav = within(sidebar()).getByRole("navigation", { name: "Main" });
    expect(within(nav).getAllByRole("link").map(label)).toEqual(["Overview", "Evaluate", "Evaluations", "Cases", "Connections", "Project"]);
    const logo = within(sidebar()).getByRole("link", { name: "CodeAtlas home" });
    expect(logo).toHaveAttribute("href", "/overview");
    expect(logo.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    await screen.findAllByText("SBX-2 · PR #2");
  });

  it.each([
    ["/overview", "Overview"], ["/evaluate", "Evaluate"], ["/evaluations", "Evaluations"],
    ["/evaluations/ev_1", "Evaluations"], ["/compare", "Evaluations"], ["/cases", "Cases"],
    ["/cases/abc/links", "Cases"], ["/connections", "Connections"], ["/project", "Project"],
  ])("marks the current section on %s", async (path, current) => {
    renderApp(path, { "/api/evaluation-profiles": "pending", "/api/jira/projects": "pending", "/api/github/repositories": "pending" });
    const nav = within(sidebar()).getByRole("navigation", { name: "Main" });
    const on = within(nav).getAllByRole("link").filter((link) => link.getAttribute("aria-current") === "page");
    expect(on.map(label)).toEqual([current]);
    expect(on[0]).toHaveClass("on");
    await waitFor(() => expect(within(sidebar()).queryByText("Loading…")).toBeNull());
  });

  it("lists recent cases from /api/cases with a text stamp", async () => {
    renderApp("/cases");
    const recent = within(sidebar()).getByRole("group", { name: "Recent cases" });
    const links = await within(recent).findAllByRole("link");
    expect(links).toHaveLength(3);
    expect(links[0]).toHaveTextContent("FAILSBX-2 · PR #2");
    expect(links[0]).toHaveAttribute("href", `/cases/${cases[0].bundle_hash}`);
    expect(links[1]).toHaveTextContent("UNKNOWNSBX-4, SBX-9 · PR #1");
    expect(within(links[0]).getByText("FAIL")).toHaveClass("stamp--fail", "stamp--sm");
  });

  it("labels a corrupt case by hash and opens it on Replay", async () => {
    renderApp("/cases");
    const recent = within(sidebar()).getByRole("group", { name: "Recent cases" });
    const corrupt = (await within(recent).findAllByRole("link"))[2];
    expect(within(corrupt).getByText("CORRUPT")).toHaveClass("stamp--muted");
    expect(corrupt).toHaveTextContent("ffffffff…");
    expect(corrupt).toHaveAttribute("href", `/cases/${cases[2].bundle_hash}/replay`);
    expect(corrupt).toHaveAttribute("title", "Stored evaluation data failed validation.");
  });

  it("shows at most six recent cases", async () => {
    const many = Array.from({ length: 9 }, (_, index) => ({ ...cases[0], bundle_hash: `${index}`.repeat(64) }));
    renderApp("/cases", { "/api/cases": json(many) });
    const recent = within(sidebar()).getByRole("group", { name: "Recent cases" });
    expect(await within(recent).findAllByRole("link")).toHaveLength(6);
  });

  it("says when there are no cases, and shows a case list error as the API sent it", async () => {
    const empty = renderApp("/cases", { "/api/cases": json([]) });
    expect(await within(sidebar()).findByText("No stored cases yet.")).toBeInTheDocument();
    empty.unmount();
    renderApp("/cases", { "/api/cases": json({ error: { code: "internal_error", message: "The request could not be completed.", details: {} } }, 500) });
    const alert = await within(sidebar()).findByRole("alert");
    expect(alert).toHaveTextContent("internal_error");
    expect(alert).toHaveTextContent("The request could not be completed.");
  });

  it("ends with the shared Safe access statement", () => {
    renderApp("/cases");
    expect(within(sidebar()).getByText("Safe access")).toBeInTheDocument();
    expect(within(sidebar()).getByText(SAFE_ACCESS_TEXT)).toBeInTheDocument();
    expect(SAFE_ACCESS_TEXT).toBe("CodeAtlas reads Jira and GitHub with read-only access. It never edits your tickets, code or pull requests.");
    expect(within(sidebar()).queryByText(/Shows stored evidence bundles/)).toBeNull();
  });

  it("shows the total case count next to Cases, from /api/cases", async () => {
    renderApp("/overview");
    const nav = within(sidebar()).getByRole("navigation", { name: "Main" });
    const cases = within(nav).getAllByRole("link").find((link) => label(link) === "Cases")!;
    await waitFor(() => expect(cases.querySelector(".count")).toHaveTextContent("3"));
    expect(cases.querySelector(".count")).toHaveAttribute("aria-hidden", "true");
    expect(cases).toHaveTextContent(", 3 stored");
    expect(within(nav).getAllByRole("link").filter((link) => link.querySelector(".count"))).toHaveLength(1);
  });

  it("shows no count while /api/cases fails", async () => {
    renderApp("/overview", { "/api/cases": json({ error: { code: "internal_error", message: "x", details: {} } }, 500) });
    await within(sidebar()).findByRole("alert");
    expect(sidebar().querySelector(".nav .count")).toBeNull();
  });

  it("builds recent labels only from API fields", () => {
    expect(recentLabel({ ...cases[0], pr_number: null })).toBe("SBX-2");
    expect(recentLabel({ ...cases[0], keys: [] })).toBe("cb973272…");
  });
});

describe("mode badge", () => {
  it("says Fixture mode when /api/setup reports fixtures", async () => {
    renderApp("/cases", { "/api/setup": json(setupFixtures) });
    expect(await within(sidebar()).findByText("Fixture mode")).toHaveClass("tag", "sage");
    expect(within(sidebar()).queryByText("Live mode")).toBeNull();
  });

  it("says Live mode in live mode", async () => {
    renderApp("/cases");
    expect(await within(sidebar()).findByText("Live mode")).toHaveClass("tag", "info");
  });

  it("shows nothing while setup is loading or failed", async () => {
    const pending = renderApp("/cases", { "/api/setup": "pending" });
    expect(within(sidebar()).queryByText(/mode$/)).toBeNull();
    pending.unmount();
    renderApp("/cases", { "/api/setup": json({ error: { code: "internal_error", message: "x", details: {} } }, 500) });
    await screen.findAllByText("SBX-2 · PR #2");
    expect(within(sidebar()).queryByText(/mode$/)).toBeNull();
  });
});

describe("fixture banner", () => {
  it("shows in fixture mode", async () => {
    renderApp("/cases", { "/api/setup": json(setupFixtures) });
    // The Cases page has its own status lines, so find the banner by its text.
    const banner = (await screen.findByText(FIXTURE_BANNER)).closest("[role=status]");
    expect(banner).toHaveClass("banner");
  });

  it("does not show in live mode or when setup fails", async () => {
    const live = renderApp("/cases");
    await waitFor(() => expect(live.fetchSpy).toHaveBeenCalledWith("/api/setup", expect.anything()));
    expect(screen.queryByText(FIXTURE_BANNER)).toBeNull();
    live.unmount();
    renderApp("/cases", { "/api/setup": json({ error: { code: "internal_error", message: "x", details: {} } }, 500) });
    await screen.findAllByText("SBX-2 · PR #2");
    expect(screen.queryByText(FIXTURE_BANNER)).toBeNull();
  });
});

describe("credentials", () => {
  it("the shell writes nothing to browser storage", async () => {
    const setItem = vi.spyOn(Storage.prototype, "setItem");
    renderApp("/overview", { "/api/setup": json(setupFixtures) });
    await screen.findAllByText("SBX-2 · PR #2");
    expect(setItem).not.toHaveBeenCalled();
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });
});
