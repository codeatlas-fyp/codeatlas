import type { EvidenceChip as Chip } from "../api/types";

/** Only http(s) URLs become links. The API already enforces this; React checks again. */
export function safeHref(href: string | null): string | null {
  return href && /^https?:\/\//i.test(href) ? href : null;
}

/** One evidence item: kind, reference and note exactly as the API sends them. */
export function EvidenceChip({ chip }: { chip: Chip }) {
  const href = safeHref(chip.href);
  const body = <><b>{chip.kind}</b><span className="mono">{chip.ref}</span>{chip.note && <span>{chip.note}</span>}</>;
  return href
    ? <a className="chip" href={href} target="_blank" rel="noopener noreferrer" title={chip.evidence_id}>{body}<span className="sr-only"> (opens in a new tab)</span></a>
    : <span className="chip" title={chip.evidence_id}>{body}</span>;
}
