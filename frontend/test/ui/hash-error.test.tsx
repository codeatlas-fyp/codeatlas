import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ApiError } from "../../src/api/client";
import { ErrorNote } from "../../src/ui/ErrorNote";
import { HashGroups, hashGroups } from "../../src/ui/HashGroups";

const stored = "cf5172725fbd8931cf58f5fba0df57f0074149b8491206edf96e1303d160f32e";

describe("hashGroups", () => {
  it("splits into 8-character groups", () => {
    expect(hashGroups(stored)).toEqual(["cf517272", "5fbd8931", "cf58f5fb", "a0df57f0", "074149b8", "491206ed", "f96e1303", "d160f32e"]);
  });
  it("keeps a short last group and supports other sizes", () => {
    expect(hashGroups("abcdefghij", 4)).toEqual(["abcd", "efgh", "ij"]);
    expect(hashGroups("")).toEqual([]);
  });
});

describe("HashGroups", () => {
  it("renders plain groups with the full hash as a title", () => {
    render(<HashGroups value={stored} label="Stored verdict hash" />);
    const group = screen.getByRole("group", { name: "Stored verdict hash" });
    expect(group).toHaveAttribute("title", stored);
    expect(group.querySelectorAll(":scope > span")).toHaveLength(8);
    expect(group.querySelector(".same, .diff")).toBeNull();
  });

  it("marks matching groups and names differing groups in text", () => {
    const recomputed = stored.slice(0, 8) + "0a1be210" + stored.slice(16);
    render(<HashGroups value={recomputed} compareTo={stored} label="Recomputed verdict hash" />);
    const group = screen.getByRole("group", { name: "Recomputed verdict hash" });
    const spans = group.querySelectorAll(":scope > span");
    expect(spans[0]).toHaveClass("same");
    expect(spans[1]).toHaveClass("diff");
    expect(spans[1]).toHaveTextContent("0a1be210 (differs)");
    expect(group.querySelectorAll(".diff")).toHaveLength(1);
  });
});

describe("ErrorNote", () => {
  it("shows the API code and the API message exactly", () => {
    render(<ErrorNote error={new ApiError("Pull request #2 is not open.", "pull_request_not_open", 409)} />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("pull_request_not_open");
    expect(screen.getByText("Pull request #2 is not open.")).toBeInTheDocument();
  });
  it("shows a plain error's message without a code", () => {
    const { container } = render(<ErrorNote error={new Error("Plain failure.")} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Plain failure.");
    expect(container.querySelector(".tag")).toBeNull();
  });
  it("still says something for a non-error value", () => {
    render(<ErrorNote error="boom" />);
    expect(screen.getByRole("alert")).toHaveTextContent("Something went wrong.");
  });
});
