import { getLinksView, getSemanticRuns } from "../../api/endpoints";
import type { LinksView, SemanticRun } from "../../api/types";
import { useCase } from "../../app/caseContext";
import { useResource, type Resource } from "../../hooks/useResource";
import { Disclosure } from "../../ui/Disclosure";
import { ErrorNote } from "../../ui/ErrorNote";
import { EvidenceChip } from "../../ui/EvidenceChip";
import { Tag, type TagTone } from "../../ui/Tag";
import { TONES } from "../../ui/tone";

/** CSS class for a link state's line style. Presentation only; the state comes from the API. */
export const stateClass = (state: string) => `ls-${state.toLowerCase().replace(/[^a-z]+/g, "-")}`;

const tagTone = (tone: string): TagTone => ((TONES as readonly string[]).includes(tone) ? (tone as TagTone) : "muted");

/** Requirement → changed-function map: two columns in API order, one line per link. */
export function LinkMap({ view }: { view: LinksView }) {
  if (view.entities.length === 0) return <p className="note">No changed functions were mapped for this pull request.</p>;
  const rowH = 56, width = 760, leftX = 20, rightX = 430, boxW = 300;
  const height = Math.max(view.requirements.length, view.entities.length) * rowH + 20;
  const reqY = new Map(view.requirements.map((r, i) => [r.key, 10 + i * rowH]));
  const entY = new Map(view.entities.map((e, i) => [e.entity_id, 10 + i * rowH]));
  const drawn = view.links.filter((l) => reqY.has(l.key) && entY.has(l.entity_id));
  return <svg className="linkmap" viewBox={`0 0 ${width} ${height}`} role="img" aria-labelledby="map-desc">
    <desc id="map-desc">{drawn.map((l) => `${l.key} to ${l.entity_id}: ${l.state_label}.`).join(" ")}</desc>
    {drawn.map((l, i) => {
      const y1 = (reqY.get(l.key) as number) + 22, y2 = (entY.get(l.entity_id) as number) + 22;
      return <path key={i} className={`edge ${stateClass(l.state)}`} d={`M${leftX + boxW} ${y1} C ${leftX + boxW + 60} ${y1}, ${rightX - 60} ${y2}, ${rightX} ${y2}`}><title>{`${l.key} → ${l.entity_id}: ${l.state_label}`}</title></path>;
    })}
    {view.requirements.map((r) => <g key={r.key} className="node req">
      <rect x={leftX} y={reqY.get(r.key)} width={boxW} height={44} rx={10} />
      <text x={leftX + 14} y={(reqY.get(r.key) as number) + 19} className="t">{r.key}</text>
      <text x={leftX + 14} y={(reqY.get(r.key) as number) + 35} className="s">{r.versions_label}</text>
    </g>)}
    {view.entities.map((e) => <g key={e.entity_id} className="node code">
      <rect x={rightX} y={entY.get(e.entity_id)} width={boxW} height={44} rx={8} />
      <text x={rightX + 14} y={(entY.get(e.entity_id) as number) + 19} className="t">{e.label}</text>
      <text x={rightX + 14} y={(entY.get(e.entity_id) as number) + 35} className="s">{e.location ?? ""}</text>
    </g>)}
  </svg>;
}

function Legend({ view }: { view: LinksView }) {
  return <ul className="legend row" aria-label="Link states" style={{ listStyle: "none", padding: 0, margin: "8px 0 0" }}>
    {Object.entries(view.state_labels).map(([state, label]) => <li key={state} className="row">
      <svg width="32" height="8" aria-hidden="true"><path className={`edge ${stateClass(state)}`} d="M0 4h32" /></svg>
      {label} <span className="mono">{view.state_counts[state] ?? 0}</span>
    </li>)}
  </ul>;
}

