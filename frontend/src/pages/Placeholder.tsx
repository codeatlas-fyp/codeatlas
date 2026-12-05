import type { ReactNode } from "react";
import { EmptyState } from "../ui/EmptyState";

export interface PlaceholderProps {
  /** Endpoints this screen will read. Shown so reviewers can see what it depends on. */
  sources: string[];
  children?: ReactNode;
}

/** Stand-in body for a screen that later pull requests build. */
export function Placeholder({ sources, children }: PlaceholderProps) {
  return <div className="card">
    <EmptyState title="This screen is not built yet">{children ?? "It is a placeholder in this build."}</EmptyState>
    <div className="gap" style={{ marginTop: 16 }}>
      Data: {sources.map((source, index) => <span key={source}>{index > 0 && " · "}<span className="mono">{source}</span></span>)}
    </div>
  </div>;
}
