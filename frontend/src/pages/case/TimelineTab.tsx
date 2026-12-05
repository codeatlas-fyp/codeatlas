import { useState } from "react";
import { Link, useParams } from "react-router";
import { getRequirementView } from "../../api/endpoints";
import type { RequirementView } from "../../api/types";
import { formatUtc } from "../../app/format";
import { useResource } from "../../hooks/useResource";
import { ErrorPage } from "../../ui/ErrorPage";
import { Tag } from "../../ui/Tag";
import { toneOf } from "../../ui/tone";

type Event = RequirementView["events"][number];

/** Events grouped under the API's version bands; events outside every band are listed last. */
export function groupByBand(view: RequirementView): { label: string | null; approved: boolean | null; events: Event[] }[] {
  const inBand = new Set<number>();
  const groups = view.bands.map((band) => {
    const events = view.events.filter((e) => e.index >= band.first_event_index && e.index <= band.last_event_index);
    events.forEach((e) => inBand.add(e.index));
    return { label: band.label, approved: band.approved, events };
  });
  const rest = view.events.filter((e) => !inBand.has(e.index));
  return rest.length ? [...groups, { label: null, approved: null, events: rest }] : groups;
}

function EventRow({ event }: { event: Event }) {
  return <tr className={event.problem ? "problem" : undefined}>
    <td className="mono nowrap">{event.at_label}</td>
    <td><Tag tone={event.problem ? "fail" : "muted"}>{event.kind_label}</Tag></td>
    <td><strong>{event.title}</strong>{event.detail && <div className="meta">{event.detail}</div>}</td>
    <td className="mono">{event.evidence_id ?? "—"}{event.problem && <> <Tag tone="fail">behind a violation</Tag></>}</td>
  </tr>;
}

function Events({ view }: { view: RequirementView }) {
  const [onlyProblems, setOnlyProblems] = useState(false);
  if (view.events.length === 0) {
    return <p className="note">No Jira or code events were collected for {view.key}. The history is missing, not empty.</p>;
  }
  const problems = view.events.filter((e) => e.problem).length;
  const kinds = [...new Map(view.events.map((e) => [e.kind, e.kind_label])).values()];
  return <>
    <div className="between">
      <p className="meta" style={{ margin: 0 }}>{view.events.length} events · UTC · {kinds.join(" · ")}</p>
      <label className="row meta"><input type="checkbox" checked={onlyProblems} onChange={(e) => setOnlyProblems(e.target.checked)} /> Only events behind a violation ({problems})</label>
    </div>
    {groupByBand(view).map((group, index) => {
      const events = onlyProblems ? group.events.filter((e) => e.problem) : group.events;
      return <section key={index} aria-label={group.label ?? "Events outside any version"}>
        <div className="band" style={{ margin: "10px 0 6px" }}>
          {group.label ?? "Outside any version"}
          {group.events.length > 0 && <span className="meta"> · events {group.events[0].index + 1}–{group.events[group.events.length - 1].index + 1}</span>}
        </div>
        {events.length === 0
          ? <p className="meta">No event in this version is behind a violation.</p>
          : <div className="tablebox"><table>
            <thead><tr><th scope="col">When</th><th scope="col">Type</th><th scope="col">What happened</th><th scope="col">Evidence</th></tr></thead>
            <tbody>{events.map((event) => <EventRow key={event.index} event={event} />)}</tbody>
          </table></div>}
      </section>;
    })}
  </>;
}

function Lifecycle({ view }: { view: RequirementView }) {
  const flagged = Object.entries(view.flagged_cases);
  return <section className="card" aria-labelledby="lc-h">
    <div className="between"><h2 id="lc-h" style={{ fontSize: 17 }}>Who did what, per version</h2>
      {flagged.length > 0 && <span className="row" aria-label="Checks flagged on this requirement">{flagged.map(([check, tone]) => <Tag key={check} tone={toneOf(tone)}>{check}</Tag>)}</span>}</div>
    <p className="meta">Anyone not in the reviewed identity map shows as Unresolved, never guessed.</p>
    {view.rows.length === 0
      ? <p className="note">No requirement versions were rebuilt for {view.key}.</p>
      : <div className="tablebox"><table>
        <thead><tr><th scope="col">Version</th><th scope="col">Requested by</th><th scope="col">Approved by</th><th scope="col">Priority</th><th scope="col">Assigned to</th><th scope="col">Wrote the code</th></tr></thead>
        <tbody>{view.rows.map((row) => <tr key={row.version_no}>
          <th scope="row"><span className="mono">v{row.version_no}</span>{row.current && <> <Tag tone="info">current</Tag></>}<div className="meta mono">{row.window}</div></th>
          <td>{row.requester}</td>
          <td>{row.approved_by.length ? row.approved_by.join(", ") : <strong style={{ color: "var(--fail)" }}>Not approved</strong>}</td>
          <td>{row.priority}<div className="meta">set by {row.priority_by}</div></td>
          <td>{row.assignee}</td>
          <td>{row.implementers.length
            ? row.implementers.map((person, i) => <span key={person.name}>{i > 0 && ", "}{person.resolved ? person.name : <><Tag tone="unknown">Unresolved</Tag> <span className="mono meta">{person.name}</span></>}</span>)
            : <span className="missing">no commits in this version</span>}</td>
        </tr>)}</tbody>
      </table></div>}
    {view.unresolved_note && <p className="note">{view.unresolved_note}</p>}
  </section>;
}

