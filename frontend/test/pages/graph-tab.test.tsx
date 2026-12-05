import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { GraphView } from "../../src/api/types";
import { drawableEdges, edgeStyle, layout, nodeLabel } from "../../src/pages/case/GraphTab";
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
  });

  it("styles confidence as solid, dashed or dotted", () => {
    expect(edgeStyle({ ...base.edges[0], confident: true })).toBe("solid");
    expect(edgeStyle({ ...base.edges[0], confident: false })).toBe("dashed");
    expect(edgeStyle({ ...base.edges[0], confident: null })).toBe("dotted");
  });
});

describe("Graph tab", () => {
  it("draws every API node and edge, with status and limitations always visible", async () => {
    await open(json(base));
    await within(main()).findByRole("group", { name: `Graph: ${base.nodes.length} nodes and ${base.edges.length} edges shown` });
    expect(nodeButtons()).toHaveLength(base.nodes.length);
    expect(main().querySelectorAll("path.gedge")).toHaveLength(base.edges.length);
    expect(within(main()).getByText(base.status)).toHaveClass("tag");
    for (const limitation of base.limitations) expect(within(main()).getByText(limitation)).toBeInTheDocument();
    expect(main().textContent).not.toMatch(/call site|source code/i);
  });

  it("selects a node by keyboard and shows its facts and edges", async () => {
    await open(json(base));
    await within(main()).findByRole("group", { name: /^Graph:/ });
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
    const otherEnd = within(panel).getAllByRole("button")[0];
    fireEvent.click(otherEnd);
    expect(within(panel).queryByText(code.id)).toBeNull();
  });

  it("filters by node kind and edge kind", async () => {
    await open(json(base));
    await within(main()).findByRole("group", { name: /^Graph:/ });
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
