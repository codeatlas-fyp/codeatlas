/**
 * Hand-written response types for the endpoints the shell uses today.
 * Plan section 3 proposes generating these from /openapi.json (openapi-typescript);
 * that waits on decision 4 and on PR A1's view models.
 *
 * Values such as verdicts stay `string` here on purpose: React shows what the API
 * sends and never branches on a fixed list of verdicts.
 */

/** Mirrors `source_mode: Literal["live", "fixtures"]` in jobs/contract.py. */
export type SourceMode = "live" | "fixtures";

export interface ConnectionState {
  connected: boolean;
  mode?: string;
  display_name?: string | null;
  updated_at?: string;
}

export interface ProjectConfig {
  id: string;
  name: string;
  jira_project: string;
  github_repository: string;
  updated_at: string;
}

export interface Setup {
  jira: ConnectionState;
  github: ConnectionState;
  project: ProjectConfig | null;
  source_mode: SourceMode;
}

/** GET /api/cases item (api/cases.py CaseSummary). */
export interface CaseSummary {
  bundle_hash: string;
  repo: string | null;
  pr_number: number | null;
  keys: string[];
  /** null when the bundle is corrupt. */
  verdict: string | null;
  evaluated_at: string | null;
  title: string | null;
  author_login: string | null;
  findings: Record<string, number>;
  corrupt: boolean;
  error: string | null;
}

/** GET /api/cases/{hash}. Only `summary` is read in this build. */
export interface CaseDetail {
  summary: CaseSummary;
  change: Record<string, unknown>;
  verdict: Record<string, unknown>;
  collection_notes: string[];
}

/** GET /api/evaluation-stages (EvaluationStagesV1). Labels and order come from the service. */
export interface EvaluationStages {
  schema_version: string;
  stages: { id: string; label: string }[];
  job_statuses: string[];
  terminal_job_statuses: string[];
  event_statuses: string[];
  failure_codes: { code: string; message: string; action: string }[];
  fallback_failure_code: string;
}

/** GET /api/evaluations item. Only the fields the shell reads. */
export interface EvaluationSummary {
  id: string;
  repository: string;
  pull_request_number: number;
  status: string;
  stage: string;
  created_at: string;
  verdict: string | null;
}
