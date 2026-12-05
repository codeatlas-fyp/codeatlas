import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { SafeAccess, SAFE_ACCESS_TEXT } from "../../src/app/SafeAccess";
import { isFixtureMode } from "../../src/app/setup";
import { FixtureEvaluateNote } from "../../src/pages/EvaluatePage";
import setupFixtures from "../fixtures/setup-fixtures.json";
import setupLive from "../fixtures/setup-live.json";
import { json } from "../support/api";
import { renderApp } from "../support/render";

const NOTE = "Fixture mode can evaluate only the recorded sandbox pull requests. Real cases are frozen bundles: see Cases.";
const workspaceStubs = { "/api/evaluation-profiles": "pending", "/api/jira/projects": "pending", "/api/github/repositories": "pending" } as const;

describe("Evaluate in fixture mode", () => {
  it("explains what fixture mode can evaluate and links to Cases", async () => {
    renderApp("/evaluate", { ...workspaceStubs, "/api/setup": json(setupFixtures) });
    const note = await screen.findByRole("note");
    expect(note).toHaveTextContent(NOTE);
    expect(note.querySelector("a")).toHaveAttribute("href", "/cases");
  });

  it("does not show the note in live mode or before setup answers", async () => {
    const live = renderApp("/evaluate", { ...workspaceStubs, "/api/setup": json(setupLive) });
    await screen.findByText("Live mode");
    expect(screen.queryByText(/Fixture mode can evaluate/)).toBeNull();
    live.unmount();
    renderApp("/evaluate", { ...workspaceStubs, "/api/setup": "pending" });
    expect(screen.queryByText(/Fixture mode can evaluate/)).toBeNull();
  });

  it("renders on its own with the link to Cases", () => {
    render(<MemoryRouter><FixtureEvaluateNote /></MemoryRouter>);
    expect(screen.getByRole("link", { name: "Cases" })).toHaveAttribute("href", "/cases");
  });
});

describe("isFixtureMode", () => {
  it("is true only for a ready setup in fixtures mode", () => {
    expect(isFixtureMode({ state: "ready", data: { ...setupLive, source_mode: "fixtures" } })).toBe(true);
    expect(isFixtureMode({ state: "ready", data: { ...setupLive, source_mode: "live" } })).toBe(false);
    expect(isFixtureMode({ state: "loading" })).toBe(false);
    expect(isFixtureMode({ state: "error", error: new Error("x") })).toBe(false);
  });
});

describe("SafeAccess", () => {
  it("shows the badge and the statement", () => {
    render(<SafeAccess />);
    expect(screen.getByText("Safe access").tagName).toBe("STRONG");
    expect(screen.getByText(SAFE_ACCESS_TEXT)).toBeInTheDocument();
  });
});
