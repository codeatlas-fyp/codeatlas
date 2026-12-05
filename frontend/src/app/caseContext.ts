import { useOutletContext } from "react-router";
import type { CaseView, ReplayOutcome } from "../api/types";
import type { Resource } from "../hooks/useResource";

/** What CaseLayout loads once and shares with every case tab. */
export interface CaseContext {
  bundleHash: string;
  view: Resource<CaseView>;
  replay: Resource<ReplayOutcome>;
  /** Ask the API to replay again (GET /replay recomputes on every call). */
  rerunReplay: () => void;
}

export function useCase(): CaseContext {
  return useOutletContext<CaseContext>();
}
