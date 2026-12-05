import { Link } from "react-router";
import { listCases, listEvaluations } from "../api/endpoints";
import type { CaseSummary } from "../api/types";
import { dayLabel, formatUtc, shortHash } from "../app/format";
import { PageHeader } from "../app/PageHeader";
import { useResource } from "../hooks/useResource";
import { Disclosure } from "../ui/Disclosure";
import { EmptyState } from "../ui/EmptyState";
import { ErrorNote } from "../ui/ErrorNote";
import { Kpi } from "../ui/Kpi";
import { Stamp } from "../ui/Stamp";
import { Tag } from "../ui/Tag";
import { toneOf } from "../ui/tone";

/** Count cases per verdict value as the API sends it. No fixed verdict list. */
export function verdictCounts(cases: CaseSummary[]): { label: string; count: number; corrupt: boolean }[] {
  const counts = new Map<string, number>();
  let corrupt = 0;
  for (const item of cases) {
    if (item.corrupt || item.verdict === null) corrupt += 1;
    else counts.set(item.verdict, (counts.get(item.verdict) ?? 0) + 1);
  }
  const rows = [...counts].map(([label, count]) => ({ label, count, corrupt: false }));
  return corrupt ? [...rows, { label: "CORRUPT", count: corrupt, corrupt: true }] : rows;
}

function CaseCard({ summary }: { summary: CaseSummary }) {
  const corrupt = summary.corrupt || summary.verdict === null;
  const path = `/cases/${encodeURIComponent(summary.bundle_hash)}`;
  const where = [summary.keys.join(", "), summary.pr_number === null ? null : `PR #${summary.pr_number}`, summary.repo].filter(Boolean).join(" · ");
  const when = [summary.author_login, formatUtc(summary.evaluated_at) && `evaluated ${formatUtc(summary.evaluated_at)}`].filter(Boolean).join(" · ");
  const counts = Object.entries(summary.findings).filter(([, count]) => count > 0);
  if (corrupt) {
    return <Disclosure level={1} summary={<>
      <Stamp label="CORRUPT" tone="muted" />
      <div className="grow"><div className="meta mono">{shortHash(summary.bundle_hash)}</div><h3>{summary.error ?? summary.title ?? shortHash(summary.bundle_hash)}</h3></div>
    </>}>
      <Link className="btn ghost" to={`${path}/replay`} style={{ alignSelf: "flex-start" }}>Open replay</Link>
    </Disclosure>;
  }
  return <Disclosure level={1} summary={<>
    <Stamp label={summary.verdict ?? ""} />
    <div className="grow">
      {where && <div className="meta mono">{where}</div>}
      {summary.title ? <h3>{summary.title}</h3> : <h3 className="missing">No title recorded</h3>}
      {when && <div className="meta">{when}</div>}
    </div>
    {counts.length > 0 && <div className="row">{counts.map(([name, count]) => <Tag key={name} tone={toneOf(name)}>{name} {count}</Tag>)}</div>}
  </>}>
    <Link className="btn ghost" to={path} style={{ alignSelf: "flex-end" }}>Open full case page</Link>
  </Disclosure>;
}

export function OverviewPage({ today = new Date() }: { today?: Date }) {
  const cases = useResource(listCases, "cases");
  const evaluations = useResource(listEvaluations, "evaluations");
  const latest = cases.state === "ready" ? cases.data[0] : undefined;
  return <>
    <PageHeader
      eyebrow={dayLabel(today)}
      title="Overview"
      sub="Open any card to go one level deeper: evaluation → case → check → evidence."
      actions={<Link className="btn" to="/evaluate"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>New evaluation</Link>}
    />
    <section className="kpis" aria-label="Summary">
      <Kpi eyebrow="Stored cases" value={cases.state === "ready" ? cases.data.length : "…"}>
        {cases.state === "ready" && <div className="row">{verdictCounts(cases.data).map((row) => <Stamp key={row.label} label={`${row.label} ${row.count}`} tone={row.corrupt ? "muted" : toneOf(row.label)} />)}</div>}
        {cases.state === "error" && <ErrorNote error={cases.error} />}
      </Kpi>
      <Kpi hero eyebrow="Evaluations" value={evaluations.state === "ready" ? evaluations.data.length : "…"}>
        {evaluations.state === "error" ? <ErrorNote error={evaluations.error} /> : <div className="sub">Submitted in this CodeAtlas, newest first in History.</div>}
      </Kpi>
      <Kpi eyebrow="Latest case">
        {latest ? <div className="row">
          <Stamp label={latest.corrupt || latest.verdict === null ? "CORRUPT" : latest.verdict} tone={latest.corrupt || latest.verdict === null ? "muted" : undefined} />
          <span className="mono">{shortHash(latest.bundle_hash, 8)}</span>
        </div> : <div className="sub">{cases.state === "loading" ? "Loading…" : "No stored cases yet."}</div>}
        {latest?.title && <div className="sub">{latest.title}</div>}
      </Kpi>
    </section>

    <div className="level-title"><h2>Evaluations</h2><Link to="/evaluations">All history</Link></div>
    <div className="card"><EmptyState title="Evaluation cards arrive with the run screen">Stages and failure actions need GET /api/evaluation-stages.</EmptyState></div>

    <div className="level-title" style={{ marginTop: 26 }}><h2>Cases</h2><Link to="/cases">All cases</Link></div>
    {cases.state === "loading" && <p className="meta" role="status">Loading cases…</p>}
    {cases.state === "error" && <ErrorNote error={cases.error} />}
    {cases.state === "ready" && (cases.data.length === 0
      ? <EmptyState title="No stored cases yet">Evaluate a pull request to store the first case.</EmptyState>
      : cases.data.map((summary) => <CaseCard key={summary.bundle_hash} summary={summary} />))}
  </>;
}
