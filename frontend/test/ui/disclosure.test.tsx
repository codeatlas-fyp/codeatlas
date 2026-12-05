import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Disclosure } from "../../src/ui/Disclosure";

describe("Disclosure", () => {
  it.each([1, 2, 3, 4] as const)("renders level %i as a native details card", (level) => {
    const { container } = render(<Disclosure level={level} summary={<span>Head</span>}>Inside</Disclosure>);
    const details = container.querySelector("details")!;
    expect(details).toHaveClass(`L${level}`);
    expect(details.querySelector(":scope > summary")).toHaveTextContent("Head");
    expect(details.querySelector(":scope > .body")).toHaveTextContent("Inside");
  });

  it("shows the chevron on levels 1 to 3 only, hidden from assistive tech", () => {
    const { container } = render(<>
      <Disclosure level={3} summary="three" />
      <Disclosure level={4} summary="four" />
    </>);
    const [three, four] = container.querySelectorAll("details");
    expect(three.querySelector(".chev")).toHaveAttribute("aria-hidden", "true");
    expect(four.querySelector(".chev")).toBeNull();
  });

  it("is closed unless defaultOpen is set", () => {
    const { container } = render(<>
      <Disclosure level={2} summary="closed" />
      <Disclosure level={2} summary="open" defaultOpen />
    </>);
    const [closed, open] = container.querySelectorAll("details");
    expect(closed).not.toHaveAttribute("open");
    expect(open).toHaveAttribute("open");
  });

  it("nests levels like the mock-up (case > section > group > check)", () => {
    const { container } = render(<Disclosure level={1} summary="case" defaultOpen>
      <Disclosure level={2} summary="Checks" defaultOpen>
        <Disclosure level={3} summary="Violated" defaultOpen>
          <Disclosure level={4} summary="one check">evidence</Disclosure>
        </Disclosure>
      </Disclosure>
    </Disclosure>);
    expect(container.querySelector(".L1 .L2 .L3 .L4")).toHaveTextContent("evidence");
  });

  it("reports the new open state when toggled", () => {
    const onToggle = vi.fn();
    const { container } = render(<Disclosure level={2} summary="toggle me" onToggle={onToggle}>x</Disclosure>);
    const details = container.querySelector("details")!;
    details.open = true;
    fireEvent(details, new Event("toggle"));
    expect(onToggle).toHaveBeenLastCalledWith(true);
    expect(screen.getByText("toggle me")).toBeInTheDocument();
  });
});
