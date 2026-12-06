import { useState } from "react";
import { Link } from "react-router";
import { getEvaluationStages, listJobs } from "../api/endpoints";
import type { EvaluationJob } from "../api/types";
import { formatUtc, shortHash } from "../app/format";
import { PageHeader } from "../app/PageHeader";
import { useResource } from "../hooks/useResource";
import { EmptyState } from "../ui/EmptyState";
import { ErrorNote } from "../ui/ErrorNote";
import { Stamp } from "../ui/Stamp";
import { Tag } from "../ui/Tag";
import { compareEvaluationsHref, previousEvaluation } from "./EvaluationComparePage";
import { stageLabel } from "./OverviewPage";

/** Link to Compare for two stored cases. */
export function compareHref(a: string, b: string): string {
  return `/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`;
}

function JobRow({ job, previous, stageText, selected, toggle }: { job: EvaluationJob; previous: EvaluationJob | null; stageText: string; selected: boolean; toggle: () => void }) {
  return <tr>
    <td>{job.bundle_hash
      ? <input type="checkbox" checked={selected} onChange={toggle} aria-label={`Select PR #${job.pull_request_number} from ${formatUtc(job.created_at)} for compare`} />
      : <span className="sr-only">No case to compare</span>}</td>
    <td><span className="mono">{job.repository} · PR #{job.pull_request_number}</span><div className="meta mono">{shortHash(job.id, 8)}</div></td>
    <td><Tag>{job.status}</Tag><div className="meta">attempt {job.attempt}</div></td>
    <td>{stageText}</td>
    <td className="mono">{formatUtc(job.created_at)}{job.completed_at && <div className="meta">done {formatUtc(job.completed_at)}</div>}</td>
    <td>{job.safe_error_code
      ? <><Tag tone="fail">{job.safe_error_code}</Tag>{job.error && <div className="meta">{job.error}</div>}</>
      : job.verdict ? <Stamp label={job.verdict} /> : <span className="missing">none yet</span>}</td>
    <td><div className="row">
      <Link to={`/evaluations/${encodeURIComponent(job.id)}`} aria-label={`Run of PR #${job.pull_request_number}, ${formatUtc(job.created_at)}`}>Run</Link>
      {job.bundle_hash && <Link to={`/cases/${encodeURIComponent(job.bundle_hash)}`} aria-label={`Case of PR #${job.pull_request_number}, ${formatUtc(job.created_at)}`}>Case</Link>}
      {previous && <Link to={compareEvaluationsHref(previous.id, job.id)} aria-label={`Compare PR #${job.pull_request_number} from ${formatUtc(job.created_at)} with the previous run`}>Compare with previous run</Link>}
    </div></td>
  </tr>;
}

/** /app/evaluations: GET /api/evaluations (newest first, as the API lists them). */
export function EvaluationsPage() {
  const jobs = useResource(listJobs, "jobs");
  const stages = useResource(getEvaluationStages, "evaluation-stages");
  const [selected, setSelected] = useState<string[]>([]);
  const toggle = (hash: string) => setSelected((current) =>
    current.includes(hash) ? current.filter((h) => h !== hash) : [...current, hash].slice(-2));
  const ready = selected.length === 2;
  return <>
    <PageHeader eyebrow="History" title="Evaluations" sub="Every evaluation, newest first. Open one for its stages, or select two to compare their cases."
      actions={<>
        {ready ? <Link className="btn ghost" to={compareHref(selected[0], selected[1])}>Compare 2 selected</Link>
          : <span className="meta" aria-live="polite">Select two finished evaluations to compare ({selected.length}/2)</span>}
        <Link className="btn" to="/evaluate">New evaluation</Link>
      </>} />
    {jobs.state === "loading" && <p className="meta" role="status">Loading evaluations…</p>}
    {jobs.state === "error" && <ErrorNote error={jobs.error} />}
    {jobs.state === "ready" && (jobs.data.length === 0
      ? <EmptyState title="No evaluations yet" actions={<Link className="btn" to="/evaluate">Evaluate a pull request</Link>}>Start one from Evaluate; it appears here with its stages.</EmptyState>
      : <div className="card" style={{ padding: "8px 10px" }}><div className="tablebox"><table>
        <caption className="sr-only">Evaluations, newest first</caption>
        <thead><tr><th scope="col"><span className="sr-only">Select</span></th><th scope="col">Pull request</th><th scope="col">Status</th><th scope="col">Stage</th><th scope="col">Submitted</th><th scope="col">Result</th><th scope="col">Open</th></tr></thead>
        <tbody>{jobs.data.map((job) => <JobRow key={job.id} job={job} previous={previousEvaluation(jobs.data, job)} stageText={stageLabel(stages, job.stage)}
          selected={job.bundle_hash !== null && selected.includes(job.bundle_hash)} toggle={() => job.bundle_hash && toggle(job.bundle_hash)} />)}</tbody>
      </table></div></div>)}
  </>;
}
