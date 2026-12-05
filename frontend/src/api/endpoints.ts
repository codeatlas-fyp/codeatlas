import { request } from "./client";
import type { CaseSummary, CaseView, EvaluationStages, EvaluationSummary, ReplayOutcome, Setup } from "./types";

const segment = encodeURIComponent;

export function getSetup(signal?: AbortSignal): Promise<Setup> {
  return request<Setup>("/api/setup", { signal });
}

export function listCases(signal?: AbortSignal): Promise<CaseSummary[]> {
  return request<CaseSummary[]>("/api/cases", { signal });
}

export function getCaseView(bundleHash: string, signal?: AbortSignal): Promise<CaseView> {
  return request<CaseView>(`/api/cases/${segment(bundleHash)}/view`, { signal });
}

export function getReplay(bundleHash: string, signal?: AbortSignal): Promise<ReplayOutcome> {
  return request<ReplayOutcome>(`/api/cases/${segment(bundleHash)}/replay`, { signal });
}

/** Path of the raw replay JSON, for the "Raw JSON" link. */
export function replayJsonPath(bundleHash: string): string {
  return `/api/cases/${segment(bundleHash)}/replay`;
}

export function listEvaluations(signal?: AbortSignal): Promise<EvaluationSummary[]> {
  return request<EvaluationSummary[]>("/api/evaluations", { signal });
}

export function getEvaluationStages(signal?: AbortSignal): Promise<EvaluationStages> {
  return request<EvaluationStages>("/api/evaluation-stages", { signal });
}
