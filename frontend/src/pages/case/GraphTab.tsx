import { useMemo, useState, type KeyboardEvent } from "react";
import { getGraph } from "../../api/endpoints";
import type { GraphView } from "../../api/types";
import { useCase } from "../../app/caseContext";
import { useResource } from "../../hooks/useResource";
import { EmptyState } from "../../ui/EmptyState";
import { ErrorNote } from "../../ui/ErrorNote";
import { Tag } from "../../ui/Tag";

type Node = GraphView["nodes"][number];
type Edge = GraphView["edges"][number];

const COL_W = 250, NODE_W = 210, NODE_H = 34, ROW_H = 46, PAD = 20;

/** Distinct values in the API's order of first appearance. */
const distinct = (values: string[]) => [...new Set(values)];

export const nodeLabel = (node: Node) => node.entity_id ?? node.id;
const short = (text: string, max = 30) => (text.length > max ? `${text.slice(0, max - 1)}…` : text);

/** "solid" when the API marks an edge confident, "dashed" when not, "dotted" when not recorded. */
export const edgeStyle = (edge: Edge) => (edge.confident === true ? "solid" : edge.confident === false ? "dashed" : "dotted");

/**
 * Deterministic layout: one column per node kind (API order of first appearance), nodes in API
 * order. Only positions are computed here; nodes and edges are exactly the API's.
 */
export function layout(nodes: Node[]): Map<string, { x: number; y: number }> {
  const kinds = distinct(nodes.map((n) => n.kind));
  const rows = new Map<string, number>();
  const at = new Map<string, { x: number; y: number }>();
  for (const node of nodes) {
    const col = kinds.indexOf(node.kind);
    const row = rows.get(node.kind) ?? 0;
    rows.set(node.kind, row + 1);
    at.set(node.id, { x: PAD + col * COL_W, y: PAD + 24 + row * ROW_H });
  }
  return at;
}

/** Edges whose two ends are both nodes of this graph; the others are never drawn. */
export function drawableEdges(graph: GraphView): { drawn: Edge[]; missing: number } {
  const ids = new Set(graph.nodes.map((n) => n.id));
  const drawn = graph.edges.filter((e) => ids.has(e.src) && ids.has(e.dst));
  return { drawn, missing: graph.edges.length - drawn.length };
}

function KindFilter({ label, counts, hidden, toggle }: { label: string; counts: [string, number][]; hidden: Set<string>; toggle: (kind: string) => void }) {
  return <fieldset className="filters" style={{ border: 0, padding: 0, margin: 0 }}>
    <legend className="meta" style={{ float: "left", marginRight: 8 }}>{label}</legend>
    {counts.map(([kind, count]) => <label key={kind} className="fchip"><input type="checkbox" checked={!hidden.has(kind)} onChange={() => toggle(kind)} /> {kind} <span className="n">{count}</span></label>)}
  </fieldset>;
}

function NodePanel({ graph, node, select }: { graph: GraphView; node: Node | null; select: (id: string) => void }) {
  if (!node) return <section className="card" aria-labelledby="node-h"><h2 id="node-h" style={{ fontSize: 15 }}>Selected node</h2><p className="meta">Select a node in the graph or in the node table.</p></section>;
  const byId = new Map(graph.nodes.map((n) => [n.id, n]));
  const incoming = graph.edges.filter((e) => e.dst === node.id && byId.has(e.src));
  const outgoing = graph.edges.filter((e) => e.src === node.id && byId.has(e.dst));
  const location = node.file ? `${node.file}${node.start_line ? `:${node.start_line}${node.end_line ? `–${node.end_line}` : ""}` : ""}` : null;
  const edgeList = (edges: Edge[], end: "src" | "dst") => edges.length === 0 ? <p className="meta">none</p> : <ul style={{ margin: 0, paddingLeft: 18 }}>
    {edges.map((e) => <li key={e.id}><span className="mono">{e.kind}</span> {end === "src" ? "from" : "to"}{" "}
      <button type="button" className="linkbtn mono" onClick={() => select(e[end])}>{nodeLabel(byId.get(e[end]) as Node)}</button>
      {" · "}{edgeStyle(e) === "solid" ? "confident" : edgeStyle(e) === "dashed" ? "uncertain" : "confidence not recorded"}
      {e.resolution_status && ` · ${e.resolution_status}`}
      {e.evidence_refs.length > 0 && <div className="meta mono">{e.evidence_refs.join(", ")}</div>}</li>)}
  </ul>;
  return <section className="card" aria-labelledby="node-h" aria-live="polite">
    <div className="between"><h2 id="node-h" style={{ fontSize: 15 }}>Selected node</h2><Tag>{node.kind}</Tag></div>
    <div className="tablebox"><table className="facts"><tbody>
      <tr><th scope="row">Id</th><td className="mono">{node.id}</td></tr>
      <tr><th scope="row">Entity</th><td className="mono">{node.entity_id ?? <span className="missing">none</span>}</td></tr>
      <tr><th scope="row">File and lines</th><td className="mono">{location ?? <span className="missing">not recorded</span>}</td></tr>
      <tr><th scope="row">Revision</th><td className="mono">{node.revision ?? <span className="missing">not recorded</span>}</td></tr>
    </tbody></table></div>
    <h3 style={{ marginTop: 10 }}>Incoming edges ({incoming.length})</h3>{edgeList(incoming, "src")}
    <h3 style={{ marginTop: 10 }}>Outgoing edges ({outgoing.length})</h3>{edgeList(outgoing, "dst")}
  </section>;
}

