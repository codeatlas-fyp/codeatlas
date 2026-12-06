import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { CasesProvider } from "../../src/app/cases";
import { dayLabel, formatUtc, shortHash } from "../../src/app/format";
import { OverviewPage, stageLabel, verdictCounts } from "../../src/pages/OverviewPage";
import cases from "../fixtures/cases.json";
import evaluationStages from "../fixtures/evaluation-stages.json";
import evaluations from "../fixtures/evaluations.json";
import { json, stubApi } from "../support/api";

function renderOverview(routes: Parameters<typeof stubApi>[0]) {
  stubApi(routes);
  return render(<MemoryRouter><CasesProvider><OverviewPage today={new Date("2026-12-05T10:00:00Z")} /></CasesProvider></MemoryRouter>);
}

describe("format", () => {
  it("formats times like Jinja's fmt_time and leaves bad input alone", () => {
    expect(formatUtc("2026-10-04T04:00:00Z")).toBe("2026-10-04 04:00 UTC");
    expect(formatUtc("2026-10-04T09:30:00+05:00")).toBe("2026-10-04 04:30 UTC");
    expect(formatUtc("not a date")).toBe("not a date");
    expect(formatUtc(null)).toBeNull();
  });
  it("shortens hashes and names the day", () => {
    expect(shortHash("abcdef", 4)).toBe("abcd…");
    expect(shortHash("abc", 4)).toBe("abc");
    expect(dayLabel(new Date("2026-12-05T10:00:00Z"))).toBe("Saturday · 5 December 2026");
  });
});

describe("verdictCounts", () => {
  it("counts the API's verdict values and corrupt cases", () => {
    expect(verdictCounts(cases)).toEqual([
      { label: "FAIL", count: 1, corrupt: false },
      { label: "UNKNOWN", count: 1, corrupt: false },
      { label: "CORRUPT", count: 1, corrupt: true },
    ]);
    expect(verdictCounts([])).toEqual([]);
  });
});

describe("Overview", () => {
  it("shows the KPI cards, with the hero globe card", async () => {
    const { container } = renderOverview({ "/api/cases": json(cases), "/api/evaluations": json(evaluations) });
    expect(screen.getByRole("heading", { level: 1, name: "Overview" })).toBeInTheDocument();
    expect(screen.getByText("Saturday · 5 December 2026")).toHaveClass("eyebrow");
    const kpis = screen.getByRole("region", { name: "Summary" });
    expect(await within(kpis).findByText("FAIL 1")).toHaveClass("stamp--fail");
    expect(within(kpis).getByText("CORRUPT 1")).toHaveClass("stamp--muted");
    expect(within(kpis).getByText("3")).toHaveClass("big");
    const hero = container.querySelector(".kpi.hero")!;
    expect(hero.querySelector("svg.globe")).toBeInTheDocument();
    expect(within(hero as HTMLElement).getByText("2")).toHaveClass("big");
    expect(screen.getByRole("link", { name: "New evaluation" })).toHaveAttribute("href", "/evaluate");
  });

  it("lists stored cases as level-1 cards, corrupt ones included", async () => {
    const { container } = renderOverview({ "/api/cases": json(cases), "/api/evaluations": json(evaluations) });
    expect(await screen.findByRole("heading", { level: 3, name: "Return a book" })).toBeInTheDocument();
    const cards = container.querySelectorAll("details.L1");
    expect(cards).toHaveLength(3);
    expect(within(cards[0] as HTMLElement).getByText("user-02 · evaluated 2026-10-04 04:00 UTC")).toBeInTheDocument();
    expect(within(cards[0] as HTMLElement).getByRole("link", { name: "Open full case page" })).toHaveAttribute("href", `/cases/${cases[0].bundle_hash}`);
    expect(within(cards[1] as HTMLElement).getByText("No title recorded")).toHaveClass("missing");
    expect(within(cards[2] as HTMLElement).getByText("Stored evaluation data failed validation.")).toBeInTheDocument();
    expect(within(cards[2] as HTMLElement).getByRole("link", { name: "Open replay" })).toHaveAttribute("href", `/cases/${cases[2].bundle_hash}/replay`);
  });

  it("shows the empty state when there are no cases", async () => {
    renderOverview({ "/api/cases": json([]), "/api/evaluations": json([]) });
    expect(await screen.findByRole("heading", { name: "No stored cases yet" })).toBeInTheDocument();
  });

  it("shows API errors as sent", async () => {
    renderOverview({
      "/api/cases": json({ error: { code: "internal_error", message: "The request could not be completed.", details: {} } }, 500),
      "/api/evaluations": json({ error: { code: "request_rejected", message: "Evaluations are unavailable.", details: {} } }, 503),
    });
    expect((await screen.findAllByText("The request could not be completed.")).length).toBeGreaterThan(0);
    expect(await screen.findAllByText("Evaluations are unavailable.")).toHaveLength(2); // summary card and list
  });
});

