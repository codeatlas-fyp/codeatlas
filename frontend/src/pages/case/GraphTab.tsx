import { useMemo, useState, type KeyboardEvent, type ReactNode } from "react";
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
/** The whole graph is drawn only below this many nodes; larger graphs start (and stay) focused. */
export const FULL_DRAW_LIMIT = 300;
/** Rows per page in the node and edge tables, and rows listed per edge list in the side panel. */
export const PAGE_SIZE = 50;
const SEARCH_RESULTS = 20;

/**
 * Edge kinds of graph-view-v1 that the focus view follows. They name graph structure, not case
 * facts: the change CHANGES entities, a requirement HAS_CRITERION, TRACE links a requirement to
 * code, and CALLS / IMPORTS are the static code edges.
 */
export const EDGE = { changes: "CHANGES", hasCriterion: "HAS_CRITERION", trace: "TRACE", calls: "CALLS", imports: "IMPORTS" } as const;

/** Distinct values in the API's order of first appearance. */
const distinct = (values: string[]) => [...new Set(values)];

export const nodeLabel = (node: Node) => node.entity_id ?? node.id;
const short = (text: string, max = 30) => (text.length > max ? `${text.slice(0, max - 1)}…` : text);
const location = (n: Node) => (n.file ? `${n.file}${n.start_line ? `:${n.start_line}${n.end_line ? `–${n.end_line}` : ""}` : ""}` : null);

/** "solid" when the API marks an edge confident, "dashed" when not, "dotted" when not recorded. */
export const edgeStyle = (edge: Edge) => (edge.confident === true ? "solid" : edge.confident === false ? "dashed" : "dotted");
const confidence = (edge: Edge) => (edgeStyle(edge) === "solid" ? "confident" : edgeStyle(edge) === "dashed" ? "uncertain" : "not recorded");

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

export interface GraphIndex {
  byId: Map<string, Node>;
  /** Index of each node in the API's node list, to keep API order in every view. */
  order: Map<string, number>;
  drawn: Edge[];
  missing: number;
  outgoing: Map<string, Edge[]>;
  incoming: Map<string, Edge[]>;
}

/** Built once per graph response: node lookup and adjacency by node id. */
export function indexGraph(graph: GraphView): GraphIndex {
  const byId = new Map<string, Node>();
  const order = new Map<string, number>();
  graph.nodes.forEach((n, i) => { byId.set(n.id, n); order.set(n.id, i); });
  const outgoing = new Map<string, Edge[]>(), incoming = new Map<string, Edge[]>();
  const drawn: Edge[] = [];
  for (const e of graph.edges) {
    if (!byId.has(e.src) || !byId.has(e.dst)) continue;
    drawn.push(e);
    (outgoing.get(e.src) ?? outgoing.set(e.src, []).get(e.src)!).push(e);
    (incoming.get(e.dst) ?? incoming.set(e.dst, []).get(e.dst)!).push(e);
  }
  return { byId, order, drawn, missing: graph.edges.length - drawn.length, outgoing, incoming };
}

/**
 * The focus view: the change, every entity it CHANGES, requirement → criterion (HAS_CRITERION),
 * both ends of every TRACE edge, and one hop of CALLS callers and callees of the changed entities.
 */
export function focusNodes(index: GraphIndex): Set<string> {
  const ids = new Set<string>();
  const changed = new Set<string>();
  for (const e of index.drawn) {
    if (e.kind === EDGE.changes) { ids.add(e.src); ids.add(e.dst); changed.add(e.dst); }
    else if (e.kind === EDGE.hasCriterion || e.kind === EDGE.trace) { ids.add(e.src); ids.add(e.dst); }
  }
  for (const id of changed) {
    for (const e of index.outgoing.get(id) ?? []) if (e.kind === EDGE.calls) ids.add(e.dst);
    for (const e of index.incoming.get(id) ?? []) if (e.kind === EDGE.calls) ids.add(e.src);
  }
  return ids;
}