function GraphCanvas({ graph, nodes, edges, selected, select }: { graph: GraphView; nodes: Node[]; edges: Edge[]; selected: string | null; select: (id: string) => void }) {
  const [scale, setScale] = useState(1);
  const at = useMemo(() => layout(nodes), [nodes]);
  const kinds = distinct(nodes.map((n) => n.kind));
  const rows = Math.max(1, ...kinds.map((k) => nodes.filter((n) => n.kind === k).length));
  const width = PAD * 2 + Math.max(1, kinds.length) * COL_W, height = PAD * 2 + 24 + rows * ROW_H;
  const onKey = (event: KeyboardEvent, id: string) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(id); } };
  return <div>
    <div className="row" role="group" aria-label="Zoom" style={{ marginBottom: 8 }}>
      <button type="button" className="btn ghost" onClick={() => setScale((s) => Math.min(2, +(s + 0.25).toFixed(2)))} aria-label="Zoom in">+</button>
      <button type="button" className="btn ghost" onClick={() => setScale((s) => Math.max(0.5, +(s - 0.25).toFixed(2)))} aria-label="Zoom out">−</button>
      <button type="button" className="btn ghost" onClick={() => setScale(1)}>Fit</button>
      <span className="meta">{Math.round(scale * 100)}% · scroll to pan</span>
    </div>
    <div className="canvas" style={{ overflow: "auto", maxHeight: 560 }}>
      <svg className="graphsvg" width={width * scale} height={height * scale} viewBox={`0 0 ${width} ${height}`} role="group" aria-label={`Graph: ${nodes.length} nodes and ${edges.length} edges shown`}>
        <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 10 5 0 10z" /></marker></defs>
        {kinds.map((kind, i) => <text key={kind} className="colhead" x={PAD + i * COL_W} y={PAD + 8}>{kind.toUpperCase()}</text>)}
        {edges.map((e) => {
          const a = at.get(e.src), b = at.get(e.dst);
          if (!a || !b) return null;
          const x1 = a.x + NODE_W, y1 = a.y + NODE_H / 2, x2 = b.x, y2 = b.y + NODE_H / 2;
          const d = x2 > x1 ? `M${x1} ${y1} C ${x1 + 40} ${y1}, ${x2 - 40} ${y2}, ${x2} ${y2}` : `M${a.x + NODE_W / 2} ${a.y + NODE_H} C ${a.x + NODE_W / 2} ${a.y + NODE_H + 30}, ${b.x + NODE_W / 2} ${b.y - 30}, ${b.x + NODE_W / 2} ${b.y}`;
          return <path key={e.id} className={`gedge ${edgeStyle(e)}${selected && (e.src === selected || e.dst === selected) ? " hot" : ""}`} d={d} markerEnd="url(#arrow)"><title>{`${e.kind}: ${e.src} → ${e.dst}`}</title></path>;
        })}
        {nodes.map((n) => {
          const p = at.get(n.id) as { x: number; y: number };
          return <g key={n.id} className={`gnode${selected === n.id ? " sel" : ""}`} tabIndex={0} role="button" aria-pressed={selected === n.id}
            aria-label={`${n.kind}: ${nodeLabel(n)}`} onClick={() => select(n.id)} onKeyDown={(event) => onKey(event, n.id)}>
            <rect x={p.x} y={p.y} width={NODE_W} height={NODE_H} rx={8} />
            <text x={p.x + 10} y={p.y + 21}>{short(nodeLabel(n))}</text>
            <title>{`${n.kind}: ${nodeLabel(n)}`}</title>
          </g>;
        })}
      </svg>
    </div>
    <p className="meta">Solid line: confident · dashed: uncertain · dotted: confidence not recorded. Arrows point from source to target.</p>
    <p className="sr-only">{graph.snapshot.repo}</p>
  </div>;
}

