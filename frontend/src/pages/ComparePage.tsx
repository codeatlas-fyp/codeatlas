import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { ApiError, errorMessage } from "../api/client";
import { compareEvaluations, getCaseView, getLinksView, getReplay, listJobs } from "../api/endpoints";
import type { CaseSummary, CaseView, EvaluationComparison, EvaluationJob, LinksView, ReplayOutcome } from "../api/types";
import { useCases } from "../app/cases";
import { OriginTag } from "../app/caseLabels";
import { formatUtc, shortHash } from "../app/format";
import { PageHeader } from "../app/PageHeader";
import { replayState } from "../app/replay";
import { useResource, type Resource } from "../hooks/useResource";
import { EmptyState } from "../ui/EmptyState";
import { ErrorNote } from "../ui/ErrorNote";
import { Stamp } from "../ui/Stamp";
import { Tag } from "../ui/Tag";

interface Side { view: CaseView; links: LinksView; replay: ReplayOutcome }

/** One compared value per side, as text (for the plain difference) and as what is shown. */
export interface Row { label: string; a: string; b: string; showA?: ReactNode; showB?: ReactNode }

const missing = "not in this case";

/** Rows of API values for two cases. Only equality of the two texts is checked; nothing is recomputed. */
export function compareRows(a: Side, b: Side): Row[] {
  const rule = (v: CaseView) => { const r = v.rules.find((x) => x.applied); return r ? `Rule ${r.index}: ${r.text}` : "not recorded"; };
  const rows: Row[] = [
    { label: "Verdict", a: a.view.verdict, b: b.view.verdict, showA: <Stamp label={a.view.verdict} />, showB: <Stamp label={b.view.verdict} /> },
    { label: "Origin", a: a.view.summary.origin_label, b: b.view.summary.origin_label, showA: <OriginTag summary={a.view.summary} />, showB: <OriginTag summary={b.view.summary} /> },
    { label: "Deciding rule", a: rule(a.view), b: rule(b.view) },
    { label: "Reason", a: a.view.reason, b: b.view.reason },
    { label: "Replay", a: replayState(a.replay).label, b: replayState(b.replay).label,
      showA: <Stamp label={replayState(a.replay).label} tone={replayState(a.replay).tone} />, showB: <Stamp label={replayState(b.replay).label} tone={replayState(b.replay).tone} /> },
    { label: "Requirements", a: a.view.summary.keys.join(", ") || "none", b: b.view.summary.keys.join(", ") || "none" },
    { label: "Pull request", a: `${a.view.change.repo} #${a.view.change.pr_number}`, b: `${b.view.change.repo} #${b.view.change.pr_number}` },
    { label: "Head → base", a: `${a.view.change.head_sha.slice(0, 7)} → ${a.view.change.base_sha.slice(0, 7)}`, b: `${b.view.change.head_sha.slice(0, 7)} → ${b.view.change.base_sha.slice(0, 7)}` },
    { label: "Evaluated", a: formatUtc(a.view.summary.evaluated_at) ?? "not recorded", b: formatUtc(b.view.summary.evaluated_at) ?? "not recorded" },
    { label: "Ruleset", a: a.view.ruleset_version, b: b.view.ruleset_version },
    { label: "Policy hash", a: a.view.policy_hash ?? "not recorded", b: b.view.policy_hash ?? "not recorded" },
    { label: "Identity map source", a: a.view.identity_map_source ?? "not recorded", b: b.view.identity_map_source ?? "not recorded" },
  ];
  const checkIds = [...new Set([...a.view.checks.map((c) => c.case), ...b.view.checks.map((c) => c.case)])];
  for (const id of checkIds) {
    const ca = a.view.checks.find((c) => c.case === id), cb = b.view.checks.find((c) => c.case === id);
    rows.push({ label: `${id} ${ca?.name ?? cb?.name ?? ""}`.trim(),
      a: ca ? `${ca.outcome_label} · ${ca.severity_label}` : missing, b: cb ? `${cb.outcome_label} · ${cb.severity_label}` : missing });
  }
  const states = [...new Set([...Object.keys(a.links.state_labels), ...Object.keys(b.links.state_labels)])];
  for (const state of states) {
    const label = a.links.state_labels[state] ?? b.links.state_labels[state] ?? state;
    rows.push({ label: `Links: ${label}`, a: String(a.links.state_counts[state] ?? 0), b: String(b.links.state_counts[state] ?? 0) });
  }
  return rows;
}

