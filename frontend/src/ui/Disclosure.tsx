import type { ReactNode, SyntheticEvent } from "react";

export type DisclosureLevel = 1 | 2 | 3 | 4;

export interface DisclosureProps {
  /**
   * Nesting level from the mock-up: 1 evaluation or case, 2 section,
   * 3 group, 4 single check or evidence row.
   */
  level: DisclosureLevel;
  summary: ReactNode;
  children?: ReactNode;
  defaultOpen?: boolean;
  onToggle?: (open: boolean) => void;
  id?: string;
}

function Chevron({ size }: { size: number }) {
  return <span className="chev" aria-hidden="true"><svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><path d="m9 6 6 6-6 6" /></svg></span>;
}

/** Native <details> card. Keyboard and screen-reader behaviour come from the browser. */
export function Disclosure({ level, summary, children, defaultOpen = false, onToggle, id }: DisclosureProps) {
  function toggled(event: SyntheticEvent<HTMLDetailsElement>) {
    onToggle?.(event.currentTarget.open);
  }
  return <details className={`L${level}`} open={defaultOpen || undefined} onToggle={onToggle ? toggled : undefined} id={id}>
    <summary>{level < 4 && <Chevron size={level === 1 ? 14 : 12} />}{summary}</summary>
    <div className="body">{children}</div>
  </details>;
}
