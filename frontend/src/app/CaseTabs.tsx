import { Link, useLocation } from "react-router";
import type { ReplayOutcome } from "../api/types";
import { Stamp } from "../ui/Stamp";
import { replayState } from "./replay";

interface Tab {
  to: string;
  label: string;
  replay?: boolean;
}

export function caseTabs(bundleHash: string, keys: string[]): Tab[] {
  const base = `/cases/${encodeURIComponent(bundleHash)}`;
  // One Timeline tab per requirement key, named like the Jinja sidebar.
  const timelines = keys.map((key) => ({
    to: `${base}/requirements/${encodeURIComponent(key)}`,
    label: keys.length > 1 ? `Timeline · ${key}` : "Timeline",
  }));
  return [
    { to: base, label: "Overview" },
    ...timelines,
    { to: `${base}/links`, label: "Trace links" },
    { to: `${base}/graph`, label: "Graph" },
    { to: `${base}/replay`, label: "Replay", replay: true },
  ];
}

/** Case sections, as in base.html and _macros.case_header, with the replay result on Replay. */
export function CaseTabs({ bundleHash, keys, replay }: { bundleHash: string; keys: string[]; replay?: ReplayOutcome }) {
  const { pathname } = useLocation();
  return <nav className="tabs" aria-label="Case sections">
    {caseTabs(bundleHash, keys).map((tab) => {
      const on = decodeURI(pathname) === decodeURI(tab.to);
      const state = tab.replay && replay ? replayState(replay) : null;
      return <Link key={tab.to} to={tab.to} className={on ? "on" : undefined} aria-current={on ? "page" : undefined}>
        {tab.label}{state && <> <Stamp label={state.label} tone={state.tone} size="sm" /></>}
      </Link>;
    })}
  </nav>;
}
