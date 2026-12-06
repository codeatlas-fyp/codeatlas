import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import caseView from "../fixtures/case-view.json";
import replayMatch from "../fixtures/replay-match.json";
import { json } from "../support/api";
import { caseRoutes, renderApp } from "../support/render";

const hash = caseView.bundle_hash;
const main = () => screen.getByRole("main");
const openOverview = async (view: unknown = caseView, replay: unknown = replayMatch) => {
  renderApp(`/cases/${hash}`, caseRoutes(hash, json(view), json(replay)));
  await within(main()).findByText("Why this verdict");
};
const group = (label: string) => within(main()).getByText(label, { selector: "strong" }).closest("details") as HTMLDetailsElement;

/** A FAIL variant built from the real fixture: one violated check with evidence, rule 1 applied. */
const failing = {
  ...caseView,
  verdict: "FAIL",
  deciding_rule: 1,
  reason: "C3: a blocking check was violated.",
  rules: caseView.rules.map((rule) => ({ ...rule, applied: rule.index === 1 })),
  counts: { ...caseView.counts, violated: 1, unknown: 1 },
  checks: [
    { ...caseView.checks[0], group: "violated", tone: "fail", outcome_label: "Violated", severity_label: "Blocking check",
      evidence: [
        { evidence_id: "jira:1", kind: "Jira", ref: "SBX-4 #1", note: "approved", href: "https://example.atlassian.net/browse/SBX-4" },
        { evidence_id: "ref:2", kind: "Ref", ref: "bad", note: "not a link", href: "javascript:alert(1)" },
      ] },
    ...caseView.checks.slice(1),
  ],
};

