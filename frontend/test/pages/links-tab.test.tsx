import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { LinksView, SemanticRun } from "../../src/api/types";
import { DENSE_DEMO_NOTE, ranDenseRankers, stateClass } from "../../src/pages/case/LinksTab";
import caseView from "../fixtures/case-view.json";
import linksView from "../fixtures/links-view.json";
import replayMatch from "../fixtures/replay-match.json";
import semanticRuns from "../fixtures/semantic-runs.json";
import { json, type Stub } from "../support/api";
import { caseRoutes, caseTabRoutes, renderApp } from "../support/render";

const hash = caseView.bundle_hash;
const base = linksView as LinksView;
const runs = semanticRuns as SemanticRun[];
const main = () => screen.getByRole("main");
const open = async (links: Stub, runsStub: Stub = json(runs)) => {
  renderApp(`/cases/${hash}/links`, { ...caseRoutes(hash, json(caseView), json(replayMatch)), ...caseTabRoutes(hash, "x", { links, runs: runsStub }) });
};

describe("stateClass", () => {
  it("turns a link state into a CSS class only", () => {
    expect(stateClass("OBSERVED")).toBe("ls-observed");
    expect(stateClass("DETERMINISTICALLY_DERIVED")).toBe("ls-deterministically-derived");
    expect(stateClass("New State")).toBe("ls-new-state");
  });
});

