import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { GraphView } from "../../src/api/types";
import {
  codeNeighbours, drawableEdges, edgeStyle, focusNodes, FULL_DRAW_LIMIT, indexGraph, layout, nodeLabel, PAGE_SIZE, searchNodes,
} from "../../src/pages/case/GraphTab";
import caseView from "../fixtures/case-view.json";
import graph from "../fixtures/graph.json";
import replayMatch from "../fixtures/replay-match.json";
import { json, type Stub } from "../support/api";
import { caseRoutes, caseTabRoutes, renderApp } from "../support/render";

const hash = caseView.bundle_hash;
const base = graph as GraphView;
const main = () => screen.getByRole("main");
const open = async (stub: Stub) => {
  renderApp(`/cases/${hash}/graph`, { ...caseRoutes(hash, json(caseView), json(replayMatch)), ...caseTabRoutes(hash, "x", { graph: stub }) });
};
const nodeButtons = () => [...main().querySelectorAll("g.gnode")] as SVGGElement[];
const drawnIds = () => nodeButtons().map((g) => g.getAttribute("aria-label"));
const showAll = () => fireEvent.click(within(main()).getByRole("button", { name: "Show all nodes" }));

/** Variant with an uncertain edge, an unrecorded one and one that names a missing node. */
const mixed: GraphView = {
  ...base,
  edges: [
    ...base.edges,
    { ...base.edges[0], id: "e-uncertain", confident: false },
    { ...base.edges[0], id: "e-unknown", confident: null },
    { ...base.edges[0], id: "e-missing", dst: "code:not-in-this-graph" },
  ],
};

type Node = GraphView["nodes"][number];
type Edge = GraphView["edges"][number];
const node = (id: string, kind: string, file: string | null = null): Node => ({ id, kind, entity_id: kind === "change" || kind === "requirement" || kind === "criterion" ? null : id.slice(5), file, start_line: file ? 1 : null, end_line: file ? 2 : null, revision: null });
const edge = (kind: string, src: string, dst: string): Edge => ({ id: `${kind}:${src}->${dst}`, src, dst, kind, confident: true, resolution_status: null, evidence_refs: [] });

/**
 * A synthetic graph shaped like a real one: one change that changes 3 entities, one requirement
 * with 2 criteria, 2 trace links, and `size` code nodes joined by CALLS and IMPORTS chains.
 */
function bigGraph(size: number): GraphView {
  const nodes: Node[] = [node("change:x", "change"), node("req:R", "requirement"), node("crit:R:1", "criterion"), node("crit:R:2", "criterion")];
  for (let i = 0; i < size; i += 1) nodes.push(node(`code:m${Math.floor(i / 50)}.f${i}`, i % 3 === 0 ? "function" : "method", `pkg/m${Math.floor(i / 50)}.py`));
  const code = (i: number) => nodes[4 + i].id;
  const edges: Edge[] = [
    edge("CHANGES", "change:x", code(10)), edge("CHANGES", "change:x", code(20)), edge("CHANGES", "change:x", code(30)),
    edge("HAS_CRITERION", "req:R", "crit:R:1"), edge("HAS_CRITERION", "req:R", "crit:R:2"),
    edge("TRACE", "req:R", code(10)), edge("TRACE", "req:R", code(40)),
  ];
  for (let i = 0; i + 1 < size; i += 1) edges.push(edge("CALLS", code(i), code(i + 1)));
  for (let i = 0; i + 7 < size; i += 7) edges.push(edge("IMPORTS", code(i), code(i + 7)));
  return { schema_version: "graph-view-v1", status: "incomplete", snapshot: { repo: "o/r", base_sha: null, head_sha: null }, nodes, edges, limitations: ["Static edges do not prove execution."] };
}

