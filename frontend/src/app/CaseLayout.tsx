import { Outlet, useParams } from "react-router";
import { getCase } from "../api/endpoints";
import type { CaseSummary } from "../api/types";
import { useResource } from "../hooks/useResource";
import { ErrorNote } from "../ui/ErrorNote";
import { Stamp } from "../ui/Stamp";
import { Tag } from "../ui/Tag";
import { toneOf } from "../ui/tone";
import { CaseTabs } from "./CaseTabs";
import { formatUtc, shortHash } from "./format";
import { Crumbs, PageHeader } from "./PageHeader";

function CaseHead({ summary }: { summary: CaseSummary }) {
  const where = [summary.keys.join(", "), summary.pr_number === null ? null : `PR #${summary.pr_number}`, summary.repo]
    .filter((part): part is string => Boolean(part));
  const when = [summary.author_login, formatUtc(summary.evaluated_at)].filter((part): part is string => Boolean(part));
  const counts = Object.entries(summary.findings).filter(([, count]) => count > 0);
  return <div className="casehead">
    {summary.verdict !== null && <Stamp label={summary.verdict} size="lg" />}
    <div className="grow">
      {where.length > 0 && <div className="meta mono">{where.join(" · ")}</div>}
      {summary.title ? <h1>{summary.title}</h1> : <h1 className="missing">No title recorded</h1>}
      {when.length > 0 && <div className="meta">{when.join(" · ")}</div>}
    </div>
    {counts.length > 0 && <div className="row" aria-label="Findings">{counts.map(([name, count]) => <Tag key={name} tone={toneOf(name)}>{name} {count}</Tag>)}</div>}
  </div>;
}

/** Header, tabs and the current tab for /app/cases/:hash/... */
export function CaseLayout() {
  const { hash = "" } = useParams();
  const detail = useResource((signal) => getCase(hash, signal), hash);
  const crumbs = [{ label: "Cases", to: "/cases" }, { label: shortHash(hash), mono: true }];
  return <>
    {detail.state === "ready"
      ? <><Crumbs crumbs={crumbs} /><CaseHead summary={detail.data.summary} /></>
      : <PageHeader crumbs={crumbs} eyebrow="Stored case" title={<span className="mono">{shortHash(hash, 16)}</span>} />}
    {detail.state === "loading" && <p className="meta" role="status">Loading case…</p>}
    {detail.state === "error" && <ErrorNote error={detail.error} />}
    <CaseTabs bundleHash={hash} keys={detail.state === "ready" ? detail.data.summary.keys : []} />
    <Outlet />
  </>;
}
