import type { ReactNode } from "react";

export interface EmptyStateProps {
  title: ReactNode;
  children?: ReactNode;
  /** Buttons or links, centred under the text. */
  actions?: ReactNode;
  eyebrow?: ReactNode;
  className?: string;
  /** Heading level of the title. The Not found page uses 1. */
  headingLevel?: 1 | 2;
}

export function EmptyState({ title, children, actions, eyebrow, className, headingLevel = 2 }: EmptyStateProps) {
  const Heading = headingLevel === 1 ? "h1" : "h2";
  return <div className={className ? `empty ${className}` : "empty"}>
    {eyebrow !== undefined && <div className="eyebrow">{eyebrow}</div>}
    <Heading>{title}</Heading>
    {children !== undefined && <div className="sub">{children}</div>}
    {actions !== undefined && <div className="row">{actions}</div>}
  </div>;
}
