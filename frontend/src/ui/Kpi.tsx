import type { ReactNode } from "react";

export interface KpiProps {
  eyebrow: ReactNode;
  value?: ReactNode;
  children?: ReactNode;
  /** The blue card with the globe drawing. */
  hero?: boolean;
}

function Globe() {
  return <svg className="globe" aria-hidden="true" viewBox="0 0 200 200" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="100" cy="100" r="90" /><ellipse cx="100" cy="100" rx="40" ry="90" /><ellipse cx="100" cy="100" rx="70" ry="90" /><path d="M10 100h180M22 60h156M22 140h156" /></svg>;
}

export function Kpi({ eyebrow, value, children, hero = false }: KpiProps) {
  return <div className={hero ? "kpi hero" : "kpi"}>
    {hero && <Globe />}
    <div className="eyebrow">{eyebrow}</div>
    {value !== undefined && <div className="big">{value}</div>}
    {children}
  </div>;
}
