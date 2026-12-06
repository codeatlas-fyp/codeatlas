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
  /** Non-secret settings, e.g. the Jira base_url. The API never returns a token. */
  configuration?: Record<string, string>;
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

/** GET /api/jira/projects item. */
export interface JiraProject { key: string; name: string }

/** GET /api/github/repositories item. */
export interface Repository { full_name: string; name: string; private: string }

/** GET /api/github/repositories/{owner}/{repo}/pull-requests item (catalog._pr_public). */
export interface PullRequest {
  number: number; title: string; state: string; author: string;
  base_ref: string; base_sha: string; head_ref: string; head_sha: string; html_url: string;
}

/** GET /api/evaluation-profiles. The profile with id null is the built-in default. */
export interface ProfileList {
  configured: boolean;
  error?: string;
  profiles: { id: string | null; label: string; policy_hash?: string; people?: number; available: boolean }[];
}

/** POST /api/evaluations answer (EvaluationAccepted). */
export interface EvaluationAccepted { id: string; status: string; stage: string; created_at: string; poll_url: string; reused: boolean }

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
  /** requirement_version, cutoff_text (a frozen bundle's cutoff snapshot) or null. */
  title_source: string | null;
  /** Text to show next to the title, e.g. "summary at cutoff"; null for none. */
  title_note: string | null;
  author_login: string | null;
  findings: Record<string, number>;
  corrupt: boolean;
  error: string | null;
  /** Where the evidence came from (frozen, live, fixture or unknown), read from the bundle. */
  origin: string;
  /** The API's label for `origin`, shown as is. */
  origin_label: string;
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
  /** latest_approved is null when it cannot be known (a frozen key without rebuilt versions, GAP-V1). */
  requirements: { key: string; versions: number; latest_approved: boolean | null; versions_label: string; approval_label: string; frozen_history: boolean }[];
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

/** GET /api/cases/{hash}/requirements/{key}/view (RequirementViewV1, "requirement-view-v1"). */
export interface RequirementView {
  schema_version: string;
  bundle_hash: string;
  key: string;
  /** In page order; `at_label` is the page's own text. */
  events: { index: number; at: string; at_label: string; kind: string; kind_label: string; title: string; detail: string; evidence_id: string | null; problem: boolean }[];
  bands: { version_no: number; label: string; approved: boolean; first_event_index: number; last_event_index: number }[];
  rows: {
    version_no: number; window: string; current: boolean; requester: string; approved_by: string[];
    priority: string; priority_by: string; assignee: string;
    /** resolved: false when the identity map does not know the author; the name is never guessed. */
    implementers: { name: string; resolved: boolean }[];
  }[];
  diff: { tag: string; text: string }[];
  diff_title: string | null;
  criteria_now: string[];
  criteria: {
    criterion_id: string; version_no: number; text: string; derived_from_description: boolean;
    source: string | null; cutoff: string | null; text_sha256: string | null; timeline_complete: boolean | null; provenance: string | null;
  }[];
  flagged_cases: Record<string, string>;
  unresolved_note: string | null;
  history_note: string | null;
  history_provenance: { partial_history: boolean; author: string; fields: string[]; time: string } | null;
}

/** GET /api/cases/{hash}/links/view (LinksViewV1, "links-view-v1"). */
export interface LinksView {
  schema_version: string;
  bundle_hash: string;
  requirements: { key: string; versions_label: string }[];
  entities: { entity_id: string; label: string; location: string | null }[];
  links: { key: string; criterion_id: string | null; entity_id: string; state: string; state_label: string; reasons: string[]; evidence: EvidenceChip[] }[];
  state_counts: Record<string, number>;
  /** Label for every link state, in the API's order. */
  state_labels: Record<string, string>;
  criteria: {
    criterion_id: string; key: string; text: string; source: string | null;
    candidates: { rank: number; entity_id: string; label: string; file: string | null; start_line: number | null; end_line: number | null;
      bm25_rank: number | null; dense_rank: number | null; fused_score: number; state: string; state_label: string }[];
  }[];
  top_k: number;
  model_ids: string[];
  c9_rule_version: string | null;
  c9: CheckView | null;
  suggestions_are_unverified: boolean;
}

/** GET /api/cases/{hash}/semantic-runs item (semantic-run-v1). */
export interface SemanticRun {
  schema_version: string;
  criterion_id: string;
  model_id: string | null;
  status: string;
  gate_profile: string | null;
  reason: string;
  rankers: Record<string, string | null>[];
  candidates: { entity_id: string; rank: number; raw_score: number | null; score_kind: string | null; accepted: boolean | null }[];
}

/** GET /api/cases/{hash}/graph (graph-view-v1). Nodes and edges only: no source spans or call sites. */
export interface GraphView {
  schema_version: string;
  status: string;
  snapshot: { repo: string; base_sha: string | null; head_sha: string | null };
  nodes: { id: string; kind: string; entity_id: string | null; file: string | null; start_line: number | null; end_line: number | null; revision: string | null }[];
  edges: { id: string; src: string; dst: string; kind: string; confident: boolean | null; resolution_status: string | null; evidence_refs: string[] }[];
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

/** GET /api/evaluations/{id} and /api/evaluations items (jobs.service._job_public). */
export interface EvaluationJob extends EvaluationSummary {
  project_id: string;
  base_sha: string | null;
  head_sha: string | null;
  attempt: number;
  safe_error_code: string | null;
  error: string | null;
  started_at: string | null;
  completed_at: string | null;
  events: { id: number; stage: string; status: string; message: string; at: string; started_at: string | null; ended_at: string | null }[];
  bundle_hash: string | null;
  policy_source: string | null;
  identity_map_source: string | null;
  policy_hash: string | null;
}

/**
 * GET /api/evaluations/compare?before=<id>&after=<id> (api/comparison.compare_cases). The only
 * authority on whether two evaluations are comparable: React shows `directly_comparable` and
 * every `limitations` item exactly as sent.
 */
export interface EvaluationComparison {
  before: { evaluation_id: string; bundle_hash: string } & Record<string, unknown>;
  after: { evaluation_id: string; bundle_hash: string } & Record<string, unknown>;
  directly_comparable: boolean;
  limitations: string[];
  findings: { case: string; change: string; before: unknown; after: unknown }[];
  graph_note: string;
  semantic_note: string;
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
