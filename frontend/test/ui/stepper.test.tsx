import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Stepper, stepStates, type StepperStage } from "../../src/ui/Stepper";

// Stub stages. In the app these come from GET /api/evaluation-stages.
const stages: StepperStage[] = [
  { id: "queued", label: "Queued", detail: "Waiting for a worker", time: "14:02:01" },
  { id: "pr", label: "Pull request" },
  { id: "semantic", label: "Semantic" },
  { id: "complete", label: "Completed" },
];

describe("stepStates", () => {
  it("marks stages before the current one done", () => {
    expect(stepStates(stages, "semantic")).toEqual(["done", "done", "now", "pending"]);
  });
  it("marks the failed stage and leaves later ones pending", () => {
    expect(stepStates(stages, "semantic", "pr")).toEqual(["done", "failed", "pending", "pending"]);
  });
  it("marks everything done when complete", () => {
    expect(stepStates(stages, null, null, true)).toEqual(["done", "done", "done", "done"]);
  });
  it("leaves everything pending when the current id is unknown", () => {
    expect(stepStates(stages, "not-a-stage")).toEqual(["pending", "pending", "pending", "pending"]);
  });
});

describe("Stepper", () => {
  it("renders the API labels in API order inside a polite live region", () => {
    render(<Stepper label="Evaluation stages" stages={stages} current="semantic" />);
    const list = screen.getByRole("list", { name: "Evaluation stages" });
    expect(list).toHaveAttribute("aria-live", "polite");
    expect(list).toHaveClass("stepper");
    const items = within(list).getAllByRole("listitem");
    expect(items.map((item) => item.firstChild?.textContent)).toEqual(["Queued", "Pull request", "Semantic", "Completed"]);
  });

  it("states each step's state in text, not only colour", () => {
    render(<Stepper label="Stages" stages={stages} current="semantic" />);
    const items = screen.getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Queued, finished");
    expect(items[2]).toHaveTextContent("Semantic, in progress");
    expect(items[2]).toHaveClass("now");
    expect(items[2]).toHaveAttribute("aria-current", "step");
    expect(items[3]).toHaveTextContent("Completed, not started");
  });

  it("shows a failed step", () => {
    render(<Stepper label="Stages" stages={stages} failed="pr" />);
    const failed = screen.getAllByRole("listitem")[1];
    expect(failed).toHaveClass("failed");
    expect(failed).toHaveTextContent("Pull request, failed");
  });

  it("sets the grid to the number of stages", () => {
    render(<Stepper label="Stages" stages={stages} />);
    expect(screen.getByRole("list").style.getPropertyValue("--steps")).toBe("4");
  });

  it("list variant shows marks, details and times", () => {
    const { container } = render(<Stepper label="Stages" stages={stages} current="semantic" variant="list" />);
    expect(screen.getByRole("list")).toHaveClass("vsteps");
    const dots = [...container.querySelectorAll(".dot")].map((dot) => dot.textContent);
    expect(dots).toEqual(["✓", "✓", "3", "4"]);
    expect(screen.getByText("Waiting for a worker")).toBeInTheDocument();
    expect(screen.getByText("14:02:01")).toBeInTheDocument();
    render(<Stepper label="Failed run" stages={stages} failed="pr" variant="list" />);
    const failedList = screen.getByRole("list", { name: "Failed run" });
    expect(failedList.querySelector(".dot.failed")).toHaveTextContent("✕");
  });
});
