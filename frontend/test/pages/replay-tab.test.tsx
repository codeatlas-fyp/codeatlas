import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { replaySteps } from "../../src/pages/case/ReplayTab";
import caseView from "../fixtures/case-view.json";
import bundleCorrupt from "../fixtures/error-bundle-corrupt.json";
import replayMatch from "../fixtures/replay-match.json";
import { calledPaths, json } from "../support/api";
import { caseRoutes, renderApp } from "../support/render";

const hash = caseView.bundle_hash;
const main = () => screen.getByRole("main");
const recomputed = replayMatch.stored_verdict_hash!.slice(0, 8) + "0a1be210" + replayMatch.stored_verdict_hash!.slice(16);
const mismatch = { ...replayMatch, match: false, recomputed_verdict_hash: recomputed, message: "recomputed verdict differs from the stored verdict" };
const refused = { ...replayMatch, match: false, refused: true, stored_verdict_hash: null, recomputed_verdict_hash: null, message: "Stored evaluation data failed validation.", limitations: [] };

describe("replaySteps", () => {
  it("marks the three steps from the API's booleans", () => {
    expect(replaySteps(replayMatch).map((s) => s.state)).toEqual(["ok", "ok", "ok"]);
    expect(replaySteps(mismatch).map((s) => s.state)).toEqual(["ok", "ok", "fail"]);
    expect(replaySteps(refused).map((s) => s.state)).toEqual(["fail", "skip", "skip"]);
    expect(replaySteps(refused)[0].detail).toBe("Failed: Stored evaluation data failed validation.");
  });
});

describe("Replay tab", () => {
  it("shows MATCH, the three steps, identical hash groups, facts and the CLI line", async () => {
    renderApp(`/cases/${hash}/replay`, caseRoutes(hash, json(caseView), json(replayMatch)));
    expect(await within(main()).findByRole("heading", { name: "MATCH: same verdict, same hash" })).toBeInTheDocument();
    expect(within(main()).getByText(`Recomputing from the frozen evidence gives exactly the stored verdict (${caseView.verdict}). Nothing was fetched from Jira or GitHub.`)).toBeInTheDocument();
    const steps = within(within(main()).getByRole("list", { name: "What replay does" })).getAllByRole("listitem");
    expect(steps.map((s) => s.className)).toEqual(["hstep ok", "hstep ok", "hstep ok"]);
    expect(steps[0]).toHaveTextContent("STEP 1 · ✓ done");
    const stored = within(main()).getByRole("group", { name: "Stored verdict hash" });
    expect(stored.querySelectorAll(".same")).toHaveLength(8);
    expect(stored.querySelectorAll(".diff")).toHaveLength(0);
    const facts = within(main()).getByRole("table");
    expect(within(facts).getByText(hash)).toBeInTheDocument();
    expect(within(facts).getByText(caseView.ruleset_version)).toBeInTheDocument();
    expect(within(facts).getByText(caseView.model_ids.join(", "))).toBeInTheDocument();
    expect(within(facts).getByRole("link")).toHaveAttribute("href", `/api/cases/${hash}/replay`);
    expect(within(main()).getByText(`$ uv run codeatlas replay bundles/${hash.slice(0, 8)}…`)).toBeInTheDocument();
    expect(within(main()).getByText(/^match\s+yes$/)).toBeInTheDocument();
  });

  it("shows MISMATCH with the API message and marks the differing group in text", async () => {
    renderApp(`/cases/${hash}/replay`, caseRoutes(hash, json(caseView), json(mismatch)));
    expect(await within(main()).findByRole("heading", { name: "MISMATCH: recomputing gives a different verdict" })).toBeInTheDocument();
    expect(within(main()).getByText(mismatch.message)).toBeInTheDocument();
    const recomputedGroups = within(main()).getByRole("group", { name: "Recomputed verdict hash" });
    expect(recomputedGroups.querySelectorAll(".diff")).toHaveLength(1);
    expect(within(recomputedGroups).getByText(/0a1be210/)).toHaveTextContent("0a1be210 (differs)");
    expect(within(main()).getByText("verdict_hash differs, exit 5")).toBeInTheDocument();
  });

  it("shows REFUSED for a corrupt case: no hashes, steps skipped, facts without the case view", async () => {
    renderApp(`/cases/${hash}/replay`, caseRoutes(hash, json(bundleCorrupt, 422), json(refused)));
    expect(await within(main()).findByRole("heading", { name: "REFUSED: the stored files fail their integrity check" })).toBeInTheDocument();
    expect(within(main()).getByText(/No verdict was recomputed/)).toHaveClass("note");
    expect(within(main()).queryByRole("group", { name: "Stored verdict hash" })).toBeNull();
    const steps = within(within(main()).getByRole("list", { name: "What replay does" })).getAllByRole("listitem");
    expect(steps.map((s) => s.className)).toEqual(["hstep fail", "hstep skip", "hstep skip"]);
    const facts = within(main()).getByRole("table");
    expect(within(facts).queryByText("Ruleset")).toBeNull();
    expect(within(main()).getByText("error (ReplayMismatchError), exit 5")).toBeInTheDocument();
  });

  it("lists the API's limitations", async () => {
    renderApp(`/cases/${hash}/replay`, caseRoutes(hash, json(caseView), json({ ...replayMatch, limitations: ["Effective policy source was not recorded in this bundle."] })));
    expect(await within(main()).findByText("Effective policy source was not recorded in this bundle.")).toBeInTheDocument();
  });

  it("runs the replay again on request", async () => {
    const { fetchSpy } = renderApp(`/cases/${hash}/replay`, caseRoutes(hash, json(caseView), json(replayMatch)));
    fireEvent.click(await within(main()).findByRole("button", { name: "Run replay again" }));
    await waitFor(() => expect(calledPaths(fetchSpy).filter((p) => p === `/api/cases/${hash}/replay`)).toHaveLength(2));
    expect(await within(main()).findByRole("heading", { name: "MATCH: same verdict, same hash" })).toBeInTheDocument();
  });

  it("shows loading and the replay API's error as sent", async () => {
    const loading = renderApp(`/cases/${hash}/replay`, caseRoutes(hash, json(caseView), "pending"));
    expect(within(main()).getByText("Replaying the stored bundle…")).toBeInTheDocument();
    loading.unmount();
    renderApp(`/cases/${hash}/replay`, caseRoutes(hash, json(caseView), json({ error: { code: "case_not_found", message: "no case 'x'", details: {} } }, 404)));
    expect(await within(main()).findByText("no case 'x'")).toBeInTheDocument();
  });
});
