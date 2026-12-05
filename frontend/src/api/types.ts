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

/** Evidence chip (EvidenceChipOut). `href` is http(s) only, otherwise null. */
export interface EvidenceChip {
  evidence_id: string;
  kind: string;
  ref: string;
  note: string;
  href: string | null;
}

/** One check (CheckOut). Labels, group and tone are decided by the backend. */
export interface CheckView {
  case: string;
  name: string;
  outcome: string | null;
  severity: string | null;
  required: boolean | null;
  group: string;
  tone: string;
  outcome_label: string;
  severity_label: string;
  message: string;
  evidence: EvidenceChip[];
}

/** GET /api/cases/{hash}/view (CaseViewV1, "case-view-v1"). */
export interface CaseView {
  schema_version: string;
  bundle_hash: string;
  summary: CaseSummary;
  change: { repo: string; pr_number: number; base_sha: string; head_sha: string; merge_base_sha: string };
  verdict: string;
  verdict_hash: string;
  ruleset_version: string;
  deciding_rule: number;
  rules: { index: number; text: string; applied: boolean }[];
  reason: string;
  counts: Record<string, number>;
  checks: CheckView[];
  evidence_counts: { name: string; count: number }[];
  /** latest_approved is null when the bundle does not record it (GAP-V1). */
  requirements: { key: string; versions: number; latest_approved: boolean | null; frozen_history: boolean }[];
  policy_source: string | null;
  policy_hash: string | null;
  identity_map_source: string | null;
  c9_rule_version: string | null;
  semantic_criteria_source: string | null;
  bundle_schema_version: string;
  codeatlas_version: string;
  model_ids: string[];
  extractor_versions: { name: string; value: string }[];
  collection_notes: string[];
}

/** GET /api/cases/{hash}/replay (ReplayOutcome). */
export interface ReplayOutcome {
  bundle_hash: string;
  stored_verdict_hash: string | null;
  recomputed_verdict_hash: string | null;
  match: boolean;
  /** True when the bundle or verdict failed its integrity check. */
  refused: boolean;
  message: string;
  limitations: string[];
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
