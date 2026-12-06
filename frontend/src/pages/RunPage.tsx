import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { getEvaluation, getEvaluationStages, listJobs } from "../api/endpoints";
import type { EvaluationJob, EvaluationStages } from "../api/types";
import { useRefreshCasesFor } from "../app/cases";
import { formatUtc, shortHash } from "../app/format";
import { PageHeader } from "../app/PageHeader";
import { usePolling } from "../hooks/usePolling";
import { useResource, type Resource } from "../hooks/useResource";
import { ErrorNote } from "../ui/ErrorNote";
import { ErrorPage } from "../ui/ErrorPage";
import { Stamp } from "../ui/Stamp";
import { Stepper, type StepperStage } from "../ui/Stepper";
import { Tag } from "../ui/Tag";
import { compareEvaluationsHref, previousEvaluation } from "./EvaluationComparePage";
import { stageLabel } from "./OverviewPage";

/** Seconds without a worker before the page says so. */
export const WAITING_HINT_SECONDS = 20;

/** Finished: the API lists the status as terminal, or the job has a completion time. */
export function isTerminal(job: EvaluationJob, stages: Resource<EvaluationStages>): boolean {
  if (job.completed_at) return true;
  return stages.state === "ready" && stages.data.terminal_job_statuses.includes(job.status);
}

/**
 * Where each failure action (from GET /api/evaluation-stages) leads. Only navigation: no
 * endpoint retries or cancels a job, so the page never offers either.
 */
export const ACTION_LINKS: Record<string, { label: string; to: string }> = {
  reconnect_jira: { label: "Reconnect Jira", to: "/connections" },
  reconnect_github: { label: "Reconnect GitHub", to: "/connections" },
  check_repository: { label: "Check repository", to: "/project" },
  refresh_prs: { label: "Refresh pull requests", to: "/evaluate" },
  submit_again: { label: "Submit again", to: "/evaluate" },
};

export function failureAction(code: string, stages: EvaluationStages): { message: string; action: string } | null {
  const known = stages.failure_codes.find((f) => f.code === code) ?? stages.failure_codes.find((f) => f.code === stages.fallback_failure_code);
  return known ? { message: known.message, action: known.action } : null;
}

const clock = (iso: string | null) => (iso ? new Date(iso).toISOString().slice(11, 19) : "");
const seconds = (from: string | null, to: string | null) => (from && to ? Math.max(0, Math.round((Date.parse(to) - Date.parse(from)) / 1000)) : null);

function stepperStages(job: EvaluationJob, stages: EvaluationStages): StepperStage[] {
  return stages.stages.map((stage) => {
    const events = job.events.filter((e) => e.stage === stage.id);
    const last = events[events.length - 1];
    const started = events.find((e) => e.started_at)?.started_at ?? null;
    const ended = [...events].reverse().find((e) => e.ended_at)?.ended_at ?? null;
    const took = seconds(started, ended);
    return { id: stage.id, label: stage.label, detail: last?.message, time: last ? `${clock(last.at)}${took !== null ? ` · ${took} s` : ""}` : undefined };
  });
}

function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [active]);
  return now;
}

function Failure({ job, stages }: { job: EvaluationJob; stages: Resource<EvaluationStages> }) {
  if (!job.safe_error_code) return null;
  const known = stages.state === "ready" ? failureAction(job.safe_error_code, stages.data) : null;
  const link = known ? ACTION_LINKS[known.action] : undefined;
  return <section className="card" aria-labelledby="fail-h" role="alert">
    <div className="between"><h2 id="fail-h" style={{ fontSize: 17 }}>The evaluation failed</h2><Tag tone="fail">{job.safe_error_code}</Tag></div>
    <p>{job.error ?? known?.message}</p>
    {link && <Link className="btn ghost" to={link.to}>{link.label}</Link>}
  </section>;
}

/** "Compare with previous run" when the same PR has an earlier evaluation with a bundle. */
function PreviousRun({ job }: { job: EvaluationJob }) {
  const jobs = useResource(listJobs, `previous:${job.id}`);
  const previous = jobs.state === "ready" ? previousEvaluation(jobs.data, job) : null;
  return previous ? <Link className="btn ghost" to={compareEvaluationsHref(previous.id, job.id)}>Compare with previous run</Link> : null;
}