/** The evaluation that produced a bundle: the first job in API order that carries its hash. */
export function evaluationFor(jobs: EvaluationJob[], bundleHash: string): string | null {
  return jobs.find((job) => job.bundle_hash === bundleHash)?.id ?? null;
}

type Gate =
  | { state: "checking" }
  | { state: "verified"; comparison: EvaluationComparison }
  | { state: "unverified"; reason: string; code?: string | null };

/**
 * Whether two cases are comparable, decided only by GET /api/evaluations/compare. Without an
 * evaluation id for both cases, or when the request fails, comparability is unverified and the
 * page never says the cases are compatible.
 */
function useGate(hashA: string, hashB: string): Gate {
  const jobs = useResource(listJobs, "compare-jobs");
  const ids = jobs.state === "ready" ? [evaluationFor(jobs.data, hashA), evaluationFor(jobs.data, hashB)] : [null, null];
  const both = ids[0] !== null && ids[1] !== null;
  const comparison = useResource((signal) => (both ? compareEvaluations(ids[0] as string, ids[1] as string, signal) : Promise.resolve(null)), `cmp:${ids[0]}:${ids[1]}`);
  if (jobs.state === "loading") return { state: "checking" };
  if (jobs.state === "error") return { state: "unverified", reason: `The evaluation history could not be loaded: ${errorMessage(jobs.error)}`, code: jobs.error instanceof ApiError ? jobs.error.code : null };
  if (!both) {
    const which = ids[0] === null && ids[1] === null ? "either case" : ids[0] === null ? "the first case" : "the second case";
    return { state: "unverified", reason: `No evaluation in the history produced ${which}, so there is nothing to compare its evaluation with. Stored cases without an evaluation record, such as frozen historical cases, are never checked.` };
  }
  if (comparison.state === "loading") return { state: "checking" };
  if (comparison.state === "error") return { state: "unverified", reason: errorMessage(comparison.error), code: comparison.error instanceof ApiError ? comparison.error.code : null };
  if (!comparison.data) return { state: "checking" };
  return { state: "verified", comparison: comparison.data };
}

function Compatibility({ hashA, hashB }: { hashA: string; hashB: string }) {
  const gate = useGate(hashA, hashB);
  return <section className="card" aria-labelledby="gate-h">
    <h2 id="gate-h" style={{ fontSize: 17 }}>Comparability</h2>
    {gate.state === "checking" && <p className="meta" role="status">Checking comparability…</p>}
    {gate.state === "unverified" && <div role="status">
      <p><Tag tone="unknown">Comparability cannot be verified</Tag></p>
      <p className="meta">{gate.reason}{gate.code ? <> <span className="mono">({gate.code})</span></> : null}</p>
      <p className="meta">The side-by-side values below are shown for reading only; they do not show that the two cases can be compared.</p>
    </div>}
    {gate.state === "verified" && <div role="status">
      <p>{gate.comparison.directly_comparable
        ? <Tag tone="pass">Directly comparable</Tag>
        : <Tag tone="review">Not directly comparable</Tag>}
        {" "}<span className="meta mono">directly_comparable: {String(gate.comparison.directly_comparable)}</span></p>
      {gate.comparison.limitations.length > 0 && <ul aria-label="Limitations" style={{ margin: 0, paddingLeft: 18 }}>
        {gate.comparison.limitations.map((item) => <li key={item}>{item}</li>)}
      </ul>}
      <p className="meta">From GET /api/evaluations/compare, evaluations <span className="mono">{shortHash(gate.comparison.before.evaluation_id, 8)}</span> and <span className="mono">{shortHash(gate.comparison.after.evaluation_id, 8)}</span>.</p>
    </div>}
  </section>;
}

function useSide(hash: string): Resource<Side> | null {
  const view = useResource((s) => (hash ? getCaseView(hash, s) : Promise.resolve(null)), `v:${hash}`);
  const links = useResource((s) => (hash ? getLinksView(hash, s) : Promise.resolve(null)), `l:${hash}`);
  const replay = useResource((s) => (hash ? getReplay(hash, s) : Promise.resolve(null)), `r:${hash}`);
  if (!hash) return null;
  for (const r of [view, links, replay]) if (r.state === "error") return { state: "error", error: r.error };
  if (view.state !== "ready" || links.state !== "ready" || replay.state !== "ready" || !view.data || !links.data || !replay.data) return { state: "loading" };
  return { state: "ready", data: { view: view.data, links: links.data, replay: replay.data } };
}