describe("Case Overview", () => {
  it("shows the reason and the four rules, with the deciding rule highlighted and stated in text", async () => {
    await openOverview(failing);
    expect(within(main()).getByText("C3: a blocking check was violated.")).toHaveClass("reason");
    expect(within(main()).getByText("Rule 1 decided")).toHaveClass("tag", "fail");
    const rules = within(main()).getAllByRole("listitem").filter((li) => li.classList.contains("rule"));
    expect(rules).toHaveLength(4);
    expect(rules[0]).toHaveClass("rule", "on", "tone-fail");
    expect(rules[0]).toHaveTextContent("RULE 1 · APPLIED");
    expect(rules[0]).toHaveTextContent("(this rule decided)");
    expect(rules[1]).not.toHaveClass("on");
    expect(rules.map((r) => r.textContent)).toEqual(expect.arrayContaining([expect.stringContaining(caseView.rules[3].text)]));
  });

  it("uses the API's deciding rule and verdict tone for the real UNKNOWN case", async () => {
    await openOverview();
    expect(within(main()).getByText(`Rule ${caseView.deciding_rule} decided`)).toHaveClass("tag", "unknown");
  });

  it("groups checks in backend order with API counts, violated and missing evidence open", async () => {
    await openOverview(failing);
    const filters = within(main()).getByRole("group", { name: "Filter checks" });
    expect(within(filters).getAllByRole("button").map((b) => b.textContent)).toEqual([
      `All ${failing.counts.all}`, `Violated ${failing.counts.violated}`, `Missing evidence ${failing.counts.unknown}`,
      `Satisfied ${failing.counts.satisfied}`, `Not checked ${failing.counts.not_checked}`,
    ]);
    expect(group("Violated").open).toBe(true);
    expect(group("Missing evidence").open).toBe(true);
    expect(group("Satisfied").open).toBe(false);
    const violated = within(group("Violated"));
    expect(violated.getByText(failing.checks[0].case)).toHaveClass("cid");
    expect(violated.getByText("Violated · Blocking check")).toHaveClass("tag", "fail");
  });

  it("filters to one group and expands or collapses all", async () => {
    await openOverview();
    const filters = within(main()).getByRole("group", { name: "Filter checks" });
    fireEvent.click(within(filters).getByRole("button", { name: /Satisfied/ }));
    expect(within(filters).getByRole("button", { name: /Satisfied/ })).toHaveAttribute("aria-pressed", "true");
    expect(within(main()).queryByText("Missing evidence", { selector: "strong" })).toBeNull();
    expect(group("Satisfied").open).toBe(true);
    fireEvent.click(within(filters).getByRole("button", { name: /^All/ }));
    fireEvent.click(within(main()).getByRole("button", { name: "Expand all" }));
    expect(group("Satisfied").open).toBe(true);
    expect(group("Not checked").open).toBe(true);
    fireEvent.click(within(main()).getByRole("button", { name: "Collapse all" }));
    expect(group("Missing evidence").open).toBe(false);
  });

  it("links evidence only for http(s) hrefs from the API", async () => {
    await openOverview(failing);
    const link = within(main()).getByRole("link", { name: /SBX-4 #1/ });
    expect(link).toHaveAttribute("href", "https://example.atlassian.net/browse/SBX-4");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(within(main()).queryByRole("link", { name: /bad/ })).toBeNull();
    expect(within(main()).getByText("bad").closest(".chip")?.tagName).toBe("SPAN");
    expect(document.querySelector('a[href^="javascript:"]')).toBeNull();
  });

  it("says when a result rests on missing evidence", async () => {
    await openOverview();
    expect(within(group("Missing evidence")).getAllByText("No evidence items: this result rests on what is missing.").length).toBeGreaterThan(0);
  });

  it("shows the replay card from /replay, linking to the Replay tab", async () => {
    await openOverview();
    const card = await within(main()).findByRole("link", { name: /Replay.*Recomputed offline, same verdict hash/ });
    expect(card).toHaveAttribute("href", `/cases/${hash}/replay`);
    expect(within(card).getByText("MATCH")).toHaveClass("stamp--pass");
  });

  it("shows the requirement with the API's version and approval labels, as sent", async () => {
    await openOverview();
    const req = caseView.requirements[0];
    expect(within(main()).getByText(`${req.versions_label} · ${req.approval_label}`)).toBeInTheDocument();
    expect(within(main()).getByRole("link", { name: "Timeline →" })).toHaveAttribute("href", `/cases/${hash}/requirements/${req.key}`);
    document.body.innerHTML = "";
    await openOverview({ ...caseView, requirements: [{ ...req, latest_approved: null, frozen_history: true, versions: 0,
      versions_label: "cutoff snapshot · versions not rebuilt", approval_label: "approval unknown" }] });
    expect(within(main()).getByText("cutoff snapshot · versions not rebuilt · approval unknown")).toBeInTheDocument();
    expect(within(main()).queryByText(/not approved/)).toBeNull();
    expect(within(main()).getByText("frozen history")).toHaveClass("tag", "sage");
  });

  it("says when no key was found", async () => {
    await openOverview({ ...caseView, requirements: [] });
    expect(within(main()).getByText("No Jira key was found in the branch, PR or commits.")).toBeInTheDocument();
  });

  it("shows evidence counts and provenance, with Not recorded for missing values", async () => {
    await openOverview({ ...caseView, policy_source: null, identity_map_source: null, collection_notes: ["work item SBX-99 not found"] });
    for (const item of caseView.evidence_counts) expect(within(main()).getByText(`${item.name} ${item.count}`)).toHaveClass("tag");
    const table = within(main()).getByRole("table");
    expect(within(table).getByText(caseView.ruleset_version)).toBeInTheDocument();
    expect(within(table).getAllByText("Not recorded in this bundle").length).toBeGreaterThanOrEqual(2);
    expect(within(table).getByText(`v${caseView.bundle_schema_version} · ${caseView.codeatlas_version}`)).toBeInTheDocument();
    expect(within(main()).getByRole("heading", { name: "Collection notes" })).toBeInTheDocument();
    expect(within(main()).getByText("work item SBX-99 not found")).toBeInTheDocument();
  });

  it("copies the bundle hash", async () => {
    const writeText = vi.fn(async () => {});
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    await openOverview();
    fireEvent.click(within(main()).getByRole("button", { name: "Copy bundle hash" }));
    expect(writeText).toHaveBeenCalledWith(hash);
    await waitFor(() => expect(within(main()).getByText("Copied")).toBeInTheDocument());
  });

  it("shows the replay API's error without hiding the overview", async () => {
    renderApp(`/cases/${hash}`, caseRoutes(hash, json(caseView), json({ error: { code: "internal_error", message: "Replay is unavailable.", details: {} } }, 500)));
    expect(await within(main()).findByText("Replay is unavailable.")).toBeInTheDocument();
    expect(within(main()).getByText("Why this verdict")).toBeInTheDocument();
  });
});
