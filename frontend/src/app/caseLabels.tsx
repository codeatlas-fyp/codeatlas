import type { CaseSummary } from "../api/types";
import { Tag } from "../ui/Tag";

/** Where the case's evidence came from, as the API labels it (origin_label). */
export function OriginTag({ summary }: { summary: Pick<CaseSummary, "origin" | "origin_label"> }) {
  return <span title={`origin: ${summary.origin}`}><Tag tone="info">{summary.origin_label}</Tag></span>;
}

/** The API's note on where the title came from, e.g. "summary at cutoff"; nothing when absent. */
export function TitleNote({ summary }: { summary: Pick<CaseSummary, "title" | "title_note"> }) {
  if (!summary.title || !summary.title_note) return null;
  return <span className="meta titlenote"> · {summary.title_note}</span>;
}
