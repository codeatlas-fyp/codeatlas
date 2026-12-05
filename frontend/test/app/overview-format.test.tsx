import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { dayLabel, formatUtc, shortHash } from "../../src/app/format";
import { OverviewPage, verdictCounts } from "../../src/pages/OverviewPage";
import cases from "../fixtures/cases.json";
import evaluations from "../fixtures/evaluations.json";
import { json, stubApi } from "../support/api";

function renderOverview(routes: Parameters<typeof stubApi>[0]) {
  stubApi(routes);
  return render(<MemoryRouter><OverviewPage today={new Date("2026-12-05T10:00:00Z")} /></MemoryRouter>);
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
    expect(await screen.findByText("Evaluations are unavailable.")).toBeInTheDocument();
  });
});
