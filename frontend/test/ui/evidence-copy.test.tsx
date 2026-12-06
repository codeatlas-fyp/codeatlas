import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CopyButton } from "../../src/ui/CopyButton";
import { EvidenceChip, safeHref } from "../../src/ui/EvidenceChip";

describe("safeHref", () => {
  it("keeps only http and https URLs", () => {
    expect(safeHref("https://github.com/o/r/pull/1")).toBe("https://github.com/o/r/pull/1");
    expect(safeHref("http://example.test")).toBe("http://example.test");
    for (const bad of ["javascript:alert(1)", "data:text/html,x", "/relative", "", null]) expect(safeHref(bad)).toBeNull();
  });
});

describe("EvidenceChip", () => {
  it("shows kind, ref and note as sent, as a link in a new tab when the API gives an http(s) href", () => {
    render(<EvidenceChip chip={{ evidence_id: "commit:abc", kind: "Commit", ref: "abc1234", note: "user-01: fix", href: "https://github.com/o/r/commit/abc" }} />);
    const link = screen.getByRole("link");
    expect(link).toHaveAttribute("href", "https://github.com/o/r/commit/abc");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveTextContent("Commitabc1234user-01: fix (opens in a new tab)");
    expect(link).toHaveAttribute("title", "commit:abc");
  });

  it("is plain text without a safe href", () => {
    render(<EvidenceChip chip={{ evidence_id: "x", kind: "Ref", ref: "r", note: "", href: "javascript:alert(1)" }} />);
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText("Ref").closest(".chip")?.tagName).toBe("SPAN");
  });
});

describe("CopyButton", () => {
  it("copies the value and says so", async () => {
    const writeText = vi.fn(async () => {});
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    render(<CopyButton value="abc" label="Copy bundle hash" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy bundle hash" }));
    expect(writeText).toHaveBeenCalledWith("abc");
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Copied"));
  });

  it("says when copying is not available", async () => {
    Object.defineProperty(navigator, "clipboard", { value: { writeText: vi.fn(async () => { throw new Error("denied"); }) }, configurable: true });
    render(<CopyButton value="abc" label="Copy" />);
    fireEvent.click(screen.getByRole("button"));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Copy is not available in this browser"));
  });
});