describe("Overview evaluations", () => {
  const many = Array.from({ length: 5 }, (_, index) => ({
    ...evaluations[1], id: `ev_${index}`, pull_request_number: index + 1, created_at: `2026-12-0${index + 1}T09:00:00Z`,
  }));

  it("lists the latest three evaluations in API order with stage labels from the API", async () => {
    renderOverview({ "/api/cases": json(cases), "/api/evaluations": json(many), "/api/evaluation-stages": json(evaluationStages) });
    const table = await screen.findByRole("table", { name: "Latest 3 of 5 evaluations" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);
    expect(rows.map((row) => within(row).getByText(/PR #/).textContent)).toEqual([
      "codeatlas-fyp/codeatlas-sandbox · PR #1", "codeatlas-fyp/codeatlas-sandbox · PR #2", "codeatlas-fyp/codeatlas-sandbox · PR #3",
    ]);
    expect(within(rows[0]).getByText("Completed")).toBeInTheDocument(); // label for stage "complete"
    expect(within(rows[0]).getByText("succeeded")).toHaveClass("tag");
    expect(within(rows[0]).getByText("FAIL")).toHaveClass("stamp--fail");
    expect(within(rows[0]).getByRole("link", { name: /Open evaluation of PR #1/ })).toHaveAttribute("href", "/evaluations/ev_0");
    const kpi = screen.getByRole("region", { name: "Summary" });
    expect(within(kpi).getByText("5")).toHaveClass("big");
    expect(screen.queryByText(/arrive with/)).toBeNull();
  });

  it("shows the stage id as sent when the stages list does not name it, and none yet without a verdict", async () => {
    renderOverview({ "/api/cases": json(cases), "/api/evaluations": json(evaluations), "/api/evaluation-stages": json({ ...evaluationStages, stages: [] }) });
    const table = await screen.findByRole("table");
    const running = within(table).getAllByRole("row")[1];
    expect(within(running).getByText("semantic")).toBeInTheDocument();
    expect(within(running).getByText("none yet")).toHaveClass("missing");
  });

  it("shows an empty state with a way to evaluate, and API errors as sent", async () => {
    const empty = renderOverview({ "/api/cases": json([]), "/api/evaluations": json([]), "/api/evaluation-stages": json(evaluationStages) });
    expect(await screen.findByRole("heading", { name: "No evaluations yet" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Evaluate a pull request" })).toHaveAttribute("href", "/evaluate");
    empty.unmount();
    renderOverview({ "/api/cases": json([]), "/api/evaluations": json({ error: { code: "internal_error", message: "History is unavailable.", details: {} } }, 500) });
    expect((await screen.findAllByText("History is unavailable.")).length).toBeGreaterThan(0);
  });
});

describe("stageLabel", () => {
  it("uses the API label, or the id while stages are loading or unknown", () => {
    const ready = { state: "ready" as const, data: evaluationStages };
    expect(stageLabel(ready, "semantic")).toBe("Matching criteria to code");
    expect(stageLabel(ready, "not-a-stage")).toBe("not-a-stage");
    expect(stageLabel({ state: "loading" }, "semantic")).toBe("semantic");
  });
});