describe("graph helpers", () => {
  it("lays out columns by kind in API order and keeps API node order", () => {
    const at = layout(base.nodes);
    const kinds = [...new Set(base.nodes.map((n) => n.kind))];
    for (const node of base.nodes) expect(at.get(node.id)!.x).toBe(20 + kinds.indexOf(node.kind) * 250);
    const sameKind = base.nodes.filter((n) => n.kind === base.nodes[0].kind);
    if (sameKind.length > 1) expect(at.get(sameKind[1].id)!.y).toBeGreaterThan(at.get(sameKind[0].id)!.y);
    expect(layout(base.nodes)).toEqual(at); // deterministic
  });

  it("never draws an edge whose end is not a node", () => {
    expect(drawableEdges(mixed)).toEqual({ drawn: mixed.edges.filter((e) => e.id !== "e-missing"), missing: 1 });
    const index = indexGraph(mixed);
    expect(index.drawn).toEqual(drawableEdges(mixed).drawn);
    expect(index.missing).toBe(1);
  });

  it("styles confidence as solid, dashed or dotted", () => {
    expect(edgeStyle({ ...base.edges[0], confident: true })).toBe("solid");
    expect(edgeStyle({ ...base.edges[0], confident: false })).toBe("dashed");
    expect(edgeStyle({ ...base.edges[0], confident: null })).toBe("dotted");
  });

  it("indexes adjacency by node id", () => {
    const g = bigGraph(100);
    const index = indexGraph(g);
    expect(index.byId.size).toBe(g.nodes.length);
    expect(index.outgoing.get("change:x")!.map((e) => e.kind)).toEqual(["CHANGES", "CHANGES", "CHANGES"]);
    expect(index.incoming.get("code:m0.f10")!.map((e) => e.kind).sort()).toEqual(["CALLS", "CHANGES", "TRACE"]);
  });

  it("focuses on the change, changed code, requirement, criteria, trace links and one hop of calls", () => {
    const index = indexGraph(bigGraph(100));
    const focus = focusNodes(index);
    const expected = ["change:x", "req:R", "crit:R:1", "crit:R:2", "code:m0.f40", // trace target
      ...[10, 20, 30].flatMap((i) => [i - 1, i, i + 1]).map((i) => `code:m0.f${i}`)]; // changed + callers + callees
    expect([...focus].sort()).toEqual([...new Set(expected)].sort());
    expect(focus.has("code:m0.f17")).toBe(false); // an IMPORTS neighbour is not in focus
  });

  it("lists one hop of CALLS and IMPORTS in both directions", () => {
    const index = indexGraph(bigGraph(100));
    expect(codeNeighbours(index, "code:m0.f14").sort()).toEqual(["code:m0.f13", "code:m0.f15", "code:m0.f21", "code:m0.f7"].sort());
    expect(codeNeighbours(index, "req:R")).toEqual([]);
  });

  it("searches ids, entities and files, in API order, from 2 characters", () => {
    const g = bigGraph(200);
    expect(searchNodes(g, "f")).toEqual({ found: [], total: 0 });
    const result = searchNodes(g, "M3.F15");
    expect(result.found.map((n) => n.id)).toEqual(["code:m3.f150", "code:m3.f151", "code:m3.f152", "code:m3.f153", "code:m3.f154", "code:m3.f155", "code:m3.f156", "code:m3.f157", "code:m3.f158", "code:m3.f159"]);
    expect(searchNodes(g, "pkg/m1.py").total).toBe(50);
    expect(searchNodes(g, "pkg/").found).toHaveLength(20);
  });
});