function EveryLink({ view }: { view: LinksView }) {
  const label = new Map(view.entities.map((e) => [e.entity_id, e.label]));
  const keys = [...new Set([...view.requirements.map((r) => r.key), ...view.links.map((l) => l.key)])];
  if (view.links.length === 0) return <p className="note">No trace links: no changed function or no requirement key.</p>;
  return <>{keys.map((key) => {
    const links = view.links.filter((l) => l.key === key);
    return <Disclosure key={key} level={2} defaultOpen summary={<><span className="cid">{key}</span><span className="grow">{links.length} {links.length === 1 ? "link" : "links"}</span></>}>
      {links.length === 0 ? <p className="meta">No link for this requirement.</p> : <div className="tablebox"><table className="sticky1">
        <thead><tr><th scope="col">Function</th><th scope="col">Criterion</th><th scope="col">State</th><th scope="col">Why</th><th scope="col">Evidence</th></tr></thead>
        <tbody>{links.map((l, i) => <tr key={i}>
          <td><span className="mono">{label.get(l.entity_id) ?? l.entity_id}</span><div className="meta mono">{l.entity_id}</div></td>
          <td className="mono">{l.criterion_id ?? "—"}</td>
          <td><span className="row"><svg width="24" height="8" aria-hidden="true"><path className={`edge ${stateClass(l.state)}`} d="M0 4h24" /></svg>{l.state_label}</span></td>
          <td>{l.reasons.length ? <ul style={{ margin: 0, paddingLeft: 18 }}>{l.reasons.map((r) => <li key={r}>{r}</li>)}</ul> : <span className="missing">no reason recorded</span>}</td>
          <td><div className="chips">{l.evidence.map((chip) => <EvidenceChip key={chip.evidence_id} chip={chip} />)}</div></td>
        </tr>)}</tbody>
      </table></div>}
    </Disclosure>;
  })}</>;
}

/**
 * Plain wording for two run statuses (UI audit 3.4). Every other status (accepted, review,
 * abstained, ...) is shown as the API sends it; the raw status is always in the title attribute.
 */
export const RUN_STATUS_LABELS: Record<string, string> = {
  fallback: "BM25 only: dense rankers did not run",
  unavailable: "No semantic run recorded",
};

export const runStatusLabel = (run: SemanticRun) => RUN_STATUS_LABELS[run.status] ?? `semantic run: ${run.status}`;

function RunStatus({ run }: { run: SemanticRun | undefined }) {
  if (!run) return <Tag>semantic run: not recorded</Tag>;
  return <span title={`status: ${run.status}`}><Tag>{runStatusLabel(run)}</Tag></span>;
}

function RunDetail({ run }: { run: SemanticRun }) {
  const relabelled = run.status in RUN_STATUS_LABELS;
  return <>
    {relabelled
      ? <div className="meta" style={{ margin: 0 }}><strong title={`status: ${run.status}`}>{runStatusLabel(run)}</strong><div>{run.reason}</div></div>
      : <p className="meta" style={{ margin: 0 }} title={`status: ${run.status}`}>Semantic run {run.status}: {run.reason}</p>}
    {run.rankers.length > 0 && <ul className="row" aria-label="Rankers" style={{ margin: 0, padding: 0, listStyle: "none" }}>
      {run.rankers.map((ranker, i) => <li key={i} className="meta">
        <span title={ranker.model_id ?? "model not recorded"}><Tag>{ranker.name ?? "ranker"} {ranker.state ?? "state not recorded"}</Tag></span>
        {" "}<span className="mono">{ranker.model_id ?? "model not recorded"}</span>{ranker.reason ? ` · ${ranker.reason}` : ""}
      </li>)}
    </ul>}
  </>;
}

/** The lexical ranker; any other ranker that ran ("ok") is a dense model (MiniLM, CodeT5+). */
const LEXICAL_RANKER = "bm25";
export const DENSE_DEMO_NOTE = "Demo configuration: not the evaluated V2 configuration (BM25 only). Gate profile provisional.";

/** True when a semantic run used a dense ranker: only the opt-in dense worker image does that. */
export function ranDenseRankers(runs: SemanticRun[]): boolean {
  return runs.some((run) => run.rankers.some((r) => r.name !== LEXICAL_RANKER && r.state === "ok"));
}

