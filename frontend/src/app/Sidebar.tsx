import type { ReactNode } from "react";
import { Link, useLocation } from "react-router";
import { listCases } from "../api/endpoints";
import type { CaseSummary } from "../api/types";
import { useResource, type Resource } from "../hooks/useResource";
import { ErrorNote } from "../ui/ErrorNote";
import { Stamp } from "../ui/Stamp";
import { Tag } from "../ui/Tag";
import { shortHash } from "./format";
import { Logo } from "./Logo";
import { SafeAccess } from "./SafeAccess";
import { useSetup } from "./setup";

/** Same number of recent cases as the Jinja sidebar (pages.SIDEBAR_RECENT). */
const RECENT = 6;

interface NavItem {
  to: string;
  label: string;
  /** Path prefixes that make this item current. */
  match: string[];
  icon: ReactNode;
}

const icon = (path: ReactNode) => <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">{path}</svg>;

const MAIN: NavItem[] = [
  { to: "/overview", label: "Overview", match: ["/overview"], icon: icon(<path d="M3 11 12 4l9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" />) },
  { to: "/evaluate", label: "Evaluate", match: ["/evaluate"], icon: icon(<path d="M12 5v14M5 12h14" />) },
  { to: "/evaluations", label: "Evaluations", match: ["/evaluations", "/compare"], icon: icon(<><path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5M12 7v5l3 2" /></>) },
  { to: "/cases", label: "Cases", match: ["/cases"], icon: icon(<><rect x="5" y="4" width="14" height="17" rx="2" /><path d="M9 4V3h6v1M9 10h6M9 14h6M9 18h3" /></>) },
  { to: "/connections", label: "Connections", match: ["/connections"], icon: icon(<path d="M9 15 15 9M7 13l-2 2a3.5 3.5 0 0 0 5 5l2-2M17 11l2-2a3.5 3.5 0 0 0-5-5l-2 2" />) },
];

const SETTINGS: NavItem[] = [
  { to: "/project", label: "Project", match: ["/project"], icon: icon(<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />) },
];

function isCurrent(pathname: string, item: NavItem): boolean {
  return item.match.some((prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`));
}

function NavLinkItem({ item, pathname, count }: { item: NavItem; pathname: string; count?: number }) {
  const on = isCurrent(pathname, item);
  return <Link to={item.to} className={on ? "on" : undefined} aria-current={on ? "page" : undefined}>
    {item.icon}<span className="grow">{item.label}</span>
    {count !== undefined && <><span className="count mono" aria-hidden="true">{count}</span><span className="sr-only">, {count} stored</span></>}
  </Link>;
}

/** Label for a recent case, built only from API fields. */
export function recentLabel(summary: CaseSummary): string {
  if (summary.corrupt || summary.keys.length === 0) return shortHash(summary.bundle_hash, 8);
  const pr = summary.pr_number === null ? "" : ` · PR #${summary.pr_number}`;
  return `${summary.keys.join(", ")}${pr}`;
}

function RecentCases({ cases }: { cases: Resource<CaseSummary[]> }) {
  if (cases.state === "loading") return <p className="meta">Loading…</p>;
  if (cases.state === "error") return <ErrorNote error={cases.error} />;
  if (cases.data.length === 0) return <p className="meta">No stored cases yet.</p>;
  return <>{cases.data.slice(0, RECENT).map((summary) => {
    const corrupt = summary.corrupt || summary.verdict === null;
    // Corrupt cases open on Replay, as in the Jinja sidebar.
    const to = `/cases/${encodeURIComponent(summary.bundle_hash)}${corrupt ? "/replay" : ""}`;
    return <Link key={summary.bundle_hash} to={to} title={summary.title ?? summary.error ?? undefined}>
      <Stamp label={corrupt ? "CORRUPT" : summary.verdict ?? ""} tone={corrupt ? "muted" : undefined} size="sm" />
      <span className={corrupt ? "mono" : undefined}>{recentLabel(summary)}</span>
    </Link>;
  })}</>;
}

/** Mode badge from GET /api/setup. Nothing is shown until the API answers. */
function ModeBadge() {
  const setup = useSetup();
  if (setup.state !== "ready") return null;
  const fixtures = setup.data.source_mode === "fixtures";
  return <div className="mode"><Tag tone={fixtures ? "sage" : "info"}>{fixtures ? "Fixture mode" : "Live mode"}</Tag></div>;
}

export function Sidebar() {
  const { pathname } = useLocation();
  const cases = useResource(listCases, "cases");
  const total = cases.state === "ready" ? cases.data.length : undefined;
  return <aside className="side" aria-label="Main navigation">
    <Logo />
    <ModeBadge />
    <nav className="nav" aria-label="Main">
      {MAIN.map((item) => <NavLinkItem key={item.to} item={item} pathname={pathname} count={item.to === "/cases" ? total : undefined} />)}
      <div className="sep" role="separator" />
      {SETTINGS.map((item) => <NavLinkItem key={item.to} item={item} pathname={pathname} />)}
    </nav>
    <h4 id="recent-cases">Recent cases</h4>
    <div className="recent" role="group" aria-labelledby="recent-cases"><RecentCases cases={cases} /></div>
    <SafeAccess />
  </aside>;
}
