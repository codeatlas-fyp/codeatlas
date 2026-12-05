import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Stamp } from "../../src/ui/Stamp";
import { Tag } from "../../src/ui/Tag";
import { TONES, toneOf } from "../../src/ui/tone";

describe("toneOf", () => {
  it("uses a token tone named by the value, case-insensitively", () => {
    expect(toneOf("FAIL")).toBe("fail");
    expect(toneOf("Pass")).toBe("pass");
  });
  it("falls back to muted for anything without a token", () => {
    expect(toneOf("CORRUPT")).toBe("muted");
    expect(toneOf("")).toBe("muted");
    expect(toneOf(null)).toBe("muted");
    expect(toneOf(undefined)).toBe("muted");
  });
  it("has exactly the colour tokens plus muted", () => {
    expect([...TONES]).toEqual(["pass", "fail", "review", "unknown", "muted"]);
  });
});

describe("Stamp", () => {
  it("always shows its text, so colour is never the only signal", () => {
    const { container } = render(<Stamp label="REVIEW" />);
    const stamp = container.querySelector(".stamp")!;
    expect(stamp).toHaveTextContent("REVIEW");
    expect(stamp).toHaveClass("stamp--review");
    expect(stamp).toHaveAttribute("data-tone", "review");
  });
  it("shows an unknown API value as is, in the muted tone", () => {
    render(<Stamp label="NEW_VALUE" />);
    expect(screen.getByText("NEW_VALUE")).toHaveClass("stamp--muted");
  });
  it("lets the caller choose the tone and size", () => {
    render(<Stamp label="CORRUPT" tone="muted" size="sm" />);
    const stamp = screen.getByText("CORRUPT");
    expect(stamp).toHaveClass("stamp", "stamp--muted", "stamp--sm");
    render(<Stamp label="MATCH" tone="pass" size="lg" />);
    expect(screen.getByText("MATCH")).toHaveClass("stamp--pass", "stamp--lg");
  });
});

describe("Tag", () => {
  it("renders a plain tag by default", () => {
    render(<Tag>Commits 1</Tag>);
    expect(screen.getByText("Commits 1").className).toBe("tag");
  });
  it.each(["pass", "fail", "review", "unknown", "info", "sage"] as const)("adds the %s tone class", (tone) => {
    render(<Tag tone={tone}>label</Tag>);
    expect(screen.getByText("label")).toHaveClass("tag", tone);
  });
});
