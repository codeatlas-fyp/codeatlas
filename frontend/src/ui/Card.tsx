import type { ReactNode } from "react";

export interface CardProps {
  title?: ReactNode;
  /** Shown at the right of the title row. */
  actions?: ReactNode;
  children?: ReactNode;
  className?: string;
  labelledBy?: string;
}

export function Card({ title, actions, children, className, labelledBy }: CardProps) {
  const head = title !== undefined || actions !== undefined;
  return <section className={className ? `card ${className}` : "card"} aria-labelledby={labelledBy}>
    {head && <div className="between">{title !== undefined && <h2 id={labelledBy}>{title}</h2>}{actions}</div>}
    {children}
  </section>;
}
