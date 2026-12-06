import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "../../src/api/client";
import { errorTitle } from "../../src/ui/ErrorPage";
import caseView from "../fixtures/case-view.json";
import bundleCorrupt from "../fixtures/error-bundle-corrupt.json";
import evaluationStages from "../fixtures/evaluation-stages.json";
import replayMatch from "../fixtures/replay-match.json";
import { json } from "../support/api";
import { caseRoutes, caseTabRoutes, renderApp } from "../support/render";

const hash = caseView.bundle_hash;
const bad = "0".repeat(64);
const main = () => screen.getByRole("main");
const notFound = { error: { code: "case_not_found", message: `no case '${bad}'`, details: {} } };
const refused = { ...replayMatch, match: false, refused: true, stored_verdict_hash: null, recomputed_verdict_hash: null, message: "Stored evaluation data failed validation." };

describe("errorTitle", () => {
  it("names the case errors as the classic error page does, and anything else plainly", () => {
    expect(errorTitle(new ApiError("x", "case_not_found", 404))).toBe("No such case");
    expect(errorTitle(new ApiError("x", "requirement_not_in_case", 404))).toBe("That requirement is not part of this case");
    expect(errorTitle(new ApiError("x", "bundle_corrupt", 422))).toBe("This bundle failed its integrity check");
    expect(errorTitle(new ApiError("x", "network_error", null))).toBe("CodeAtlas could not be reached");
    expect(errorTitle(new ApiError("x", "something_new", 500))).toBe("Something went wrong");
    expect(errorTitle(new Error("x"))).toBe("Something went wrong");
  });
});

describe("error pages", () => {
  it("unknown /app route: Not found with a way back", async () => {
    renderApp("/no/such/page");
    expect(await screen.findByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to Overview" })).toHaveAttribute("href", "/overview");
  });

  it("unknown case hash: the API's message under a plain title, no tabs, and ways back", async () => {
    renderApp(`/cases/${bad}`, caseRoutes(bad, json(notFound, 404), json(notFound, 404)));
    const page = await within(main()).findByRole("alert");
    expect(within(page).getByRole("heading", { level: 1, name: "No such case" })).toBeInTheDocument();
    expect(within(page).getByText("404 · case_not_found")).toHaveClass("eyebrow");
    expect(within(page).getByText(notFound.error.message)).toBeInTheDocument();
    expect(within(page).getByRole("link", { name: "Back to Overview" })).toHaveAttribute("href", "/overview");
    expect(within(page).getByRole("link", { name: "All cases" })).toHaveAttribute("href", "/cases");
    expect(within(main()).queryByRole("navigation", { name: "Case sections" })).toBeNull();
  });

  it("bundle_corrupt: the integrity page with a way to the replay, which still shows REFUSED", async () => {
    const overview = renderApp(`/cases/${hash}`, caseRoutes(hash, json(bundleCorrupt, 422), json(refused)));
    const page = await within(main()).findByRole("alert");
    expect(within(page).getByRole("heading", { name: "This bundle failed its integrity check" })).toBeInTheDocument();
    expect(within(page).getByText(bundleCorrupt.error.message)).toBeInTheDocument();
    expect(within(page).getByRole("link", { name: "See the replay" })).toHaveAttribute("href", `/cases/${hash}/replay`);
    overview.unmount();
    renderApp(`/cases/${hash}/replay`, caseRoutes(hash, json(bundleCorrupt, 422), json(refused)));
    expect(await within(main()).findByRole("heading", { name: "REFUSED: the stored files fail their integrity check" })).toBeInTheDocument();
    expect(within(main()).getByRole("navigation", { name: "Case sections" })).toBeInTheDocument();
  });

  it("requirement_not_in_case: a plain page with a way back to the case", async () => {
    renderApp(`/cases/${hash}/requirements/NOPE-1`, {
      ...caseRoutes(hash, json(caseView), json(replayMatch)),
      ...caseTabRoutes(hash, "NOPE-1", { requirement: json({ error: { code: "requirement_not_in_case", message: "NOPE-1 is not part of this case", details: {} } }, 404) }),
    });
    const page = await within(main()).findByRole("alert");
    expect(within(page).getByRole("heading", { name: "That requirement is not part of this case" })).toBeInTheDocument();
    expect(within(page).getByText("NOPE-1 is not part of this case")).toBeInTheDocument();
    expect(within(page).getByRole("link", { name: "Back to the case overview" })).toHaveAttribute("href", `/cases/${hash}`);
  });

  it("network error: says CodeAtlas could not be reached, offers Try again and a way back", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    const { MemoryRouter } = await import("react-router");
    const { AppRoutes } = await import("../../src/app/router");
    const { render } = await import("@testing-library/react");
    render(<MemoryRouter initialEntries={[`/cases/${hash}`]}><AppRoutes /></MemoryRouter>);
    await waitFor(() => expect(main().querySelector(".errorpage")).not.toBeNull());
    const page = main().querySelector(".errorpage") as HTMLElement;
    expect(within(page).getByRole("heading", { name: "CodeAtlas could not be reached" })).toBeInTheDocument();
    expect(within(page).getByText("Could not reach the CodeAtlas server.")).toBeInTheDocument();
    expect(within(page).getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(within(page).getByRole("link", { name: "Back to Overview" })).toBeInTheDocument();
  });

  it("unknown evaluation: the API's message with ways back to evaluations", async () => {
    renderApp("/evaluations/missing", {
      "/api/evaluations/missing": json({ error: { code: "evaluation_not_found", message: "No such evaluation.", details: {} } }, 404),
      "/api/evaluation-stages": json(evaluationStages),
    });
    const page = await within(main()).findByRole("alert");
    expect(within(page).getByRole("heading", { name: "Something went wrong" })).toBeInTheDocument();
    expect(within(page).getByText("No such evaluation.")).toBeInTheDocument();
    expect(within(page).getByRole("link", { name: "All evaluations" })).toHaveAttribute("href", "/evaluations");
  });
});
