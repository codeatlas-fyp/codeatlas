import { useState } from "react";
import { Link } from "react-router";
import type { CaseView, CheckView, ReplayOutcome } from "../../api/types";
import { useCase } from "../../app/caseContext";
import { replayState } from "../../app/replay";
import { CopyButton } from "../../ui/CopyButton";
import { Disclosure } from "../../ui/Disclosure";
import { EvidenceChip } from "../../ui/EvidenceChip";
import { ErrorNote } from "../../ui/ErrorNote";
import { Stamp } from "../../ui/Stamp";
import { Tag, type TagTone } from "../../ui/Tag";
import { TONES, toneOf } from "../../ui/tone";

/**
 * Check groups in the backend's order (CheckOut.group). The labels are the classic
 * page's filter labels; which group a check belongs to is decided by the API.
 */
export const GROUPS: { id: string; label: string; openByDefault: boolean }[] = [
  { id: "violated", label: "Violated", openByDefault: true },
  { id: "unknown", label: "Missing evidence", openByDefault: true },
  { id: "satisfied", label: "Satisfied", openByDefault: false },
  { id: "not_checked", label: "Not checked", openByDefault: false },
];

/** The API's tone, used as is when it names a colour token. */
const tagTone = (tone: string): TagTone => ((TONES as readonly string[]).includes(tone) ? (tone as TagTone) : "muted");

function CheckItem({ check, open }: { check: CheckView; open: boolean }) {
  return <Disclosure level={4} defaultOpen={open} summary={<>
    <span className="cid">{check.case}</span>
    <span className="grow"><strong>{check.name}</strong></span>
    <Tag tone={tagTone(check.tone)}>{check.outcome_label} · {check.severity_label}</Tag>
  </>}>
    <p style={{ margin: "0 0 8px" }}>{check.message}</p>
    {check.evidence.length
      ? <div className="chips">{check.evidence.map((chip) => <EvidenceChip key={chip.evidence_id} chip={chip} />)}</div>
      : <span className="missing">No evidence items: this result rests on what is missing.</span>}
  </Disclosure>;
}

function Checks({ view }: { view: CaseView }) {
  const [filter, setFilter] = useState("all");
  const [expanded, setExpanded] = useState<boolean | null>(null);
  const groups = GROUPS.filter((g) => filter === "all" || g.id === filter);
  const filters = [{ id: "all", label: "All" }, ...GROUPS];
  return <Disclosure level={2} defaultOpen summary={<><h2 className="grow" style={{ fontSize: 15 }}>Checks</h2><span className="count">{view.counts.all}</span></>}>
    <div className="between">
      <div className="filters" role="group" aria-label="Filter checks" style={{ margin: 0 }}>
        {filters.map((f) => <button key={f.id} type="button" className="fchip" aria-pressed={filter === f.id} onClick={() => setFilter(f.id)}>
          {f.label} <span className="n">{view.counts[f.id] ?? 0}</span>
        </button>)}
      </div>
      <button type="button" className="btn ghost" onClick={() => setExpanded(!(expanded ?? false))}>{expanded ? "Collapse all" : "Expand all"}</button>
    </div>
    {groups.map((group) => {
      const checks = view.checks.filter((check) => check.group === group.id);
      const open = expanded ?? group.openByDefault;
      // Remount on Expand/Collapse all or a filter change, so the open state follows the control.
      return <Disclosure key={`${group.id}-${String(expanded)}-${filter}`} level={3} defaultOpen={open || filter === group.id} summary={<><strong className="grow">{group.label}</strong><span className="count">{checks.length}</span></>}>
        {checks.length
          ? checks.map((check) => <CheckItem key={check.case} check={check} open={open} />)
          : <span className="meta">No check in this group.</span>}
      </Disclosure>;
    })}
  </Disclosure>;
}

function WhyThisVerdict({ view }: { view: CaseView }) {
  const tone = toneOf(view.verdict);
  return <Disclosure level={2} defaultOpen summary={<><h2 className="grow" style={{ fontSize: 15 }}>Why this verdict</h2><Tag tone={tone}>Rule {view.deciding_rule} decided</Tag></>}>
    <p className="reason">{view.reason}</p>
    <ol className="rules">
      {view.rules.map((rule) => <li key={rule.index} className={rule.applied ? `rule on tone-${tone}` : "rule"}>
        <small>RULE {rule.index}{rule.applied && " · APPLIED"}</small>{rule.text}
        {rule.applied && <span className="sr-only"> (this rule decided)</span>}
      </li>)}
    </ol>
  </Disclosure>;
}

