import type { Graph } from "./types";

// Moved unchanged from src/main.tsx.
export function GraphVisualization({ graph }: { graph: Graph }) {
  const nodes = graph.nodes.slice(0, 20);
  const positions = new Map(nodes.map((node, index) => {
    const angle = 2 * Math.PI * index / Math.max(nodes.length, 1) - Math.PI / 2;
    return [node.id, { x: 300 + 230 * Math.cos(angle), y: 240 + 190 * Math.sin(angle) }] as const;
  }));
  const edges = graph.edges.filter((edge) => positions.has(edge.src) && positions.has(edge.dst)).slice(0, 60);
  if (!nodes.length) return <p>No graph nodes are available to display.</p>;
  return <div className="graph-visualization">
    <p>Showing {nodes.length} of {graph.nodes.length} nodes and {edges.length} of {graph.edges.length} edges. Dashed lines indicate uncertain resolution, dotted lines have no recorded confidence, and arrowheads show direction.</p>
    <svg viewBox="0 0 600 480" role="img" aria-label="Recorded evidence graph; the edge list below gives the full details shown">
      <defs><marker id="graph-arrow" markerWidth="8" markerHeight="8" refX="18" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 Z" /></marker></defs>
      {edges.map((edge) => {
        const from = positions.get(edge.src)!; const to = positions.get(edge.dst)!;
        return <line key={edge.id} x1={from.x} y1={from.y} x2={to.x} y2={to.y} className={edge.confident === false ? "graph-edge uncertain" : edge.confident === null ? "graph-edge unknown" : "graph-edge"} markerEnd="url(#graph-arrow)"><title>{`${edge.kind}: ${edge.src} to ${edge.dst}`}</title></line>;
      })}
      {nodes.map((node, index) => {
        const point = positions.get(node.id)!;
        return <g key={node.id}><circle cx={point.x} cy={point.y} r="12"><title>{`${node.kind}: ${node.entity_id || node.id}`}</title></circle><text x={point.x} y={point.y + 4} textAnchor="middle">{index + 1}</text></g>;
      })}
    </svg>
    <ol className="graph-legend">{nodes.map((node) => <li key={node.id}>{node.kind}: {node.entity_id || node.id}</li>)}</ol>
  </div>;
}
