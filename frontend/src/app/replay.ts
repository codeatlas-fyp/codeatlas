import type { ReplayOutcome } from "../api/types";
import type { Tone } from "../ui/tone";

/**
 * The replay label for the two booleans the API returns, as on the classic pages:
 * refused → REFUSED, match → MATCH, otherwise MISMATCH. Nothing is recomputed here.
 */
export function replayState(outcome: ReplayOutcome): { label: "MATCH" | "MISMATCH" | "REFUSED"; tone: Tone } {
  if (outcome.refused) return { label: "REFUSED", tone: "muted" };
  if (outcome.match) return { label: "MATCH", tone: "pass" };
  return { label: "MISMATCH", tone: "fail" };
}