export function ReplayCard({ bundleHash, replay }: { bundleHash: string; replay: ReplayOutcome }) {
  const state = replayState(replay);
  return <Link className="card between" style={{ textDecoration: "none", color: "inherit" }} to={`/cases/${encodeURIComponent(bundleHash)}/replay`}>
    <span className="row"><Stamp label={state.label} tone={state.tone} /><strong>Replay</strong></span>
    <span className="meta grow">{replay.match ? "Recomputed offline, same verdict hash" : replay.message}</span>
    <span aria-hidden="true">→</span>
  </Link>;
}

function latestApproved(value: boolean | null): string {
  if (value === null) return "latest not recorded";
  return value ? "latest approved" : "latest not approved";
}

function Requirements({ view }: { view: CaseView }) {
  const base = `/cases/${encodeURIComponent(view.bundle_hash)}`;
  return <section className="card" aria-labelledby="req-h">
    <h2 id="req-h" style={{ fontSize: 15 }}>{view.requirements.length === 1 ? "Requirement" : "Requirements"}</h2>
    {view.requirements.length === 0 && <p className="meta">No Jira key was found in the branch, PR or commits.</p>}
    {view.requirements.map((req) => <div key={req.key} className="between" style={{ marginTop: 10 }}>
      <span className="row"><span className="cid">{req.key}</span>
        <span className="meta">{req.versions} {req.versions === 1 ? "version" : "versions"} · {latestApproved(req.latest_approved)}</span>
        {req.frozen_history && <Tag tone="sage">frozen history</Tag>}</span>
      <Link to={`${base}/requirements/${encodeURIComponent(req.key)}`}>Timeline →</Link>
    </div>)}
  </section>;
}

function Provenance({ view, replay }: { view: CaseView; replay: ReplayOutcome | null }) {
  const notRecorded = <span className="missing">Not recorded in this bundle</span>;
  return <Disclosure level={2} summary={<><h2 className="grow" style={{ fontSize: 15 }}>Evidence and provenance</h2><span className="meta">{view.collection_notes.length} {view.collection_notes.length === 1 ? "note" : "notes"}</span></>}>
    <div className="row">{view.evidence_counts.map((item) => <Tag key={item.name}>{item.name} {item.count}</Tag>)}</div>
    <div className="tablebox"><table className="facts"><tbody>
      <tr><th scope="row">Bundle</th><td><span className="mono">{view.bundle_hash}</span> <CopyButton value={view.bundle_hash} label="Copy bundle hash" /></td></tr>
      <tr><th scope="row">Ruleset</th><td className="mono">{view.ruleset_version}</td></tr>
      <tr><th scope="row">Policy source</th><td>{view.policy_source ?? notRecorded}</td></tr>
      <tr><th scope="row">Policy hash</th><td className="mono">{view.policy_hash ?? notRecorded}</td></tr>
      <tr><th scope="row">Identity map source</th><td>{view.identity_map_source ?? notRecorded}</td></tr>
      <tr><th scope="row">Criteria source</th><td className="mono">{view.semantic_criteria_source ?? notRecorded}</td></tr>
      <tr><th scope="row">Schema · CodeAtlas</th><td className="mono">v{view.bundle_schema_version} · {view.codeatlas_version}</td></tr>
      <tr><th scope="row">Models</th><td className="mono">{view.model_ids.join(", ") || "none"}</td></tr>
      <tr><th scope="row">Extractors</th><td className="mono">{view.extractor_versions.map((e) => `${e.name} ${e.value}`).join(" · ")}</td></tr>
    </tbody></table></div>
    {replay?.limitations.map((limitation) => <p key={limitation} className="note">{limitation}</p>)}
  </Disclosure>;
}

/** /app/cases/:hash: GET /api/cases/{hash}/view and /replay, rendered as the API sends them. */
export function CaseOverviewTab() {
  const { bundleHash, view, replay } = useCase();
  if (view.state === "loading") return null; // CaseLayout shows the loading line
  if (view.state === "error") return null; // CaseLayout shows the API error
  const data = view.data;
  return <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
    <WhyThisVerdict view={data} />
    {replay.state === "ready" && <ReplayCard bundleHash={bundleHash} replay={replay.data} />}
    {replay.state === "loading" && <p className="meta" role="status">Replaying…</p>}
    {replay.state === "error" && <ErrorNote error={replay.error} />}
    <Checks view={data} />
    <Requirements view={data} />
    <Provenance view={data} replay={replay.state === "ready" ? replay.data : null} />
    {data.collection_notes.length > 0 && <section className="card" aria-labelledby="notes-h">
      <h2 id="notes-h" style={{ fontSize: 15 }}>Collection notes</h2>
      <ul>{data.collection_notes.map((note) => <li key={note}>{note}</li>)}</ul>
    </section>}
  </div>;
}
