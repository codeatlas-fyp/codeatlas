import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { filterCases, matchesSearch, verdictFilters } from "../../src/pages/CasesPage";
import cases from "../fixtures/cases.json";
import { json } from "../support/api";
import { renderApp } from "../support/render";

const main = () => screen.getByRole("main");
const rows = () => within(within(main()).getByRole("table")).getAllByRole("row").slice(1);
const filterGroup = () => within(main()).getByRole("group", { name: "Filter by verdict" });

describe("verdictFilters", () => {
  it("offers All, each verdict the API returned in API order, then Corrupt", () => {
    expect(verdictFilters(cases)).toEqual([
      { value: "all", label: "All", count: 3 },
      { value: "FAIL", label: "FAIL", count: 1 },
      { value: "UNKNOWN", label: "UNKNOWN", count: 1 },
      { value: "corrupt", label: "Corrupt", count: 1 },
    ]);
    expect(verdictFilters([])).toEqual([{ value: "all", label: "All", count: 0 }]);
  });
});

describe("matchesSearch and filterCases", () => {
  it("searches the same fields as the classic list, case-insensitively", () => {
    const [fail] = cases;
    for (const q of ["sbx-2", "PR #2", "return a BOOK", "user-02", "codeatlas-sandbox", fail.bundle_hash.slice(0, 10), "  "]) {
      expect(matchesSearch(fail, q), q).toBe(true);
    }
    expect(matchesSearch(fail, "nothing-matches")).toBe(false);
  });

  it("filters by verdict or corrupt and only reverses for oldest first", () => {
    expect(filterCases(cases, "FAIL", "", "newest").map((c) => c.bundle_hash)).toEqual([cases[0].bundle_hash]);
    expect(filterCases(cases, "corrupt", "", "newest").map((c) => c.corrupt)).toEqual([true]);
    expect(filterCases(cases, "all", "", "oldest").map((c) => c.bundle_hash)).toEqual([...cases].reverse().map((c) => c.bundle_hash));
  });
});

describe("Cases list", () => {
  it("lists every case from /api/cases with verdict text, keys, PR, title, author, time and check counts", async () => {
    renderApp("/cases");
    await within(main()).findByRole("table");
    expect(rows()).toHaveLength(3);
    const first = rows()[0];
    expect(within(first).getByText("FAIL")).toHaveClass("stamp--fail");
    expect(within(first).getByText("SBX-2")).toBeInTheDocument();
    expect(within(first).getByText("#2")).toBeInTheDocument();
    expect(within(first).getByRole("link", { name: "Return a book" })).toHaveAttribute("href", `/cases/${cases[0].bundle_hash}`);
    expect(within(first).getByText("user-02")).toBeInTheDocument();
    expect(within(first).getByText("2026-10-04 04:00 UTC")).toBeInTheDocument();
    expect(within(first).getAllByText(/^(PASS|FAIL|REVIEW|UNKNOWN) \d$/).map((t) => t.textContent)).toEqual(["PASS 2", "FAIL 1", "REVIEW 3", "UNKNOWN 3"]);
    expect(within(rows()[1]).getByText("No title recorded")).toHaveClass("missing");
  });

  it("keeps a corrupt case listed, with the API's message linking to its replay", async () => {
    renderApp("/cases");
    await within(main()).findByRole("table");
    const corrupt = rows()[2];
    expect(within(corrupt).getByText("CORRUPT")).toHaveClass("stamp--muted");
    expect(within(corrupt).getByRole("link", { name: "Stored evaluation data failed validation." })).toHaveAttribute("href", `/cases/${cases[2].bundle_hash}/replay`);
    expect(within(corrupt).getByText("no verdict shown")).toBeInTheDocument();
  });

  it("filters by verdict with counts, as a pressed button", async () => {
    renderApp("/cases");
    await within(main()).findByRole("table");
    const buttons = within(filterGroup()).getAllByRole("button");
    expect(buttons.map((b) => b.textContent)).toEqual(["All3", "FAIL1", "UNKNOWN1", "Corrupt1"]);
    expect(buttons[0]).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(buttons[1]);
    expect(within(filterGroup()).getAllByRole("button")[1]).toHaveAttribute("aria-pressed", "true");
    expect(rows()).toHaveLength(1);
    expect(within(rows()[0]).getByText("Return a book")).toBeInTheDocument();
    fireEvent.click(within(filterGroup()).getByRole("button", { name: /Corrupt/ }));
    expect(rows()).toHaveLength(1);
    expect(within(rows()[0]).getByText("CORRUPT")).toBeInTheDocument();
  });

  it("searches and orders, and offers Clear filters when nothing matches", async () => {
    renderApp("/cases");
    await within(main()).findByRole("table");
    const search = within(main()).getByRole("searchbox", { name: "Search cases" });
    fireEvent.change(search, { target: { value: "sbx-9" } });
    expect(rows()).toHaveLength(1);
    fireEvent.change(search, { target: { value: "" } });
    fireEvent.change(within(main()).getByRole("combobox"), { target: { value: "oldest" } });
    expect(within(rows()[0]).getByText("CORRUPT")).toBeInTheDocument();
    fireEvent.change(search, { target: { value: "nothing-matches-this" } });
    expect(within(main()).getByRole("heading", { name: "No cases match" })).toBeInTheDocument();
    fireEvent.click(within(main()).getByRole("button", { name: "Clear filters" }));
    expect(rows()).toHaveLength(3);
  });

  it("reads filter, search and order from the URL", async () => {
    renderApp("/cases?verdict=UNKNOWN&q=sbx&order=oldest");
    await within(main()).findByRole("table");
    expect(within(filterGroup()).getByRole("button", { name: /UNKNOWN/ })).toHaveAttribute("aria-pressed", "true");
    expect(within(main()).getByRole("searchbox")).toHaveValue("sbx");
    expect(within(main()).getByRole("combobox")).toHaveValue("oldest");
    expect(rows()).toHaveLength(1);
  });

  it("falls back to All for a verdict the API did not return", async () => {
    renderApp("/cases?verdict=NOT-A-VERDICT");
    await within(main()).findByRole("table");
    expect(rows()).toHaveLength(3);
  });

  it("shows loading, empty and error states", async () => {
    const loading = renderApp("/cases", { "/api/cases": "pending" });
    expect(within(main()).getByText("Loading cases…")).toBeInTheDocument();
    loading.unmount();
    const empty = renderApp("/cases", { "/api/cases": json([]) });
    expect(await within(main()).findByRole("heading", { name: "No cases yet" })).toBeInTheDocument();
    expect(within(main()).getByRole("link", { name: "Evaluate a pull request" })).toHaveAttribute("href", "/evaluate");
    empty.unmount();
    renderApp("/cases", { "/api/cases": json({ error: { code: "internal_error", message: "The request could not be completed.", details: {} } }, 500) });
    const alert = await within(main()).findByRole("alert");
    expect(alert).toHaveTextContent("internal_error");
    expect(alert).toHaveTextContent("The request could not be completed.");
  });
});