function HistoryProvenance({ view }: { view: RequirementView }) {
  if (!view.history_note && !view.history_provenance) return null;
  const p = view.history_provenance;
  return <section className="card" aria-labelledby="hp-h">
    <h2 id="hp-h" style={{ fontSize: 17 }}>History provenance</h2>
    {view.history_note && <p className="note">{view.history_note}</p>}
    {p && <div className="tablebox"><table className="facts"><tbody>
      <tr><th scope="row">Partial history</th><td>{p.partial_history ? "yes" : "no"}</td></tr>
      <tr><th scope="row">Author</th><td>{p.author}</td></tr>
      <tr><th scope="row">Fields</th><td>{p.fields.join(", ")}</td></tr>
      <tr><th scope="row">Time</th><td>{p.time}</td></tr>
    </tbody></table></div>}
  </section>;
}

function Criteria({ view }: { view: RequirementView }) {
  const hasDiff = view.diff.length > 0;
  return <section className="card" aria-labelledby="ac-h">
    <h2 id="ac-h" style={{ fontSize: 17 }}>Acceptance criteria{hasDiff && view.diff_title ? `: what changed ${view.diff_title}` : ""}</h2>
    {hasDiff && <div className="code" aria-label="Criteria changes">{view.diff.map((line, i) => <span key={i}>
      <span aria-hidden="true">{line.tag === "added" ? "+ " : line.tag === "removed" ? "− " : "  "}</span><span className="sr-only">{line.tag}: </span>{line.text}
    </span>)}</div>}
    {!hasDiff && view.criteria_now.length > 0 && <ul>{view.criteria_now.map((line) => <li key={line}>{line}</li>)}</ul>}
    {view.criteria.length > 0
      ? <div className="tablebox"><table>
        <thead><tr><th scope="col">Criterion</th><th scope="col">Text</th><th scope="col">Source</th><th scope="col">Cutoff</th><th scope="col">Text SHA-256</th><th scope="col">Timeline</th><th scope="col">Provenance</th></tr></thead>
        <tbody>{view.criteria.map((c) => <tr key={c.criterion_id}>
          <td className="mono">{c.criterion_id}<div className="meta">v{c.version_no}</div></td>
          <td>{c.text}{c.derived_from_description && <div><Tag>derived from the description</Tag></div>}</td>
          <td>{c.source ? <Tag tone="sage">{c.source}</Tag> : <span className="missing">not recorded</span>}</td>
          <td className="mono">{formatUtc(c.cutoff) ?? <span className="missing">not recorded</span>}</td>
          <td className="mono" title={c.text_sha256 ?? undefined}>{c.text_sha256 ? `${c.text_sha256.slice(0, 12)}…` : <span className="missing">not recorded</span>}</td>
          <td>{c.timeline_complete === false ? <Tag tone="unknown">not complete</Tag> : <span className="missing">not recorded</span>}</td>
          <td>{c.provenance ?? <span className="missing">not recorded</span>}</td>
        </tr>)}</tbody>
      </table></div>
      : !hasDiff && view.criteria_now.length === 0 && <p className="note">No acceptance criteria text for {view.key}.</p>}
  </section>;
}

/** /app/cases/:hash/requirements/:key: GET .../requirements/{key}/view, rendered as sent. */
export function TimelineTab() {
  const { hash = "", key = "" } = useParams();
  const view = useResource((signal) => getRequirementView(hash, key, signal), `${hash}/${key}`);
  if (view.state === "loading") return <p className="meta" role="status">Loading the {key} timeline…</p>;
  if (view.state === "error") {
    return <ErrorPage error={view.error} actions={<><Link className="btn" to={`/cases/${encodeURIComponent(hash)}`}>Back to the case overview</Link><Link className="btn ghost" to="/cases">All cases</Link></>} />;
  }
  const data = view.data;
  return <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
    <section className="card" aria-labelledby="tl-h">
      <h2 id="tl-h" style={{ fontSize: 17 }}>{data.key}: what happened, in order</h2>
      <Events view={data} />
    </section>
    <HistoryProvenance view={data} />
    <Lifecycle view={data} />
    <Criteria view={data} />
  </div>;
}