/** One hop of CALLS and IMPORTS around a node, in both directions. */
export function codeNeighbours(index: GraphIndex, id: string): string[] {
  const near = new Set<string>();
  for (const e of index.outgoing.get(id) ?? []) if (e.kind === EDGE.calls || e.kind === EDGE.imports) near.add(e.dst);
  for (const e of index.incoming.get(id) ?? []) if (e.kind === EDGE.calls || e.kind === EDGE.imports) near.add(e.src);
  near.delete(id);
  return [...near];
}

/** Nodes whose id, entity or file contains the query (case-insensitive), in API order. */
export function searchNodes(graph: GraphView, query: string, limit = SEARCH_RESULTS): { found: Node[]; total: number } {
  const q = query.trim().toLowerCase();
  if (q.length < 2) return { found: [], total: 0 };
  const found: Node[] = [];
  let total = 0;
  for (const n of graph.nodes) {
    if (n.id.toLowerCase().includes(q) || (n.entity_id ?? "").toLowerCase().includes(q) || (n.file ?? "").toLowerCase().includes(q)) {
      total += 1;
      if (found.length < limit) found.push(n);
    }
  }
  return { found, total };
}

function KindFilter({ label, counts, hidden, toggle }: { label: string; counts: [string, number][]; hidden: Set<string>; toggle: (kind: string) => void }) {
  return <fieldset className="filters" style={{ border: 0, padding: 0, margin: 0 }}>
    <legend className="meta" style={{ float: "left", marginRight: 8 }}>{label}</legend>
    {counts.map(([kind, count]) => <label key={kind} className="fchip"><input type="checkbox" checked={!hidden.has(kind)} onChange={() => toggle(kind)} /> {kind} <span className="n">{count}</span></label>)}
  </fieldset>;
}

function EdgeList({ edges, end, index, select }: { edges: Edge[]; end: "src" | "dst"; index: GraphIndex; select: (id: string) => void }) {
  if (edges.length === 0) return <p className="meta">none</p>;
  const shown = edges.slice(0, PAGE_SIZE);
  return <><ul style={{ margin: 0, paddingLeft: 18 }}>
    {shown.map((e) => <li key={e.id}><span className="mono">{e.kind}</span> {end === "src" ? "from" : "to"}{" "}
      <button type="button" className="linkbtn mono" onClick={() => select(e[end])}>{nodeLabel(index.byId.get(e[end]) as Node)}</button>
      {" · "}{edgeStyle(e) === "solid" ? "confident" : edgeStyle(e) === "dashed" ? "uncertain" : "confidence not recorded"}
      {e.resolution_status && ` · ${e.resolution_status}`}
      {e.evidence_refs.length > 0 && <div className="meta mono">{e.evidence_refs.join(", ")}</div>}</li>)}
  </ul>{edges.length > shown.length && <p className="meta">and {edges.length - shown.length} more (see the edge table)</p>}</>;
}

function NodePanel({ index, node, shown, select, showNeighbours, hide }: {
  index: GraphIndex; node: Node | null; shown: boolean; select: (id: string) => void; showNeighbours: (id: string) => void; hide: (id: string) => void;
}) {
  if (!node) return <section className="card" aria-labelledby="node-h"><h2 id="node-h" style={{ fontSize: 15 }}>Selected node</h2><p className="meta">Select a node in the graph, the search results or the node table.</p></section>;
  const incoming = index.incoming.get(node.id) ?? [];
  const outgoing = index.outgoing.get(node.id) ?? [];
  const near = codeNeighbours(index, node.id).length;
  return <section className="card" aria-labelledby="node-h" aria-live="polite">
    <div className="between"><h2 id="node-h" style={{ fontSize: 15 }}>Selected node</h2><Tag>{node.kind}</Tag></div>
    <div className="tablebox"><table className="facts"><tbody>
      <tr><th scope="row">Id</th><td className="mono wrapid">{node.id}</td></tr>
      <tr><th scope="row">Entity</th><td className="mono wrapid">{node.entity_id ?? <span className="missing">none</span>}</td></tr>
      <tr><th scope="row">File and lines</th><td className="mono wrapid">{location(node) ?? <span className="missing">not recorded</span>}</td></tr>
      <tr><th scope="row">Revision</th><td className="mono">{node.revision ?? <span className="missing">not recorded</span>}</td></tr>
    </tbody></table></div>
    <div className="row" style={{ marginTop: 8 }}>
      <button type="button" className="btn ghost" disabled={near === 0} onClick={() => showNeighbours(node.id)}>Show neighbours ({near})</button>
      <button type="button" className="btn ghost" disabled={!shown} onClick={() => hide(node.id)}>Hide</button>
      {!shown && <span className="meta">Not in the drawing</span>}
    </div>
    <h3 style={{ marginTop: 10 }}>Incoming edges ({incoming.length})</h3><EdgeList edges={incoming} end="src" index={index} select={select} />
    <h3 style={{ marginTop: 10 }}>Outgoing edges ({outgoing.length})</h3><EdgeList edges={outgoing} end="dst" index={index} select={select} />
  </section>;
}

