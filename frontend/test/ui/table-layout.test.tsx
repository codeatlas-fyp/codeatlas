import { readFileSync } from "node:fs";
import { join } from "node:path";
import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import caseView from "../fixtures/case-view.json";
import linksView from "../fixtures/links-view.json";
import replayMatch from "../fixtures/replay-match.json";
import semanticRuns from "../fixtures/semantic-runs.json";
import { json } from "../support/api";
import { caseRoutes, caseTabRoutes, renderApp } from "../support/render";

// Vitest runs from frontend/ (jsdom gives import.meta.url a non-file scheme).
const css = readFileSync(join(process.cwd(), "src", "ui", "base.css"), "utf8");

describe("table layout rules (no horizontal cut-off)", () => {
  it("scrolls wide tables inside their card and lets cards shrink", () => {
    expect(css).toMatch(/\.tablebox\{overflow-x:auto;max-width:100%;position:relative\}/); // contains .sr-only children too
    expect(css).toMatch(/\.card,\.grid2>\*,\.gwrap>\*\{min-width:0\}/);
  });

  it("wraps long ids in table cells", () => {
    expect(css).toMatch(/td\.mono,td \.mono,th\.mono\{overflow-wrap:anywhere\}/);
    expect(css).toMatch(/\.wrapid\{overflow-wrap:anywhere/);
  });

  it("keeps the first column of sticky tables in view", () => {
    expect(css).toMatch(/table\.sticky1 th:first-child,table\.sticky1 td:first-child\{position:sticky;left:0;/);
  });

  it("uses sticky first columns on the suggestions and links tables", async () => {
    const hash = caseView.bundle_hash;
    renderApp(`/cases/${hash}/links`, { ...caseRoutes(hash, json(caseView), json(replayMatch)), ...caseTabRoutes(hash, "x", { links: json(linksView), runs: json(semanticRuns) }) });
    const main = screen.getByRole("main");
    await within(main).findAllByRole("table");
    const tables = [...main.querySelectorAll("table")].filter((t) => !t.classList.contains("facts"));
    expect(tables.length).toBeGreaterThan(1);
    for (const table of tables) expect(table).toHaveClass("sticky1");
  });
});