describe("Trace links tab", () => {
  it("maps requirements to changed functions with the API's link states and legend", async () => {
    await open(json(base));
    const map = await within(main()).findByRole("img");
    const link = base.links[0];
    expect(map.querySelector("desc")).toHaveTextContent(`${link.key} to ${link.entity_id}: ${link.state_label}.`);
    expect(map.querySelector(`path.${stateClass(link.state)}`)).not.toBeNull();
    const legend = within(main()).getByRole("list", { name: "Link states" });
    const items = within(legend).getAllByRole("listitem").map((li) => li.textContent);
    expect(items).toEqual(Object.entries(base.state_labels).map(([state, label]) => `${label} ${base.state_counts[state] ?? 0}`));
  });

  it("lists every link grouped by requirement, with reasons and evidence as sent", async () => {
    await open(json(base));
    const section = await within(main()).findByRole("region", { name: "Every link and why" });
    const link = base.links[0];
    const group = within(section).getByText(link.key, { selector: ".cid" }).closest("details") as HTMLElement;
    expect(group).toHaveAttribute("open");
    expect(within(group).getByText(link.reasons[0])).toBeInTheDocument();
    expect(within(group).getByText(link.state_label)).toBeInTheDocument();
    expect(group.querySelectorAll(".chip")).toHaveLength(link.evidence.length);
  });

  it("shows suggestions in the API's rank order with raw ranks and scores, marked unverified", async () => {
    await open(json(base));
    expect(await within(main()).findByRole("note")).toHaveTextContent("UNVERIFIED");
    const crit = base.criteria[0];
    const table = within(main()).getByRole("table", { name: `Unverified suggestions for ${crit.criterion_id}, in the API's rank order` });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).getAllByRole("cell")[0].textContent)).toEqual(crit.candidates.map((c) => String(c.rank)));
    const first = within(rows[0]).getAllByRole("cell");
    expect(first[3]).toHaveTextContent(String(crit.candidates[0].bm25_rank ?? "—"));
    expect(first[4]).toHaveTextContent(crit.candidates[0].dense_rank === null ? "—" : String(crit.candidates[0].dense_rank));
    expect(first[5]).toHaveTextContent(String(crit.candidates[0].fused_score));
    for (const model of base.model_ids) expect(within(main()).getAllByText(model).some((el) => el.classList.contains("tag"))).toBe(true);
  });

  it("shows a fallback run as BM25 only, with the API reason and the raw status in a title", async () => {
    await open(json(base));
    const run = runs[0];
    expect(run.status).toBe("fallback");
    const tags = await within(main()).findAllByText("BM25 only: dense rankers did not run", { selector: ".tag" });
    expect(tags).toHaveLength(runs.length);
    expect(tags[0].parentElement).toHaveAttribute("title", "status: fallback");
    expect(within(main()).getAllByText(run.reason)).toHaveLength(runs.length);
    expect(within(main()).queryByText(/semantic run: fallback/)).toBeNull();
  });

  it("shows an unavailable run as no semantic run recorded", async () => {
    await open(json(base), json(runs.map((r) => ({ ...r, status: "unavailable", reason: "the semantic stage did not run" }))));
    const tags = await within(main()).findAllByText("No semantic run recorded", { selector: ".tag" });
    expect(tags[0].parentElement).toHaveAttribute("title", "status: unavailable");
    expect(within(main()).getAllByText("the semantic stage did not run").length).toBe(runs.length);
  });

  it("lists each ranker as a chip with its state, model id and reason", async () => {
    await open(json(base));
    const lists = await within(main()).findAllByRole("list", { name: "Rankers" });
    const chips = within(lists[0]).getAllByText(/ (ok|unavailable)$/, { selector: ".tag" }).map((t) => t.textContent);
    expect(chips).toEqual(runs[0].rankers.map((r) => `${r.name} ${r.state}`));
    const minilm = runs[0].rankers.find((r) => r.name === "minilm")!;
    expect(lists[0]).toHaveTextContent(`${minilm.model_id} · ${minilm.reason}`);
  });

  it("marks abstained and no-match criteria clearly", async () => {
    const abstained = runs.map((r, i) => (i === 0 ? { ...r, status: "abstained", reason: "the gate abstained: no candidate is close enough" } : r));
    const noMatch = { ...base, criteria: base.criteria.map((c, i) => (i === 1 ? { ...c, candidates: [] } : c)) };
    await open(json(noMatch), json(abstained));
    expect(await within(main()).findByText("semantic run: abstained")).toHaveClass("tag");
    expect(within(main()).getByText("Semantic run abstained: the gate abstained: no candidate is close enough")).toBeInTheDocument();
    expect(within(main()).getByText("no match")).toHaveClass("tag", "unknown");
    expect(within(main()).getByText("No match: no candidates were ranked for this criterion.")).toBeInTheDocument();
  });

  it("shows the C9 card with the API's message unchanged", async () => {
    await open(json(base));
    const card = await within(main()).findByRole("region", { name: new RegExp(base.c9!.name) });
    expect(within(card).getByText(base.c9!.message)).toBeInTheDocument();
    expect(within(card).getByText(`${base.c9!.outcome_label} · ${base.c9!.severity_label}`)).toHaveClass("tag");
  });

  it("says when there is nothing to map or link", async () => {
    await open(json({ ...base, entities: [], links: [], criteria: [], c9: null }));
    expect(await within(main()).findByText("No changed functions were mapped for this pull request.")).toBeInTheDocument();
    expect(within(main()).getByText("No trace links: no changed function or no requirement key.")).toBeInTheDocument();
    expect(within(main()).getByText("No criteria are available for semantic suggestions.")).toBeInTheDocument();
  });

  it("shows API errors as sent: links fail the tab, semantic runs fail only their part", async () => {
    await open(json(base), json({ error: { code: "internal_error", message: "Semantic runs are unavailable.", details: {} } }, 500));
    expect(await within(main()).findByText("Semantic runs are unavailable.")).toBeInTheDocument();
    expect(within(main()).getByRole("region", { name: "Every link and why" })).toBeInTheDocument();
    document.body.innerHTML = "";
    await open(json({ error: { code: "bundle_corrupt", message: "Stored evaluation data failed validation.", details: {} } }, 422));
    expect((await within(main()).findAllByText("Stored evaluation data failed validation.")).length).toBeGreaterThan(0);
  });
});

describe("dense demo note (opt-in dense worker)", () => {
  const dense = runs.map((r) => ({ ...r, status: "accepted", rankers: r.rankers.map((k) => ({ ...k, state: "ok", reason: null, model_id: `${k.name}@pinned` })) }));

  it("detects a run where a dense ranker ran", () => {
    expect(ranDenseRankers(runs)).toBe(false); // the fixture: BM25 only
    expect(ranDenseRankers(dense)).toBe(true);
    expect(ranDenseRankers([])).toBe(false);
  });

  it("says a dense run is a demo configuration, and stays silent for BM25 only", async () => {
    await open(json(base), json(dense));
    expect(await within(main()).findByText(DENSE_DEMO_NOTE)).toHaveAttribute("role", "note");
    expect(DENSE_DEMO_NOTE).toBe("Demo configuration: not the evaluated V2 configuration (BM25 only). Gate profile provisional.");
    document.body.innerHTML = "";
    await open(json(base));
    await within(main()).findAllByText("BM25 only: dense rankers did not run", { selector: ".tag" });
    expect(within(main()).queryByText(DENSE_DEMO_NOTE)).toBeNull();
  });
});