function GraphCanvas({ nodes, edges, selected, select, caption }: { nodes: Node[]; edges: Edge[]; selected: string | null; select: (id: string) => void; caption: string }) {
  const [scale, setScale] = useState(1);
  const at = useMemo(() => layout(nodes), [nodes]);
  const kinds = distinct(nodes.map((n) => n.kind));
  const perKind = new Map<string, number>();
  for (const n of nodes) perKind.set(n.kind, (perKind.get(n.kind) ?? 0) + 1);
  const rows = Math.max(1, ...perKind.values());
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
      <svg className="graphsvg" width={width * scale} height={height * scale} viewBox={`0 0 ${width} ${height}`} role="group" aria-label={caption}>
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
  </div>;
}

function Search({ graph, pick }: { graph: GraphView; pick: (id: string) => void }) {
  const [query, setQuery] = useState("");
  const { found, total } = useMemo(() => searchNodes(graph, query), [graph, query]);
  return <div role="search" aria-label="Search all nodes">
    <label className="meta" htmlFor="graph-search">Search all {graph.nodes.length} nodes (id, entity or file)</label>
    <input id="graph-search" type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Type at least 2 characters" style={{ display: "block", width: "100%", maxWidth: 480 }} />
    {query.trim().length >= 2 && <div aria-live="polite">
      <p className="meta">{total === 0 ? "No node matches." : `${total} ${total === 1 ? "node matches" : "nodes match"}${total > found.length ? `; showing the first ${found.length}` : ""}.`}</p>
      {found.length > 0 && <ul aria-label="Search results" style={{ margin: 0, paddingLeft: 18 }}>
        {found.map((n) => <li key={n.id}><button type="button" className="linkbtn mono wrapid" onClick={() => { pick(n.id); setQuery(""); }}>{nodeLabel(n)}</button> <span className="meta">{n.kind}{location(n) ? ` · ${location(n)}` : ""}</span></li>)}
      </ul>}
    </div>}
  </div>;
}

function Pager({ page, pages, setPage, label }: { page: number; pages: number; setPage: (p: number) => void; label: string }) {
  if (pages <= 1) return null;
  return <div className="row" role="group" aria-label={`${label} pages`} style={{ marginTop: 6 }}>
    <button type="button" className="btn ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
    <span className="meta">Page {page + 1} of {pages}</span>
    <button type="button" className="btn ghost" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Next</button>
  </div>;
}

