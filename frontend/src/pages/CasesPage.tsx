import { Link, useSearchParams } from "react-router";
import type { CaseSummary } from "../api/types";
import { useCases } from "../app/cases";
import { OriginTag, TitleNote } from "../app/caseLabels";
import { formatUtc, shortHash } from "../app/format";
import { PageHeader } from "../app/PageHeader";
import { EmptyState } from "../ui/EmptyState";
import { ErrorNote } from "../ui/ErrorNote";
import { Stamp } from "../ui/Stamp";
import { Tag } from "../ui/Tag";
import { toneOf } from "../ui/tone";

const ALL = "all";
const CORRUPT = "corrupt";

export const isCorrupt = (summary: CaseSummary) => summary.corrupt || summary.verdict === null;

/** Filter chips: All, each verdict value the API returned (in API order), then Corrupt if any. */
export function verdictFilters(cases: CaseSummary[]): { value: string; label: string; count: number }[] {
  const counts = new Map<string, number>();
  let corrupt = 0;
  for (const item of cases) {
    if (isCorrupt(item)) corrupt += 1;
    else counts.set(item.verdict as string, (counts.get(item.verdict as string) ?? 0) + 1);
  }
  return [
    { value: ALL, label: "All", count: cases.length },
    ...[...counts].map(([verdict, count]) => ({ value: verdict, label: verdict, count })),
    ...(corrupt ? [{ value: CORRUPT, label: "Corrupt", count: corrupt }] : []),
  ];
}

/** Origin chips: All, then each origin the API returned (in API order), with the API's label. */
export function originFilters(cases: CaseSummary[]): { value: string; label: string; count: number }[] {
  const found = new Map<string, { label: string; count: number }>();
  for (const item of cases) {
    const seen = found.get(item.origin);
    found.set(item.origin, { label: item.origin_label, count: (seen?.count ?? 0) + 1 });
  }
  return [{ value: ALL, label: "All origins", count: cases.length }, ...[...found].map(([value, f]) => ({ value, ...f }))];
}

/** Same fields as the classic list's search (pages._matches): hash, keys, PR, title, author, repo. */
export function matchesSearch(summary: CaseSummary, q: string): boolean {
  const needle = q.trim().toLowerCase();
  if (!needle) return true;
  const text = [summary.bundle_hash, ...summary.keys, `pr #${summary.pr_number}`, summary.title ?? "", summary.author_login ?? "", summary.repo ?? ""]
    .join(" ").toLowerCase();
  return text.includes(needle);
}

export function filterCases(cases: CaseSummary[], verdict: string, q: string, order: string, origin: string = ALL): CaseSummary[] {
  const shown = cases.filter((item) => {
    if (origin !== ALL && item.origin !== origin) return false;
    if (verdict === CORRUPT) return isCorrupt(item) && matchesSearch(item, q);
    if (verdict !== ALL && (isCorrupt(item) || item.verdict !== verdict)) return false;
    return matchesSearch(item, q);
  });
  // The API lists newest first; "Oldest first" only reverses that order.
  return order === "oldest" ? shown.reverse() : shown;
}

function CaseRow({ summary }: { summary: CaseSummary }) {
  const path = `/cases/${encodeURIComponent(summary.bundle_hash)}`;
  if (isCorrupt(summary)) {
    return <tr className="corrupt">
      <td><Stamp label="CORRUPT" tone="muted" /></td>
      <td className="missing">—</td>
      <td className="missing">—</td>
      <td><Link to={`${path}/replay`}>{summary.error ?? "Bundle failed its integrity check"}</Link> <OriginTag summary={summary} /></td>
      <td className="missing">—</td>
      <td className="mono">{shortHash(summary.bundle_hash)}</td>
      <td className="missing">no verdict shown</td>
    </tr>;
  }
  const counts = Object.entries(summary.findings).filter(([, count]) => count > 0);
  return <tr>
    <td><Stamp label={summary.verdict as string} /></td>
    <td className="mono">{summary.keys.join(", ") || <span className="missing">no key</span>}</td>
    <td className="mono">{summary.pr_number === null ? "—" : `#${summary.pr_number}`}</td>
    <td><Link to={path}>{summary.title ? <strong>{summary.title}</strong> : <span className="missing">No title recorded</span>}</Link><TitleNote summary={summary} /> <OriginTag summary={summary} /></td>
    <td>{summary.author_login ?? <span className="missing">—</span>}</td>
    <td className="mono">{formatUtc(summary.evaluated_at) ?? "—"}</td>
    <td><div className="row">{counts.map(([name, count]) => <Tag key={name} tone={toneOf(name)}>{name} {count}</Tag>)}</div></td>
  </tr>;
}