const caseLabel = (c: CaseSummary) => `${c.keys.join(", ") || "no key"} · PR #${c.pr_number ?? "?"} · ${c.verdict} · ${formatUtc(c.evaluated_at) ?? ""} · ${shortHash(c.bundle_hash, 8)}`;

function Picker({ name, label, value, cases, onChange }: { name: string; label: string; value: string; cases: CaseSummary[]; onChange: (v: string) => void }) {
  return <label className="field" style={{ flex: 1 }}><span style={{ fontWeight: 700 }}>{label}</span>
    <select className="input" name={name} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">Select a case</option>
      {cases.map((c) => <option key={c.bundle_hash} value={c.bundle_hash}>{caseLabel(c)}</option>)}
    </select></label>;
}

/** /app/compare?a=<hash>&b=<hash>: two stored cases side by side, API values only. */
export function ComparePage() {
  const [params, setParams] = useSearchParams();
  const a = params.get("a") ?? "", b = params.get("b") ?? "";
  const cases = useCases();
  const left = useSide(a), right = useSide(b);
  const set = (key: "a" | "b", value: string) => { const next = { a, b, [key]: value }; setParams(Object.fromEntries(Object.entries(next).filter(([, v]) => v)), { replace: true }); };
  const usable = cases.state === "ready" ? cases.data.filter((c) => !c.corrupt && c.verdict !== null) : [];
  return <>
    <PageHeader crumbs={[{ label: "Evaluations", to: "/evaluations" }, { label: "Compare" }]} eyebrow="Compare" title="Compare two cases"
      sub="Two stored cases side by side, as the API reports them. Rows whose values differ are marked; nothing is recomputed." />
    {cases.state === "loading" && <p className="meta" role="status">Loading cases…</p>}
    {cases.state === "error" && <ErrorNote error={cases.error} />}
    {cases.state === "ready" && <div className="card row" style={{ alignItems: "flex-end" }}>
      <Picker name="a" label="First case" value={a} cases={usable} onChange={(v) => set("a", v)} />
      <Picker name="b" label="Second case" value={b} cases={usable} onChange={(v) => set("b", v)} />
    </div>}
    {(!a || !b) && cases.state === "ready" && <EmptyState title="Pick two cases">Choose a case on each side, or select two finished evaluations in <Link to="/evaluations">Evaluations</Link>.</EmptyState>}
    {left?.state === "error" && <ErrorNote error={left.error} />}
    {right?.state === "error" && <ErrorNote error={right.error} />}
    {(left?.state === "loading" || right?.state === "loading") && <p className="meta" role="status">Loading both cases…</p>}
    {a && b && <Compatibility hashA={a} hashB={b} />}
    {left?.state === "ready" && right?.state === "ready" && <CompareTable a={left.data} b={right.data} hashA={a} hashB={b} />}
  </>;
}

function CompareTable({ a, b, hashA, hashB }: { a: Side; b: Side; hashA: string; hashB: string }) {
  const head = (side: Side, hash: string, label: string) => <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 4 }}>
    <Link to={`/cases/${encodeURIComponent(hash)}`}>{label} · {shortHash(hash, 8)}</Link><OriginTag summary={side.view.summary} />
  </div>;
  const rows = compareRows(a, b);
  const differing = rows.filter((r) => r.a !== r.b).length;
  return <section className="card" aria-labelledby="cmp-h">
    <div className="between"><h2 id="cmp-h" style={{ fontSize: 17 }}>Side by side</h2>
      <span className="meta" role="status">{differing} of {rows.length} rows differ</span></div>
    {hashA === hashB && <p className="note">Both sides are the same case.</p>}
    <div className="tablebox"><table className="compare">
      <thead><tr><th scope="col">Value</th>
        <th scope="col">{head(a, hashA, "First")}</th>
        <th scope="col">{head(b, hashB, "Second")}</th>
        <th scope="col"><span className="sr-only">Difference</span></th></tr></thead>
      <tbody>{rows.map((row) => {
        const differs = row.a !== row.b;
        return <tr key={row.label} className={differs ? "differs" : undefined}>
          <th scope="row">{row.label}</th>
          <td>{row.showA ?? row.a}</td><td>{row.showB ?? row.b}</td>
          <td>{differs && <Tag tone="review">Differs</Tag>}</td>
        </tr>;
      })}</tbody>
    </table></div>
  </section>;
}