/** A paginated table with a kind filter and a text search; `match` decides what the search reads. */
function PagedTable<T>({ title, rows, kindOf, match, head, row, label }: {
  title: string; rows: T[]; kindOf: (r: T) => string; match: (r: T, q: string) => boolean; head: ReactNode; row: (r: T) => ReactNode; label: string;
}) {
  const [kind, setKind] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const kinds = useMemo(() => distinct(rows.map(kindOf)), [rows, kindOf]);
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return rows.filter((r) => (!kind || kindOf(r) === kind) && (!q || match(r, q)));
  }, [rows, kind, query, kindOf, match]);
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const current = Math.min(page, pages - 1);
  return <details className="L2">
    <summary><strong className="grow">{title} ({rows.length})</strong></summary>
    <div className="body">
      <div className="row" style={{ marginBottom: 6 }}>
        <label className="meta">Kind <select aria-label={`${label} kind`} value={kind} onChange={(e) => { setKind(e.target.value); setPage(0); }}>
          <option value="">All kinds</option>{kinds.map((k) => <option key={k} value={k}>{k}</option>)}
        </select></label>
        <label className="meta">Search <input type="search" aria-label={`Search the ${label.toLowerCase()}`} value={query} onChange={(e) => { setQuery(e.target.value); setPage(0); }} /></label>
        <span className="meta">{filtered.length} {filtered.length === 1 ? "row" : "rows"}</span>
      </div>
      <div className="tablebox"><table>
        <thead>{head}</thead>
        <tbody>{filtered.slice(current * PAGE_SIZE, (current + 1) * PAGE_SIZE).map(row)}</tbody>
      </table></div>
      <Pager page={current} pages={pages} setPage={setPage} label={label} />
    </div>
  </details>;
}

const toggled = (set: Set<string>, value: string) => {
  const next = new Set(set);
  if (next.has(value)) next.delete(value); else next.add(value);
  return next;
};

