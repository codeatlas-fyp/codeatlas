import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { getCaseView, getLinksView, getReplay } from "../api/endpoints";
import type { CaseSummary, CaseView, LinksView, ReplayOutcome } from "../api/types";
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