describe("Graph tab", () => {
  it("starts in the focus view and draws every API node and edge after Show all", async () => {
    await open(json(base));
    const index = indexGraph(base);
    const focus = focusNodes(index);
    await within(main()).findByRole("group", { name: /^Graph:/ });
    expect(nodeButtons()).toHaveLength(focus.size);
    expect(within(main()).getByText(new RegExp(`^Showing ${focus.size} of ${base.nodes.length} nodes`))).toBeInTheDocument();
    showAll();
    expect(within(main()).getByRole("group", { name: `Graph: ${base.nodes.length} nodes and ${base.edges.length} edges shown` })).toBeInTheDocument();
    expect(nodeButtons()).toHaveLength(base.nodes.length);
    expect(main().querySelectorAll("path.gedge")).toHaveLength(base.edges.length);
    expect(within(main()).getByText(base.status)).toHaveClass("tag");
    for (const limitation of base.limitations) expect(within(main()).getByText(limitation)).toBeInTheDocument();
    expect(main().textContent).not.toMatch(/call site|source code/i);
  });

  it("selects a node by keyboard and shows its facts and edges", async () => {
    await open(json(base));
    await within(main()).findByRole("group", { name: /^Graph:/ });
    showAll();
    const code = base.nodes.find((n) => n.file && base.edges.some((e) => e.dst === n.id))!;
    const target = nodeButtons().find((g) => g.getAttribute("aria-label") === `${code.kind}: ${nodeLabel(code)}`)!;
    expect(target).toHaveAttribute("tabindex", "0");
    fireEvent.keyDown(target, { key: "Enter" });
    expect(target).toHaveAttribute("aria-pressed", "true");
    const panel = within(main()).getByRole("region", { name: "Selected node" });
    expect(within(panel).getByText(code.id)).toBeInTheDocument();
    expect(within(panel).getByRole("rowheader", { name: "File and lines" }).nextElementSibling).toHaveTextContent(`${code.file}:${code.start_line}`);
    const incoming = base.edges.filter((e) => e.dst === code.id);
    expect(within(panel).getByRole("heading", { name: `Incoming edges (${incoming.length})` })).toBeInTheDocument();
    const otherEnd = within(panel).getAllByRole("button").find((b) => b.classList.contains("linkbtn"))!;
    fireEvent.click(otherEnd);
    expect(within(panel).queryByText(code.id)).toBeNull();
    fireEvent.keyDown(target, { key: " " });
    expect(target).toHaveAttribute("aria-pressed", "true");
  });

  it("filters by node kind and edge kind", async () => {
    await open(json(base));
    await within(main()).findByRole("group", { name: /^Graph:/ });
    showAll();
    const kind = base.nodes[0].kind;
    fireEvent.click(within(main()).getByRole("group", { name: "Node kinds" }).querySelector(`input`) as HTMLInputElement);
    expect(nodeButtons()).toHaveLength(base.nodes.filter((n) => n.kind !== kind).length);
    fireEvent.click(within(main()).getByRole("group", { name: "Node kinds" }).querySelector(`input`) as HTMLInputElement);
    const edgeKind = base.edges[0].kind;
    const edgeBox = within(within(main()).getByRole("group", { name: "Edge kinds" })).getByRole("checkbox", { name: new RegExp(`^${edgeKind}`) });
    fireEvent.click(edgeBox);
    expect(main().querySelectorAll("path.gedge")).toHaveLength(base.edges.filter((e) => e.kind !== edgeKind).length);
  });

  it("dashes uncertain edges, dots unrecorded ones and leaves out edges to missing nodes", async () => {
    await open(json(mixed));
    await within(main()).findByRole("group", { name: /^Graph:/ });
    showAll();
    expect(main().querySelectorAll("path.gedge.dashed")).toHaveLength(1);
    expect(main().querySelectorAll("path.gedge.dotted")).toHaveLength(1);
    expect(main().querySelectorAll("path.gedge")).toHaveLength(mixed.edges.length - 1);
    expect(within(main()).getByText("1 edge names a node that is not in this graph, so it is not drawn.")).toBeInTheDocument();
  });

  it("offers node and edge tables for keyboard and screen-reader use", async () => {
    await open(json(base));
    await within(main()).findByRole("group", { name: /^Graph:/ });
    const nodeTable = within(main()).getByText(`Node table (${base.nodes.length})`).closest("details") as HTMLElement;
    const buttons = within(nodeTable).getAllByRole("button");
    expect(buttons).toHaveLength(base.nodes.length);
    fireEvent.click(buttons[0]);
    expect(buttons[0]).toHaveAttribute("aria-pressed", "true");
    expect(within(main()).getByText(`Edge table (${base.edges.length})`)).toBeInTheDocument();
  });

  it("zooms in, out and back to fit", async () => {
    await open(json(base));
    await within(main()).findByRole("group", { name: /^Graph:/ });
    fireEvent.click(within(main()).getByRole("button", { name: "Zoom in" }));
    expect(within(main()).getByText("125% · scroll to pan")).toBeInTheDocument();
    fireEvent.click(within(main()).getByRole("button", { name: "Zoom out" }));
    fireEvent.click(within(main()).getByRole("button", { name: "Zoom out" }));
    expect(within(main()).getByText("75% · scroll to pan")).toBeInTheDocument();
    fireEvent.click(within(main()).getByRole("button", { name: "Fit" }));
    expect(within(main()).getByText("100% · scroll to pan")).toBeInTheDocument();
  });

  it("shows a clear no-graph state for an unavailable or empty graph, with its limitations", async () => {
    await open(json({ ...base, status: "unavailable", nodes: [], edges: [], limitations: ["This bundle was collected without a graph."] }));
    expect(await within(main()).findByRole("heading", { name: "No graph for this case" })).toBeInTheDocument();
    expect(within(main()).getByText("This bundle was collected without a graph.")).toBeInTheDocument();
    expect(within(main()).getByText("unavailable")).toHaveClass("tag");
    expect(main().querySelector("svg.graphsvg")).toBeNull();
  });

  it("shows loading and the API's error as sent", async () => {
    await open("pending");
    expect(within(main()).getByText("Loading the graph…")).toBeInTheDocument();
    document.body.innerHTML = "";
    await open(json({ error: { code: "case_not_found", message: "no case 'x'", details: {} } }, 404));
    expect((await within(main()).findAllByText("no case 'x'")).length).toBeGreaterThan(0);
  });
});