/** /app/cases/:hash/graph: GET .../graph (graph-view-v1) only. No source spans or call sites. */
export function GraphTab() {
  const { bundleHash } = useCase();
  const graph = useResource((signal) => getGraph(bundleHash, signal), bundleHash);
  const [hiddenNodes, setHiddenNodes] = useState<Set<string>>(new Set());
  const [hiddenEdges, setHiddenEdges] = useState<Set<string>>(new Set());
  const [selected, setSelected] = useState<string | null>(null);
  if (graph.state === "loading") return <p className="meta" role="status">Loading the graph…</p>;
  if (graph.state === "error") return <ErrorNote error={graph.error} />;
  const g = graph.data;
  const header = <div className="between">
    <span className="row"><Tag>{g.status}</Tag><Tag>{g.nodes.length} nodes</Tag><Tag>{g.edges.length} edges</Tag><span className="meta mono">{g.schema_version}</span></span>
    <span className="meta mono">{g.snapshot.repo}{g.snapshot.head_sha && ` @ ${g.snapshot.head_sha.slice(0, 7)}`}</span>
  </div>;
  const limitations = g.limitations.length > 0 && <section className="note" aria-labelledby="lim-h"><strong id="lim-h">Limitations</strong>
    <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{g.limitations.map((l) => <li key={l}>{l}</li>)}</ul></section>;

  if (g.status === "unavailable" || g.nodes.length === 0) {
    return <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>{header}
      <EmptyState title="No graph for this case">The bundle has no graph nodes to show{g.status === "unavailable" ? "; the graph is unavailable" : ""}.</EmptyState>
      {limitations}</div>;
  }

  const toggle = (set: Set<string>, update: (s: Set<string>) => void) => (kind: string) => {
    const next = new Set(set);
    if (next.has(kind)) next.delete(kind); else next.add(kind);
    update(next);
  };
  const { drawn, missing } = drawableEdges(g);
  const nodes = g.nodes.filter((n) => !hiddenNodes.has(n.kind));
  const visible = new Set(nodes.map((n) => n.id));
  const edges = drawn.filter((e) => !hiddenEdges.has(e.kind) && visible.has(e.src) && visible.has(e.dst));
  const nodeKinds = distinct(g.nodes.map((n) => n.kind)).map((k) => [k, g.nodes.filter((n) => n.kind === k).length] as [string, number]);
  const edgeKinds = distinct(drawn.map((e) => e.kind)).map((k) => [k, drawn.filter((e) => e.kind === k).length] as [string, number]);
  const byId = new Map(g.nodes.map((n) => [n.id, n]));
  const selectedNode = selected ? byId.get(selected) ?? null : null;

  return <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
    {header}
    {limitations}
    {missing > 0 && <p className="note">{missing} {missing === 1 ? "edge names a node" : "edges name nodes"} that {missing === 1 ? "is" : "are"} not in this graph, so {missing === 1 ? "it is" : "they are"} not drawn.</p>}
    <KindFilter label="Node kinds" counts={nodeKinds} hidden={hiddenNodes} toggle={toggle(hiddenNodes, setHiddenNodes)} />
    <KindFilter label="Edge kinds" counts={edgeKinds} hidden={hiddenEdges} toggle={toggle(hiddenEdges, setHiddenEdges)} />
    <div className="gwrap">
      <GraphCanvas graph={g} nodes={nodes} edges={edges} selected={selected} select={setSelected} />
      <NodePanel graph={g} node={selectedNode} select={setSelected} />
    </div>
    <details className="L2">
      <summary><strong className="grow">Node table ({nodes.length})</strong></summary>
      <div className="body tablebox"><table>
        <thead><tr><th scope="col">Kind</th><th scope="col">Node</th><th scope="col">File and lines</th></tr></thead>
        <tbody>{nodes.map((n) => <tr key={n.id}>
          <td>{n.kind}</td>
          <td><button type="button" className="linkbtn mono" aria-pressed={selected === n.id} onClick={() => setSelected(n.id)}>{nodeLabel(n)}</button></td>
          <td className="mono">{n.file ? `${n.file}${n.start_line ? `:${n.start_line}${n.end_line ? `–${n.end_line}` : ""}` : ""}` : "—"}</td>
        </tr>)}</tbody>
      </table></div>
    </details>
    <details className="L2">
      <summary><strong className="grow">Edge table ({edges.length})</strong></summary>
      <div className="body tablebox"><table>
        <thead><tr><th scope="col">Kind</th><th scope="col">From</th><th scope="col">To</th><th scope="col">Confidence</th><th scope="col">Resolution</th></tr></thead>
        <tbody>{edges.map((e) => <tr key={e.id}>
          <td className="mono">{e.kind}</td>
          <td className="mono">{nodeLabel(byId.get(e.src) as Node)}</td>
          <td className="mono">{nodeLabel(byId.get(e.dst) as Node)}</td>
          <td>{edgeStyle(e) === "solid" ? "confident" : edgeStyle(e) === "dashed" ? "uncertain" : "not recorded"}</td>
          <td>{e.resolution_status ?? "—"}</td>
        </tr>)}</tbody>
      </table></div>
    </details>
  </div>;
}