function Suggestions({ view, runs }: { view: LinksView; runs: Resource<SemanticRun[]> }) {
  const byCriterion = runs.state === "ready" ? new Map(runs.data.map((run) => [run.criterion_id, run])) : new Map<string, SemanticRun>();
  return <>{view.criteria.map((crit) => {
    const run = byCriterion.get(crit.criterion_id);
    return <Disclosure key={crit.criterion_id} level={2} defaultOpen summary={<>
      <span className="cid">{crit.criterion_id}</span><span className="grow">{crit.text}</span>
      {runs.state === "ready" && <RunStatus run={run} />}
      {crit.candidates.length === 0 && <Tag tone="unknown">no match</Tag>}
    </>}>
      {run && <RunDetail run={run} />}
      {crit.source && <div><Tag tone="sage">{crit.source}</Tag></div>}
      {crit.candidates.length === 0
        ? <p className="note">No match: no candidates were ranked for this criterion.</p>
        : <div className="tablebox"><table className="sticky1">
          <caption className="sr-only">Unverified suggestions for {crit.criterion_id}, in the API's rank order</caption>
          <thead><tr><th scope="col">#</th><th scope="col">Function</th><th scope="col">Location</th><th scope="col">BM25 rank</th><th scope="col">Embedding rank</th><th scope="col">Fused score</th><th scope="col">Link</th></tr></thead>
          <tbody>{crit.candidates.map((c) => <tr key={`${c.rank}-${c.entity_id}`}>
            <td className="mono">{c.rank}</td>
            <td><span className="mono">{c.label}</span><div className="meta mono">{c.entity_id}</div></td>
            <td className="mono">{c.file ? `${c.file}${c.start_line ? `:${c.start_line}${c.end_line ? `–${c.end_line}` : ""}` : ""}` : "—"}</td>
            <td className="mono">{c.bm25_rank ?? "—"}</td>
            <td className="mono">{c.dense_rank ?? "—"}</td>
            <td className="mono">{c.fused_score}</td>
            <td><span className="row"><svg width="24" height="8" aria-hidden="true"><path className={`edge ${stateClass(c.state)}`} d="M0 4h24" /></svg>{c.state_label}</span></td>
          </tr>)}</tbody>
        </table></div>}
    </Disclosure>;
  })}</>;
}

/** /app/cases/:hash/links: GET .../links/view and .../semantic-runs, rendered as sent. */
export function LinksTab() {
  const { bundleHash } = useCase();
  const view = useResource((signal) => getLinksView(bundleHash, signal), bundleHash);
  const runs = useResource((signal) => getSemanticRuns(bundleHash, signal), bundleHash);
  if (view.state === "loading") return <p className="meta" role="status">Loading trace links…</p>;
  if (view.state === "error") return <ErrorNote error={view.error} />;
  const data = view.data;
  return <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
    <section className="card" aria-labelledby="map-h">
      <div className="between"><h2 id="map-h" style={{ fontSize: 17 }}>Requirement → changed code</h2>
        <span className="meta">{data.entities.length} changed {data.entities.length === 1 ? "function" : "functions"} · line style = how the link is known</span></div>
      <LinkMap view={data} />
      <Legend view={data} />
    </section>

    <section aria-labelledby="every-h">
      <h2 id="every-h" style={{ fontSize: 17, marginBottom: 10 }}>Every link and why</h2>
      <EveryLink view={data} />
    </section>

    <section aria-labelledby="sugg-h" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div className="between"><h2 id="sugg-h" style={{ fontSize: 17 }}>Suggestions per criterion</h2>
        <span className="row">{data.model_ids.map((m) => <Tag key={m}>{m}</Tag>)}<span className="meta">top {data.top_k}</span></span></div>
      {data.suggestions_are_unverified && <div className="unverified" role="note"><strong>UNVERIFIED</strong> Semantic suggestions rank which changed functions may match a criterion; they are never proof.</div>}
      {runs.state === "error" && <ErrorNote error={runs.error} />}
      {runs.state === "ready" && ranDenseRankers(runs.data) && <p className="note" role="note">{DENSE_DEMO_NOTE}</p>}
      {data.criteria.length === 0 ? <p className="note">No criteria are available for semantic suggestions.</p> : <Suggestions view={data} runs={runs} />}
    </section>

    {data.c9 && <section className="card" aria-labelledby="c9-h">
      <div className="between"><h2 id="c9-h" style={{ fontSize: 17 }}><span className="cid">{data.c9.case}</span> {data.c9.name}</h2>
        <Tag tone={tagTone(data.c9.tone)}>{data.c9.outcome_label} · {data.c9.severity_label}</Tag></div>
      <p style={{ margin: "8px 0 0" }}>{data.c9.message}</p>
    </section>}
  </div>;
}
