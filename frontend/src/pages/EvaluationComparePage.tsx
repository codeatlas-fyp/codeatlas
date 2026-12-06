import { Link, useSearchParams } from "react-router";
import { compareEvaluations } from "../api/endpoints";
import type { EvaluationComparison, EvaluationJob } from "../api/types";
import { shortHash } from "../app/format";
import { PageHeader } from "../app/PageHeader";
import { useResource } from "../hooks/useResource";
import { ErrorNote } from "../ui/ErrorNote";
import { Tag } from "../ui/Tag";

/**
 * The newest earlier evaluation of the same repository and pull request that produced a bundle,
 * or null. Only evaluations with a bundle can be compared by GET /api/evaluations/compare.
 */
export function previousEvaluation(jobs: EvaluationJob[], job: EvaluationJob): EvaluationJob | null {
  if (!job.bundle_hash) return null;
  const earlier = jobs.filter((other) => other.id !== job.id && other.bundle_hash
    && other.repository === job.repository && other.pull_request_number === job.pull_request_number
    && Date.parse(other.created_at) < Date.parse(job.created_at));
  earlier.sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
  return earlier[0] ?? null;
}

export function compareEvaluationsHref(before: string, after: string): string {
  return `/evaluations/compare?before=${encodeURIComponent(before)}&after=${encodeURIComponent(after)}`;
}

/** A field value as text: nested objects as "key: value" pairs, null as "null", as returned. */
export function fieldText(value: unknown): string {
  if (value === null || value === undefined) return "null";
  if (typeof value === "object") return Object.entries(value as Record<string, unknown>).map(([k, v]) => `${k}: ${fieldText(v)}`).join(" · ");
  return String(value);
}

const resultText = (result: unknown) => {
  if (!result || typeof result !== "object") return "none";
  const r = result as Record<string, unknown>;
  return [r.outcome, r.severity].filter((v) => v !== undefined && v !== null).map(String).join(" · ");
};

function Comparison({ data }: { data: EvaluationComparison }) {
  const keys = [...new Set([...Object.keys(data.before), ...Object.keys(data.after)])];
  return <>
    <section className="card" aria-labelledby="cmp-gate-h">
      <h2 id="cmp-gate-h" style={{ fontSize: 17 }}>Comparability</h2>
      <p>{data.directly_comparable ? <Tag tone="pass">Directly comparable</Tag> : <Tag tone="review">Not directly comparable</Tag>}
        {" "}<span className="meta mono">directly_comparable: {String(data.directly_comparable)}</span></p>
      {data.limitations.length > 0 && <ul aria-label="Limitations" style={{ margin: 0, paddingLeft: 18 }}>{data.limitations.map((item) => <li key={item}>{item}</li>)}</ul>}
    </section>
    <section className="card" aria-labelledby="cmp-sides-h">
      <h2 id="cmp-sides-h" style={{ fontSize: 17 }}>Evaluations</h2>
      <div className="tablebox"><table className="sticky1">
        <thead><tr><th scope="col">Field</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
        <tbody>{keys.map((key) => <tr key={key}>
          <th scope="row" className="mono">{key}</th>
          <td className="mono">{fieldText(data.before[key])}</td>
          <td className="mono">{fieldText(data.after[key])}</td>
        </tr>)}</tbody>
      </table></div>
    </section>
    <section className="card" aria-labelledby="cmp-findings-h">
      <h2 id="cmp-findings-h" style={{ fontSize: 17 }}>Findings</h2>
      {data.findings.length === 0 ? <p className="meta">No findings returned.</p> : <div className="tablebox"><table className="sticky1">
        <thead><tr><th scope="col">Check</th><th scope="col">Change</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
        <tbody>{data.findings.map((f) => <tr key={f.case}>
          <th scope="row" className="mono">{f.case}</th>
          <td><Tag>{f.change}</Tag></td>
          <td className="mono">{resultText(f.before)}</td>
          <td className="mono">{resultText(f.after)}</td>
        </tr>)}</tbody>
      </table></div>}
      <p className="meta">{data.graph_note}</p>
      <p className="meta">{data.semantic_note}</p>
    </section>
  </>;
}

/** /app/evaluations/compare?before=<id>&after=<id>: GET /api/evaluations/compare, shown as returned. */
export function EvaluationComparePage() {
  const [params] = useSearchParams();
  const before = params.get("before") ?? "", after = params.get("after") ?? "";
  const comparison = useResource((signal) => compareEvaluations(before, after, signal), `${before}:${after}`);
  return <>
    <PageHeader crumbs={[{ label: "Evaluations", to: "/evaluations" }, { label: "Compare with previous run" }]} eyebrow="Compare evaluations"
      title="Compare with previous run"
      sub={<>Evaluation <span className="mono">{shortHash(before, 8)}</span> before, <span className="mono">{shortHash(after, 8)}</span> after, as GET /api/evaluations/compare returns them.</>} />
    {comparison.state === "loading" && <p className="meta" role="status">Comparing the evaluations…</p>}
    {comparison.state === "error" && <><ErrorNote error={comparison.error} /><p><Link to="/evaluations">All evaluations</Link></p></>}
    {comparison.state === "ready" && <Comparison data={comparison.data} />}
  </>;
}
