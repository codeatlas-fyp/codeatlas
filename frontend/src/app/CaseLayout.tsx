import { useState } from "react";
import { Link, Outlet, useLocation, useParams } from "react-router";
import { ApiError } from "../api/client";
import { getCaseView, getReplay } from "../api/endpoints";
import type { CaseView } from "../api/types";
import { useResource } from "../hooks/useResource";
import { ErrorNote } from "../ui/ErrorNote";
import { ErrorPage } from "../ui/ErrorPage";
import { Stamp } from "../ui/Stamp";
import { Tag } from "../ui/Tag";
import { toneOf } from "../ui/tone";
import type { CaseContext } from "./caseContext";
import { OriginTag, TitleNote } from "./caseLabels";
import { CaseTabs } from "./CaseTabs";
import { formatUtc, shortHash } from "./format";
import { Crumbs, PageHeader } from "./PageHeader";

function CaseHead({ view }: { view: CaseView }) {
  const { summary, change } = view;
  const where = [summary.keys.join(", "), `PR #${change.pr_number}`, change.repo].filter(Boolean);
  const evaluated = formatUtc(summary.evaluated_at);
  const when = [summary.author_login, evaluated && `evaluated ${evaluated}`, `head ${change.head_sha.slice(0, 7)} → base ${change.base_sha.slice(0, 7)}`]
    .filter((part): part is string => Boolean(part));
  const counts = Object.entries(summary.findings).filter(([, count]) => count > 0);
  return <div className="casehead">
    <Stamp label={view.verdict} size="lg" />
    <div className="grow">
      <div className="row"><span className="meta mono">{where.join(" · ")}</span><OriginTag summary={summary} /></div>
      {summary.title ? <h1>{summary.title}<TitleNote summary={summary} /></h1> : <h1 className="missing">No title recorded</h1>}
      <div className="meta">{when.join(" · ")}</div>
    </div>
    {counts.length > 0 && <div className="row" aria-label="Findings">{counts.map(([name, count]) => <Tag key={name} tone={toneOf(name)}>{name} {count}</Tag>)}</div>}
  </div>;
}

/** Header, tabs and the current tab for /app/cases/:hash/... Loads the case view and replay once. */
export function CaseLayout() {
  const { hash = "" } = useParams();
  const { pathname } = useLocation();
  const [replayRun, setReplayRun] = useState(0);
  const view = useResource((signal) => getCaseView(hash, signal), hash);
  const replay = useResource((signal) => getReplay(hash, signal), `${hash}#${replayRun}`);
  const crumbs = [{ label: "Cases", to: "/cases" }, { label: shortHash(hash), mono: true }];
  const context: CaseContext = { bundleHash: hash, view, replay, rerunReplay: () => setReplayRun((n) => n + 1) };
  const onReplay = pathname.endsWith("/replay");
  const tabs = <CaseTabs bundleHash={hash} keys={view.state === "ready" ? view.data.summary.keys : []} replay={replay.state === "ready" ? replay.data : undefined} />;
  if (view.state === "error") {
    const corrupt = view.error instanceof ApiError && view.error.code === "bundle_corrupt";
    // A corrupt bundle can still be replayed (REFUSED); every other screen needs the case view.
    if (corrupt && onReplay) {
      return <><PageHeader crumbs={crumbs} eyebrow="Stored case" title={<span className="mono">{shortHash(hash, 16)}</span>} />
        <ErrorNote error={view.error} />{tabs}<Outlet context={context} /></>;
    }
    const replayPath = `/cases/${encodeURIComponent(hash)}/replay`;
    return <><Crumbs crumbs={crumbs} />
      <ErrorPage error={view.error} actions={corrupt
        ? <><Link className="btn" to={replayPath}>See the replay</Link><Link className="btn ghost" to="/cases">All cases</Link></>
        : undefined} /></>;
  }
  return <>
    {view.state === "ready"
      ? <><Crumbs crumbs={crumbs} /><CaseHead view={view.data} /></>
      : <PageHeader crumbs={crumbs} eyebrow="Stored case" title={<span className="mono">{shortHash(hash, 16)}</span>} />}
    {view.state === "loading" && <p className="meta" role="status">Loading case…</p>}
    {tabs}
    <Outlet context={context} />
  </>;
}