function RunBody({ job, stages }: { job: EvaluationJob; stages: Resource<EvaluationStages> }) {
  const done = isTerminal(job, stages);
  useRefreshCasesFor(job.bundle_hash, done);
  const waiting = !done && !job.started_at;
  const now = useNow(waiting);
  const waited = Math.round((now - Date.parse(job.created_at)) / 1000);
  const index = stages.state === "ready" ? stages.data.stages.findIndex((s) => s.id === job.stage) : -1;
  return <>
    <PageHeader
      crumbs={[{ label: "Evaluations", to: "/evaluations" }, { label: shortHash(job.id, 8), mono: true }]}
      eyebrow={`${job.repository} · PR #${job.pull_request_number}`}
      title={stageLabel(stages, job.stage)}
      sub={`${index >= 0 && stages.state === "ready" ? `Stage ${index + 1} of ${stages.data.stages.length} · ` : ""}attempt ${job.attempt} · submitted ${formatUtc(job.created_at)}${done ? ` · finished ${formatUtc(job.completed_at) ?? ""}` : ". This page updates by itself."}`}
      actions={<Tag>{job.status}</Tag>}
    />
    {waiting && waited >= WAITING_HINT_SECONDS && <p className="note" role="status">Waiting for a worker: no worker has picked up this evaluation for {waited} s. Check that the worker is running.</p>}
    <Failure job={job} stages={stages} />
    {job.bundle_hash && <section className="card between" aria-labelledby="result-h">
      <span className="row"><h2 id="result-h" style={{ fontSize: 17 }}>Result</h2>{job.verdict && <Stamp label={job.verdict} size="lg" />}<span className="mono meta">{shortHash(job.bundle_hash)}</span></span>
      <span className="row"><PreviousRun job={job} /><Link className="btn" to={`/cases/${encodeURIComponent(job.bundle_hash)}`}>View result</Link></span>
    </section>}
    <div className="grid2" style={{ gridTemplateColumns: "minmax(0,1.4fr) minmax(0,1fr)" }}>
      <section className="card" aria-labelledby="stages-h">
        <h2 id="stages-h" style={{ fontSize: 17 }}>Stages</h2>
        {stages.state === "loading" && <p className="meta" role="status">Loading stages…</p>}
        {stages.state === "error" && <ErrorNote error={stages.error} />}
        {stages.state === "ready" && <Stepper label="Evaluation stages" variant="list" stages={stepperStages(job, stages.data)}
          current={job.stage} failed={job.safe_error_code ? job.stage : null} complete={done && !job.safe_error_code} />}
      </section>
      <section className="card" aria-labelledby="log-h">
        <h2 id="log-h" style={{ fontSize: 17 }}>Event log <span className="count">{job.events.length}</span></h2>
        {job.events.length === 0 ? <p className="meta">No events yet.</p> : <div className="tablebox"><table>
          <thead><tr><th scope="col">Time (UTC)</th><th scope="col">Stage</th><th scope="col">Status</th><th scope="col">Message</th></tr></thead>
          <tbody>{[...job.events].reverse().map((e) => <tr key={e.id}>
            <td className="mono">{clock(e.at)}</td><td>{stageLabel(stages, e.stage)}</td><td><Tag>{e.status}</Tag></td><td>{e.message}</td>
          </tr>)}</tbody>
        </table></div>}
        <table className="facts" style={{ marginTop: 12 }}><tbody>
          <tr><th scope="row">Policy source</th><td>{job.policy_source ?? <span className="missing">not recorded</span>}</td></tr>
          <tr><th scope="row">Identity map source</th><td>{job.identity_map_source ?? <span className="missing">not recorded</span>}</td></tr>
          <tr><th scope="row">Head</th><td className="mono">{job.head_sha ? job.head_sha.slice(0, 12) : <span className="missing">not recorded</span>}</td></tr>
        </tbody></table>
      </section>
    </div>
  </>;
}

/** /app/evaluations/:id: GET /api/evaluations/{id}, polled until finished; stages from the API. */
export function RunPage() {
  const { id = "" } = useParams();
  const stages = useResource(getEvaluationStages, "evaluation-stages");
  const job = usePolling((signal) => getEvaluation(id, signal), id, (data) => isTerminal(data, stages));
  if (job.state === "loading") return <><PageHeader crumbs={[{ label: "Evaluations", to: "/evaluations" }, { label: shortHash(id, 8), mono: true }]} title="Evaluation run" /><p className="meta" role="status">Loading the evaluation…</p></>;
  if (job.state === "error") {
    return <ErrorPage error={job.error} actions={<><Link className="btn" to="/evaluations">All evaluations</Link><Link className="btn ghost" to="/evaluate">New evaluation</Link></>} />;
  }
  return <RunBody job={job.data} stages={stages} />;
}