describe("Graph tab on a large graph", () => {
  const big = bigGraph(10_000);
  const focusSize = focusNodes(indexGraph(big)).size;

  it("renders only the focus view of 10,000 nodes, quickly, with counts", async () => {
    const started = performance.now();
    await open(json(big));
    await within(main()).findByRole("group", { name: /^Graph:/ });
    const elapsed = performance.now() - started;
    expect(nodeButtons()).toHaveLength(focusSize);
    expect(within(main()).getByText(new RegExp(`^Showing ${focusSize} of ${big.nodes.length} nodes`))).toBeInTheDocument();
    expect(within(main()).queryByRole("button", { name: "Show all nodes" })).toBeNull();
    expect(within(main()).getByText(`The whole graph is drawn only below ${FULL_DRAW_LIMIT} nodes.`)).toBeInTheDocument();
    expect(elapsed).toBeLessThan(3000);
  });

  it("adds a searched node to the view and selects it", async () => {
    await open(json(big));
    await within(main()).findByRole("group", { name: /^Graph:/ });
    fireEvent.change(within(main()).getByRole("searchbox", { name: /Search all 10004 nodes/ }), { target: { value: "m150.f7503" } });
    const results = within(main()).getByRole("list", { name: "Search results" });
    fireEvent.click(within(results).getByRole("button", { name: "m150.f7503" }));
    expect(drawnIds()).toContain("function: m150.f7503"); // 7503 % 3 === 0
    const panel = within(main()).getByRole("region", { name: "Selected node" });
    expect(within(panel).getByText("code:m150.f7503")).toBeInTheDocument();
    expect(nodeButtons()).toHaveLength(focusSize + 1);
  });

  it("shows a node's neighbours and hides a node", async () => {
    await open(json(big));
    await within(main()).findByRole("group", { name: /^Graph:/ });
    const target = nodeButtons().find((g) => g.getAttribute("aria-label")?.endsWith("m0.f21"))!;
    fireEvent.keyDown(target, { key: "Enter" });
    const panel = within(main()).getByRole("region", { name: "Selected node" });
    fireEvent.click(within(panel).getByRole("button", { name: /^Show neighbours \(\d+\)$/ }));
    expect(drawnIds()).toContain("method: m0.f22"); // CALLS callee, not in focus before
    expect(drawnIds()).toContain("method: m0.f14"); // IMPORTS f14 -> f21
    expect(drawnIds()).toContain("method: m0.f28"); // IMPORTS f21 -> f28
    fireEvent.click(within(panel).getByRole("button", { name: "Hide" }));
    expect(drawnIds()).not.toContain("function: m0.f21");
    expect(within(main()).getByRole("region", { name: "Selected node" })).toHaveTextContent("Select a node");
    fireEvent.click(within(main()).getByRole("button", { name: "Reset view" }));
    expect(nodeButtons()).toHaveLength(focusSize);
  });

  it("paginates the node and edge tables with kind filter and search", async () => {
    await open(json(big));
    await within(main()).findByRole("group", { name: /^Graph:/ });
    const nodeTable = within(main()).getByText(`Node table (${big.nodes.length})`).closest("details") as HTMLElement;
    expect(within(nodeTable).getAllByRole("row")).toHaveLength(PAGE_SIZE + 1);
    expect(within(nodeTable).getByText(`Page 1 of ${Math.ceil(big.nodes.length / PAGE_SIZE)}`)).toBeInTheDocument();
    fireEvent.click(within(nodeTable).getByRole("button", { name: "Next" }));
    expect(within(nodeTable).getByText(`Page 2 of ${Math.ceil(big.nodes.length / PAGE_SIZE)}`)).toBeInTheDocument();
    fireEvent.change(within(nodeTable).getByRole("combobox", { name: "Node table kind" }), { target: { value: "requirement" } });
    expect(within(nodeTable).getAllByRole("row")).toHaveLength(2);
    fireEvent.change(within(nodeTable).getByRole("combobox", { name: "Node table kind" }), { target: { value: "" } });
    fireEvent.change(within(nodeTable).getByRole("searchbox", { name: "Search the node table" }), { target: { value: "pkg/m7.py" } });
    expect(within(nodeTable).getByText("50 rows")).toBeInTheDocument();
    fireEvent.click(within(nodeTable).getAllByRole("button", { name: /^m7\./ })[0]);
    expect(drawnIds()).toContain(`${big.nodes.find((n) => n.file === "pkg/m7.py")!.kind}: m7.f350`);
    const edgeTable = within(main()).getByText(`Edge table (${big.edges.length})`).closest("details") as HTMLElement;
    fireEvent.change(within(edgeTable).getByRole("combobox", { name: "Edge table kind" }), { target: { value: "TRACE" } });
    expect(within(edgeTable).getAllByRole("row")).toHaveLength(3);
  });
});
