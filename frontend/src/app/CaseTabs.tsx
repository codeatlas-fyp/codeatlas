import { Link, useLocation } from "react-router";

interface Tab {
  to: string;
  label: string;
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
    { to: `${base}/replay`, label: "Replay" },
  ];
}

/** Case sections. Mirrors base.html and _macros.case_header. The replay tag arrives with F3. */
export function CaseTabs({ bundleHash, keys }: { bundleHash: string; keys: string[] }) {
  const { pathname } = useLocation();
  return <nav className="tabs" aria-label="Case sections">
    {caseTabs(bundleHash, keys).map((tab) => {
      const on = decodeURI(pathname) === decodeURI(tab.to);
      return <Link key={tab.to} to={tab.to} className={on ? "on" : undefined} aria-current={on ? "page" : undefined}>{tab.label}</Link>;
    })}
  </nav>;
}
