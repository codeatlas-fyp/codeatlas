import { request } from "./client";
import type {
  CaseSummary, CaseView, EvaluationJob, EvaluationStages, EvaluationSummary, GraphView, JiraProject, LinksView, ReplayOutcome, Repository,
  RequirementView, SemanticRun, Setup,
} from "./types";

const segment = encodeURIComponent;

export function getSetup(signal?: AbortSignal): Promise<Setup> {
  return request<Setup>("/api/setup", { signal });
}

/** The two providers the connection routes accept. */
export type Provider = "jira" | "github";

/**
 * POST /api/connections/{provider}/validate: checks the credentials without saving them.
 * The body holds a token; it is sent once and never kept, logged or put in a URL.
 */
export function validateConnection(provider: Provider, body: Record<string, string>): Promise<{ valid: boolean; display_name: string }> {
  return request<{ valid: boolean; display_name: string }>(`/api/connections/${provider}/validate`, { method: "POST", body });
}

/** POST /api/connections/{provider}: validates again, encrypts and saves (replacing any earlier one). */
export function saveConnection(provider: Provider, body: Record<string, string>): Promise<{ provider: string; connected: boolean; display_name: string }> {
  return request<{ provider: string; connected: boolean; display_name: string }>(`/api/connections/${provider}`, { method: "POST", body });
}

export function listJiraProjects(signal?: AbortSignal): Promise<JiraProject[]> {
  return request<JiraProject[]>("/api/jira/projects", { signal });
}

export function listRepositories(signal?: AbortSignal): Promise<Repository[]> {
  return request<Repository[]>("/api/github/repositories", { signal });
}

/** PUT /api/project-config: the API checks the selection against the connected accounts. */
export function saveProject(body: { jira_project: string; github_repository: string }): Promise<{ id: string; name: string; jira_project: string; github_repository: string }> {
  return request<{ id: string; name: string; jira_project: string; github_repository: string }>("/api/project-config", { method: "PUT", body });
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

export function getRequirementView(bundleHash: string, key: string, signal?: AbortSignal): Promise<RequirementView> {
  return request<RequirementView>(`/api/cases/${segment(bundleHash)}/requirements/${segment(key)}/view`, { signal });
}

export function getLinksView(bundleHash: string, signal?: AbortSignal): Promise<LinksView> {
  return request<LinksView>(`/api/cases/${segment(bundleHash)}/links/view`, { signal });
}

export function getSemanticRuns(bundleHash: string, signal?: AbortSignal): Promise<SemanticRun[]> {
  return request<SemanticRun[]>(`/api/cases/${segment(bundleHash)}/semantic-runs`, { signal });
}

export function getGraph(bundleHash: string, signal?: AbortSignal): Promise<GraphView> {
  return request<GraphView>(`/api/cases/${segment(bundleHash)}/graph`, { signal });
}

/** Path of the raw replay JSON, for the "Raw JSON" link. */
export function replayJsonPath(bundleHash: string): string {
  return `/api/cases/${segment(bundleHash)}/replay`;
}

export function listEvaluations(signal?: AbortSignal): Promise<EvaluationSummary[]> {
  return request<EvaluationSummary[]>("/api/evaluations", { signal });
}

export function listJobs(signal?: AbortSignal): Promise<EvaluationJob[]> {
  return request<EvaluationJob[]>("/api/evaluations", { signal });
}

export function getEvaluation(id: string, signal?: AbortSignal): Promise<EvaluationJob> {
  return request<EvaluationJob>(`/api/evaluations/${segment(id)}`, { signal });
}

export function getEvaluationStages(signal?: AbortSignal): Promise<EvaluationStages> {
  return request<EvaluationStages>("/api/evaluation-stages", { signal });
}