function GraphBody({ g }: { g: GraphView }) {
  const index = useMemo(() => indexGraph(g), [g]);
  const focus = useMemo(() => focusNodes(index), [index]);
  const canDrawAll = g.nodes.length < FULL_DRAW_LIMIT;
  const [all, setAll] = useState(false);
  const [added, setAdded] = useState<Set<string>>(new Set());
  const [removed, setRemoved] = useState<Set<string>>(new Set());
  const [hiddenNodes, setHiddenNodes] = useState<Set<string>>(new Set());
  const [hiddenEdges, setHiddenEdges] = useState<Set<string>>(new Set());
  const [selected, setSelected] = useState<string | null>(null);

  const inView = useMemo(() => {
    const ids = all && canDrawAll ? new Set(index.byId.keys()) : new Set([...focus, ...added]);
    for (const id of removed) ids.delete(id);
    return ids;
  }, [all, canDrawAll, index, focus, added, removed]);
  const nodes = useMemo(() => [...inView].sort((a, b) => (index.order.get(a)! - index.order.get(b)!)).map((id) => index.byId.get(id)!).filter((n) => !hiddenNodes.has(n.kind)), [inView, index, hiddenNodes]);
  const edges = useMemo(() => {
    const visible = new Set(nodes.map((n) => n.id));
    return index.drawn.filter((e) => !hiddenEdges.has(e.kind) && visible.has(e.src) && visible.has(e.dst));
  }, [nodes, index, hiddenEdges]);
  const nodeKinds = useMemo(() => distinct(g.nodes.map((n) => n.kind)).map((k) => [k, g.nodes.filter((n) => n.kind === k).length] as [string, number]), [g]);
  const edgeKinds = useMemo(() => distinct(index.drawn.map((e) => e.kind)).map((k) => [k, index.drawn.filter((e) => e.kind === k).length] as [string, number]), [index]);

  const pick = (id: string) => {
    setAdded((s) => new Set(s).add(id));
    setRemoved((s) => { const next = new Set(s); next.delete(id); return next; });
    setSelected(id);
  };
  const showNeighbours = (id: string) => {
    const near = codeNeighbours(index, id);
    setAdded((s) => new Set([...s, id, ...near]));
    setRemoved((s) => { const next = new Set(s); for (const n of [id, ...near]) next.delete(n); return next; });
  };
  const hide = (id: string) => {
    setRemoved((s) => new Set(s).add(id));
    if (selected === id) setSelected(null);
  };
  const reset = () => { setAdded(new Set()); setRemoved(new Set()); setAll(false); };
  const selectedNode = selected ? index.byId.get(selected) ?? null : null;
  const caption = `Graph: ${nodes.length} nodes and ${edges.length} edges shown`;
  const nodeMatch = useMemo(() => (n: Node, q: string) => n.id.toLowerCase().includes(q) || (n.entity_id ?? "").toLowerCase().includes(q) || (n.file ?? "").toLowerCase().includes(q), []);
  const edgeMatch = useMemo(() => (e: Edge, q: string) => e.src.toLowerCase().includes(q) || e.dst.toLowerCase().includes(q), []);

  return <>
    {index.missing > 0 && <p className="note">{index.missing} {index.missing === 1 ? "edge names a node" : "edges name nodes"} that {index.missing === 1 ? "is" : "are"} not in this graph, so {index.missing === 1 ? "it is" : "they are"} not drawn.</p>}
    <div className="between">
      <p className="meta" role="status" style={{ margin: 0 }}>Showing {nodes.length} of {g.nodes.length} nodes and {edges.length} of {index.drawn.length} edges · {all && canDrawAll ? "whole graph" : "focus: the change, its changed code, requirements, criteria, trace links and one hop of calls"}</p>
      <div className="row">
        {canDrawAll && <button type="button" className="btn ghost" aria-pressed={all} onClick={() => setAll((v) => !v)}>{all ? "Show focus" : "Show all nodes"}</button>}
        {!canDrawAll && <span className="meta">The whole graph is drawn only below {FULL_DRAW_LIMIT} nodes.</span>}
        <button type="button" className="btn ghost" onClick={reset} disabled={added.size === 0 && removed.size === 0 && !all}>Reset view</button>
      </div>
    </div>
    <Search graph={g} pick={pick} />
    <KindFilter label="Node kinds" counts={nodeKinds} hidden={hiddenNodes} toggle={(k) => setHiddenNodes((s) => toggled(s, k))} />
    <KindFilter label="Edge kinds" counts={edgeKinds} hidden={hiddenEdges} toggle={(k) => setHiddenEdges((s) => toggled(s, k))} />
    <div className="gwrap">
      {nodes.length > 0
        ? <GraphCanvas nodes={nodes} edges={edges} selected={selected} select={setSelected} caption={caption} />
        : <EmptyState title="Nothing drawn">No node of the focus view is shown. Search for a node, or reset the view.</EmptyState>}
      <NodePanel index={index} node={selectedNode} shown={selected !== null && inView.has(selected)} select={pick} showNeighbours={showNeighbours} hide={hide} />
    </div>
    <PagedTable<Node> title="Node table" label="Node table" rows={g.nodes} kindOf={nodeKindOf} match={nodeMatch}
      head={<tr><th scope="col">Kind</th><th scope="col">Node</th><th scope="col">File and lines</th></tr>}
      row={(n) => <tr key={n.id}>
        <td>{n.kind}</td>
        <td><button type="button" className="linkbtn mono wrapid" aria-pressed={selected === n.id} onClick={() => pick(n.id)}>{nodeLabel(n)}</button></td>
        <td className="mono wrapid">{location(n) ?? "—"}</td>
      </tr>} />
    <PagedTable<Edge> title="Edge table" label="Edge table" rows={index.drawn} kindOf={edgeKindOf} match={edgeMatch}
      head={<tr><th scope="col">Kind</th><th scope="col">From</th><th scope="col">To</th><th scope="col">Confidence</th><th scope="col">Resolution</th></tr>}
      row={(e) => <tr key={e.id}>
        <td className="mono">{e.kind}</td>
        <td className="mono wrapid">{nodeLabel(index.byId.get(e.src) as Node)}</td>
        <td className="mono wrapid">{nodeLabel(index.byId.get(e.dst) as Node)}</td>
        <td>{confidence(e)}</td>
        <td>{e.resolution_status ?? "—"}</td>
      </tr>} />
  </>;
}

const nodeKindOf = (n: Node) => n.kind;
const edgeKindOf = (e: Edge) => e.kind;

/** /app/cases/:hash/graph: GET .../graph (graph-view-v1) only. No source spans or call sites. */
export function GraphTab() {
  const { bundleHash } = useCase();
  const graph = useResource((signal) => getGraph(bundleHash, signal), bundleHash);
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
  return <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
    {header}
    {limitations}
    <GraphBody key={bundleHash} g={g} />
  </div>;
}
