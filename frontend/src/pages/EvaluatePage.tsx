import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router";
import { listProfiles, listPullRequests, submitEvaluation } from "../api/endpoints";
import type { PullRequest } from "../api/types";
import { PageHeader } from "../app/PageHeader";
import { isFixtureMode, useSetup } from "../app/setup";
import { useResource } from "../hooks/useResource";
import { EmptyState } from "../ui/EmptyState";
import { ErrorNote } from "../ui/ErrorNote";
import { safeHref } from "../ui/EvidenceChip";
import { Tag } from "../ui/Tag";

/** Shown on Evaluate when GET /api/setup reports fixture mode. */
export function FixtureEvaluateNote() {
  return <p className="note" role="note" style={{ marginBottom: 16 }}>
    Fixture mode can evaluate only the recorded sandbox pull requests. Real cases are frozen bundles: see <Link to="/cases">Cases</Link>.
  </p>;
}

/** A fresh key for one submit intent (one pull request and profile choice). */
export function newIdempotencyKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function PullRequestTable({ prs, selected, select }: { prs: PullRequest[]; selected: number | null; select: (n: number) => void }) {
  return <div className="tablebox"><table>
    <caption className="sr-only">Open pull requests</caption>
    <thead><tr><th scope="col"><span className="sr-only">Select</span></th><th scope="col">PR</th><th scope="col">Title</th><th scope="col">Author</th><th scope="col">Head → base</th><th scope="col">State</th></tr></thead>
    <tbody>{prs.map((pr) => {
      const href = safeHref(pr.html_url);
      return <tr key={pr.number}>
        <td><input type="radio" name="pr" className="radio" checked={selected === pr.number} onChange={() => select(pr.number)} aria-label={`Select PR #${pr.number}`} /></td>
        <td className="mono">{href ? <a href={href} target="_blank" rel="noopener noreferrer">#{pr.number}<span className="sr-only"> on GitHub (opens in a new tab)</span></a> : `#${pr.number}`}</td>
        <td><strong>{pr.title}</strong></td>
        <td>{pr.author}</td>
        <td className="mono">{pr.head_ref} → {pr.base_ref}<div className="meta">{pr.head_sha.slice(0, 8)}</div></td>
        <td><Tag tone="sage">{pr.state}</Tag></td>
      </tr>;
    })}</tbody>
  </table></div>;
}

/** /app/evaluate: pick an open pull request of the saved project, submit, then open its Run page. */
export function EvaluatePage() {
  const setup = useSetup();
  const navigate = useNavigate();
  const project = setup.state === "ready" ? setup.data.project : null;
  const [refresh, setRefresh] = useState(0);
  const prs = useResource((s) => (project ? listPullRequests(project.github_repository, s) : Promise.resolve([] as PullRequest[])), `${project?.github_repository ?? ""}#${refresh}`);
  const profiles = useResource(listProfiles, "profiles");
  const [selected, setSelected] = useState<number | null>(null);
  const [profileId, setProfileId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  // One key per intent: a new pull request or profile choice is a new intent.
  const key = useMemo(() => newIdempotencyKey(), [selected, profileId]);

  async function submit() {
    if (selected === null) return;
    setBusy(true); setError(null);
    try {
      const accepted = await submitEvaluation(profileId ? { pull_request_number: selected, profile_id: profileId } : { pull_request_number: selected }, key);
      navigate(`/evaluations/${encodeURIComponent(accepted.id)}`);
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  }

  const fixtures = isFixtureMode(setup);
  return <>
    <PageHeader eyebrow="New evaluation" title="Evaluate a pull request"
      sub="Pick one open pull request. CodeAtlas reads Jira and GitHub, freezes the evidence and stores a case." />
    {fixtures && <FixtureEvaluateNote />}
    {setup.state === "loading" && <p className="meta" role="status">Loading the project…</p>}
    {setup.state === "error" && <ErrorNote error={setup.error} />}
    {setup.state === "ready" && !project && <EmptyState title="No project yet" actions={<Link className="btn" to="/project">Choose a project</Link>}>Choose the Jira project and repository first.</EmptyState>}
    {project && <>
      <section className="card" aria-labelledby="proj-h">
        <div className="between"><h2 id="proj-h" style={{ fontSize: 17 }}>Project</h2><Link to="/project">Change project</Link></div>
        <div className="row"><span className="meta">Repository</span><span className="mono">{project.github_repository}</span><span className="meta">Jira project</span><span className="mono">{project.jira_project}</span>
          {fixtures && <Tag tone="sage">sandbox data</Tag>}</div>
      </section>
      <section className="card" aria-labelledby="prs-h">
        <div className="between"><h2 id="prs-h" style={{ fontSize: 17 }}>Open pull requests {prs.state === "ready" && <span className="count">{prs.data.length}</span>}</h2>
          <button type="button" className="btn ghost" onClick={() => { setSelected(null); setRefresh((n) => n + 1); }}>Refresh list</button></div>
        {prs.state === "loading" && <p className="meta" role="status">Loading pull requests…</p>}
        {prs.state === "error" && <><ErrorNote error={prs.error} /><p><Link to="/connections">Open Connections</Link> if the GitHub connection needs attention.</p></>}
        {prs.state === "ready" && (prs.data.length === 0
          ? <EmptyState title="No open pull requests">No open pull requests in {project.github_repository}.</EmptyState>
          : <PullRequestTable prs={prs.data} selected={selected} select={setSelected} />)}
        <div className="field" style={{ marginTop: 14, maxWidth: 520 }}>
          <label htmlFor="profile" style={{ fontWeight: 700 }}>Policy and identity profile</label>
          <select className="input" id="profile" value={profileId} onChange={(e) => setProfileId(e.target.value)} disabled={profiles.state !== "ready"}>
            {profiles.state === "ready"
              ? profiles.data.profiles.map((p) => <option key={p.id ?? ""} value={p.id ?? ""} disabled={!p.available}>
                {p.label}{p.id && p.available ? ` · ${p.people ?? 0} people · policy ${(p.policy_hash ?? "").slice(0, 12)}` : ""}{!p.available ? " · unavailable" : ""}
              </option>)
              : <option value="">{profiles.state === "loading" ? "Loading profiles…" : "Profiles are not available"}</option>}
          </select>
          {profiles.state === "ready" && profiles.data.error && <span className="hint">{profiles.data.error}</span>}
          {profiles.state === "error" && <ErrorNote error={profiles.error} />}
        </div>
        <div className="between" style={{ marginTop: 6 }}>
          <span className="meta">One click sends one request with an Idempotency-Key; clicking twice never starts two evaluations.</span>
          <button type="button" className="btn" disabled={selected === null || busy} onClick={() => void submit()}>{busy ? "Submitting…" : selected === null ? "Select a pull request" : `Evaluate PR #${selected}`}</button>
        </div>
        <div aria-live="polite">{error !== null && <ErrorNote error={error} />}</div>
      </section>
    </>}
  </>;
}
