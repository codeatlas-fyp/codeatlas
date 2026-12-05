import { request } from "./client";
import type { CaseDetail, CaseSummary, EvaluationStages, EvaluationSummary, Setup } from "./types";

const segment = encodeURIComponent;

export function getSetup(signal?: AbortSignal): Promise<Setup> {
  return request<Setup>("/api/setup", { signal });
}

export function listCases(signal?: AbortSignal): Promise<CaseSummary[]> {
  return request<CaseSummary[]>("/api/cases", { signal });
}

export function getCase(bundleHash: string, signal?: AbortSignal): Promise<CaseDetail> {
  return request<CaseDetail>(`/api/cases/${segment(bundleHash)}`, { signal });
}

export function listEvaluations(signal?: AbortSignal): Promise<EvaluationSummary[]> {
  return request<EvaluationSummary[]>("/api/evaluations", { signal });
}

export function getEvaluationStages(signal?: AbortSignal): Promise<EvaluationStages> {
  return request<EvaluationStages>("/api/evaluation-stages", { signal });
}
