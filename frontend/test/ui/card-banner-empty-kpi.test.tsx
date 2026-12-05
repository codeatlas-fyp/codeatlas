import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Banner } from "../../src/ui/Banner";
import { Card } from "../../src/ui/Card";
import { EmptyState } from "../../src/ui/EmptyState";
import { Kpi } from "../../src/ui/Kpi";

describe("Card", () => {
  it("renders a titled section with actions", () => {
    render(<Card title="Project" labelledBy="project-title" actions={<a href="#x">Change project</a>}><p>body</p></Card>);
    const card = screen.getByRole("region", { name: "Project" });
    expect(card).toHaveClass("card");
    expect(screen.getByRole("heading", { level: 2, name: "Project" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Change project" })).toBeInTheDocument();
    expect(screen.getByText("body")).toBeInTheDocument();
  });
  it("renders without a head row when there is no title or action", () => {
    const { container } = render(<Card className="extra">only body</Card>);
    expect(container.querySelector(".card.extra")).toHaveTextContent("only body");
    expect(container.querySelector(".between")).toBeNull();
  });
});

describe("Banner", () => {
  it("is a status message with its text", () => {
    render(<Banner>Fixture mode is on.</Banner>);
    expect(screen.getByRole("status")).toHaveTextContent("Fixture mode is on.");
    expect(screen.getByRole("status")).toHaveClass("banner");
  });
});

describe("EmptyState", () => {
  it("shows eyebrow, title, text and actions", () => {
    render(<EmptyState eyebrow="404" title="Nothing here" actions={<button type="button">Retry</button>}>No rows.</EmptyState>);
    expect(screen.getByText("404")).toHaveClass("eyebrow");
    expect(screen.getByRole("heading", { level: 2, name: "Nothing here" })).toBeInTheDocument();
    expect(screen.getByText("No rows.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });
  it("can use a level 1 heading", () => {
    render(<EmptyState title="Page title" headingLevel={1} />);
    expect(screen.getByRole("heading", { level: 1, name: "Page title" })).toBeInTheDocument();
  });
});

describe("Kpi", () => {
  it("renders a plain KPI card", () => {
    const { container } = render(<Kpi eyebrow="Stored cases" value={3} />);
    expect(container.querySelector(".kpi")).not.toHaveClass("hero");
    expect(screen.getByText("3")).toHaveClass("big");
    expect(container.querySelector(".globe")).toBeNull();
  });
  it("draws the decorative globe only on the hero card", () => {
    const { container } = render(<Kpi hero eyebrow="Evaluations" value={1}><span>sub</span></Kpi>);
    expect(container.querySelector(".kpi.hero")).toBeInTheDocument();
    const globe = container.querySelector("svg.globe")!;
    expect(globe).toHaveAttribute("aria-hidden", "true");
    expect(screen.getByText("sub")).toBeInTheDocument();
  });
});
