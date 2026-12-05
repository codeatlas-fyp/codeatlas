import type { ReactNode } from "react";
import { Link } from "react-router";

export interface Crumb {
  label: ReactNode;
  to?: string;
  mono?: boolean;
}

export interface PageHeaderProps {
  eyebrow?: ReactNode;
  title: ReactNode;
  sub?: ReactNode;
  actions?: ReactNode;
  crumbs?: Crumb[];
}

export function Crumbs({ crumbs }: { crumbs: Crumb[] }) {
  return <nav className="crumbs" aria-label="Breadcrumb">
    {crumbs.map((crumb, index) => <span key={index} className="row">
      {index > 0 && <span aria-hidden="true">›</span>}
      {crumb.to ? <Link to={crumb.to}>{crumb.label}</Link> : <span className={crumb.mono ? "mono" : undefined} aria-current="page">{crumb.label}</span>}
    </span>)}
  </nav>;
}

export function PageHeader({ eyebrow, title, sub, actions, crumbs }: PageHeaderProps) {
  return <>
    {crumbs && <Crumbs crumbs={crumbs} />}
    <div className="top">
      <div>
        {eyebrow !== undefined && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {sub !== undefined && <p className="sub">{sub}</p>}
      </div>
      {actions !== undefined && <div className="row">{actions}</div>}
    </div>
  </>;
}
