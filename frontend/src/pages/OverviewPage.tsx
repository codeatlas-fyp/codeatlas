import { Link } from "react-router";
import { getEvaluationStages, listEvaluations } from "../api/endpoints";
import type { CaseSummary, EvaluationStages, EvaluationSummary } from "../api/types";
import { useCases } from "../app/cases";
import { OriginTag, TitleNote } from "../app/caseLabels";
import { dayLabel, formatUtc, shortHash } from "../app/format";
import { PageHeader } from "../app/PageHeader";
import { useResource, type Resource } from "../hooks/useResource";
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
      <div className="grow"><div className="row"><span className="meta mono">{shortHash(summary.bundle_hash)}</span><OriginTag summary={summary} /></div><h3>{summary.error ?? summary.title ?? shortHash(summary.bundle_hash)}</h3></div>
    </>}>
      <Link className="btn ghost" to={`${path}/replay`} style={{ alignSelf: "flex-start" }}>Open replay</Link>
    </Disclosure>;
  }
  return <Disclosure level={1} summary={<>
    <Stamp label={summary.verdict ?? ""} />
    <div className="grow">
      <div className="row">{where && <span className="meta mono">{where}</span>}<OriginTag summary={summary} /></div>
      {summary.title ? <h3>{summary.title}<TitleNote summary={summary} /></h3> : <h3 className="missing">No title recorded</h3>}
      {when && <div className="meta">{when}</div>}
    </div>
    {counts.length > 0 && <div className="row">{counts.map(([name, count]) => <Tag key={name} tone={toneOf(name)}>{name} {count}</Tag>)}</div>}
  </>}>
    <Link className="btn ghost" to={path} style={{ alignSelf: "flex-end" }}>Open full case page</Link>
  </Disclosure>;
}

/** How many evaluations the Overview lists; the full history is on /app/evaluations. */
const LATEST = 3;

/** Stage label from GET /api/evaluation-stages; an id the API does not list is shown as is. */
export function stageLabel(stages: Resource<EvaluationStages>, id: string): string {
  if (stages.state !== "ready") return id;
  return stages.data.stages.find((stage) => stage.id === id)?.label ?? id;
}

function LatestEvaluations({ evaluations, stages }: { evaluations: Resource<EvaluationSummary[]>; stages: Resource<EvaluationStages> }) {
  if (evaluations.state === "loading") return <p className="meta" role="status">Loading evaluations…</p>;
  if (evaluations.state === "error") return <ErrorNote error={evaluations.error} />;
  if (evaluations.data.length === 0) {
    return <EmptyState title="No evaluations yet" actions={<Link className="btn" to="/evaluate">Evaluate a pull request</Link>} />;
  }
  // The API lists evaluations newest first; React keeps that order.
  return <div className="card" style={{ padding: "8px 10px" }}><div className="tablebox"><table>
    <caption className="sr-only">Latest {Math.min(LATEST, evaluations.data.length)} of {evaluations.data.length} evaluations</caption>
    <thead><tr><th scope="col">Pull request</th><th scope="col">Status</th><th scope="col">Stage</th><th scope="col">Verdict</th><th scope="col">Submitted</th><th scope="col"><span className="sr-only">Open</span></th></tr></thead>
    <tbody>{evaluations.data.slice(0, LATEST).map((job) => <tr key={job.id}>
      <td><span className="mono">{job.repository} · PR #{job.pull_request_number}</span></td>
      <td><Tag>{job.status}</Tag></td>
      <td>{stageLabel(stages, job.stage)}</td>
      <td>{job.verdict ? <Stamp label={job.verdict} /> : <span className="missing">none yet</span>}</td>
      <td className="mono">{formatUtc(job.created_at)}</td>
      <td><Link to={`/evaluations/${encodeURIComponent(job.id)}`} aria-label={`Open evaluation of PR #${job.pull_request_number} submitted ${formatUtc(job.created_at) ?? ""}`}>Open</Link></td>
    </tr>)}</tbody>
  </table></div></div>;
}

export function OverviewPage({ today = new Date() }: { today?: Date }) {
  const cases = useCases();
  const evaluations = useResource(listEvaluations, "evaluations");
  const stages = useResource(getEvaluationStages, "evaluation-stages");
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
        {evaluations.state === "error" ? <ErrorNote error={evaluations.error} /> : <div className="sub">Submitted in this CodeAtlas. The latest are listed below.</div>}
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
    <LatestEvaluations evaluations={evaluations} stages={stages} />

    <div className="level-title" style={{ marginTop: 26 }}><h2>Cases</h2><Link to="/cases">All cases</Link></div>
    {cases.state === "loading" && <p className="meta" role="status">Loading cases…</p>}
    {cases.state === "error" && <ErrorNote error={cases.error} />}
    {cases.state === "ready" && (cases.data.length === 0
      ? <EmptyState title="No stored cases yet">Evaluate a pull request to store the first case.</EmptyState>
      : cases.data.map((summary) => <CaseCard key={summary.bundle_hash} summary={summary} />))}
  </>;
}