export function CasesPage() {
  const cases = useCases();
  const [params, setParams] = useSearchParams();
  const verdict = params.get("verdict") ?? ALL;
  const q = params.get("q") ?? "";
  const order = params.get("order") === "oldest" ? "oldest" : "newest";
  const origin = params.get("origin") ?? ALL;

  function update(next: Record<string, string>) {
    const merged = { verdict, q, order, origin, ...next };
    const query: Record<string, string> = {};
    if (merged.verdict !== ALL) query.verdict = merged.verdict;
    if (merged.origin !== ALL) query.origin = merged.origin;
    if (merged.q) query.q = merged.q;
    if (merged.order !== "newest") query.order = merged.order;
    setParams(query, { replace: true });
  }

  return <>
    <PageHeader
      eyebrow="Stored cases"
      title="Cases"
      sub="Every stored evaluation. Corrupt cases stay listed and are never hidden."
      actions={<label className="search"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
        <input type="search" placeholder="Search keys, PRs, titles, authors" aria-label="Search cases" value={q} onChange={(e) => update({ q: e.target.value })} /></label>}
    />
    {cases.state === "loading" && <p className="meta" role="status">Loading cases…</p>}
    {cases.state === "error" && <ErrorNote error={cases.error} />}
    {cases.state === "ready" && (cases.data.length === 0
      ? <EmptyState title="No cases yet" actions={<Link className="btn" to="/evaluate">Evaluate a pull request</Link>}>Evaluate a pull request and its bundle appears here.</EmptyState>
      : <CaseTable cases={cases.data} verdict={verdict} q={q} order={order} origin={origin} update={update} />)}
  </>;
}

function CaseTable({ cases, verdict, q, order, origin, update }: { cases: CaseSummary[]; verdict: string; q: string; order: string; origin: string; update: (next: Record<string, string>) => void }) {
  const filters = verdictFilters(cases);
  const active = filters.some((f) => f.value === verdict) ? verdict : ALL;
  const origins = originFilters(cases);
  const activeOrigin = origins.some((f) => f.value === origin) ? origin : ALL;
  const shown = filterCases(cases, active, q, order, activeOrigin);
  return <>
    <div className="between" style={{ marginBottom: 14 }}>
      <div className="filters" role="group" aria-label="Filter by verdict" style={{ margin: 0 }}>
        {filters.map((f) => <button key={f.value} type="button" className="fchip" aria-pressed={active === f.value} onClick={() => update({ verdict: f.value })}>
          {f.value === ALL || f.value === CORRUPT ? f.label : <Stamp label={f.label} size="sm" />}<span className="n">{f.count}</span>
        </button>)}
      </div>
      <div className="filters" role="group" aria-label="Filter by origin" style={{ margin: 0 }}>
        {origins.map((f) => <button key={f.value} type="button" className="fchip" aria-pressed={activeOrigin === f.value} onClick={() => update({ origin: f.value })}>
          {f.label}<span className="n">{f.count}</span>
        </button>)}
      </div>
      <label className="row meta">Order <select className="input" value={order} onChange={(e) => update({ order: e.target.value })}>
        <option value="newest">Newest first</option><option value="oldest">Oldest first</option>
      </select></label>
    </div>
    <p className="sr-only" role="status">{shown.length} of {cases.length} cases shown</p>
    {shown.length === 0
      ? <EmptyState title="No cases match" actions={<button type="button" className="btn ghost" onClick={() => update({ verdict: ALL, q: "", origin: ALL })}>Clear filters</button>}>Change the search, the verdict filter or the origin filter.</EmptyState>
      : <div className="card" style={{ padding: "8px 10px" }}><div className="tablebox"><table>
        <caption className="sr-only">Stored cases</caption>
        <thead><tr><th scope="col">Verdict</th><th scope="col">Requirements</th><th scope="col">PR</th><th scope="col">Title</th><th scope="col">Author</th><th scope="col">Evaluated</th><th scope="col">Checks</th></tr></thead>
        <tbody>{shown.map((summary) => <CaseRow key={summary.bundle_hash} summary={summary} />)}</tbody>
      </table></div></div>}
    <p className="meta">Checks counts the results of each check by outcome, as stored. Order comes from the API.</p>
  </>;
}
