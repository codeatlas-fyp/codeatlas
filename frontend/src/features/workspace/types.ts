// Types of the existing evaluation workspace, moved unchanged from src/main.tsx.
export type Project = { jira_project: string; github_repository: string };
export type Setup = { project: Project | null; source_mode: string };
export type JiraProject = { key: string; name: string };
export type Repository = { full_name: string };
export type PullRequest = { number: number; title: string; author: string };
export type EvaluationProfile = { id: string | null; label: string; policy_hash?: string; people?: number; available: boolean };
export type ProfileList = { configured: boolean; profiles: EvaluationProfile[] };
export type Job = { id: string; repository: string; pull_request_number: number; status: string; stage: string; created_at: string; verdict: string | null; error: string | null; events: { id: number; message: string; at: string }[] };
export type Check = { case: string; outcome: string; severity: string; message: string; evidence_ids: string[] };
export type Result = { bundle_hash: string; verdict: { value: string; results: Check[]; ruleset_version: string }; bundle: { policy_source: string | null; identity_map_source?: string | null }; collection_notes: string[] };
export type GraphNode = { id: string; kind: string; entity_id?: string | null };
export type Graph = { status: string; limitations: string[]; nodes: GraphNode[]; edges: { id: string; src: string; dst: string; kind: string; confident: boolean | null }[] };
export type Semantic = { criterion_id: string; status: string; reason: string; rankers: { name: string; model_id: string; state: string; reason: string | null }[]; candidates: { entity_id: string; rank: number; accepted: boolean | null }[] };
export type Replay = { match: boolean; refused: boolean; message: string; limitations: string[] };
export type ComparisonSide = { evaluation_id: string; repo: string; pr_number: number; verdict: string; policy_source: string | null; policy_hash: string; identity_map_source?: string | null; identity_hash?: string; base_sha: string; head_sha: string; merge_base_sha: string; cutoff: string; source_mode: string | null; ruleset_version: string; graph: { entities: number; edges: number }; semantic: { criteria: number; candidates: number } };
export type Comparison = { before: ComparisonSide; after: ComparisonSide; directly_comparable: boolean; limitations: string[]; graph_note: string; semantic_note: string; findings: { case: string; change: string; before: Check | null; after: Check | null }[] };
