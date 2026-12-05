import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { request as api } from "../../api/client";
import { GraphVisualization } from "./GraphVisualization";
import { evaluationRequest, findingLabel } from "./helpers";
import { ProfileSelect } from "./ProfileSelect";
import { SemanticProvenance } from "./SemanticProvenance";
import type { Comparison, EvaluationProfile, Graph, Job, JiraProject, ProfileList, Project, PullRequest, Replay, Repository, Result, Semantic, Setup } from "./types";
import "./workspace.css";

/**
 * The existing evaluation workspace (formerly `App` in src/main.tsx), kept working
 * inside the new shell until F2 to F4 replace it screen by screen.
 * Changes from the original: requests go through api/client.ts, the old second
 * sidebar is now an in-page link row (the shell has the main sidebar), and its links
 * open /app screens (/app/connections, /app/cases/<hash>) instead of classic pages.
 */
export function Workspace() {
  const [setup, setSetup] = useState<Setup | null>(null);
  const [projects, setProjects] = useState<JiraProject[]>([]);
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [project, setProject] = useState("");
  const [repository, setRepository] = useState("");
  const [saved, setSaved] = useState(false);
  const [prs, setPrs] = useState<PullRequest[]>([]);
  const [pr, setPr] = useState("");
  const [profiles, setProfiles] = useState<EvaluationProfile[]>([]);
  const [profileId, setProfileId] = useState("");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [selected, setSelected] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [graph, setGraph] = useState<Graph | null>(null);
  const [semantic, setSemantic] = useState<Semantic[] | null>(null);
  const [replay, setReplay] = useState<Replay | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [before, setBefore] = useState("");
  const [after, setAfter] = useState("");
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [comparing, setComparing] = useState(false);

  const loadHistory = useCallback(async () => setJobs(await api<Job[]>("/api/evaluations")), []);
  useEffect(() => {
    async function load() {
      try {
        const state = await api<Setup>("/api/setup");
        setSetup(state);
        if (state.project) { setProject(state.project.jira_project); setRepository(state.project.github_repository); setSaved(true); }
        await loadHistory();
        try { setProfiles((await api<ProfileList>("/api/evaluation-profiles")).profiles); } catch { setProfiles([]); }
        const [jira, repos] = await Promise.all([api<JiraProject[]>("/api/jira/projects"), api<Repository[]>("/api/github/repositories")]);
        setProjects(jira); setRepositories(repos);
      } catch (e) { setError(e instanceof Error ? e.message : "Could not load setup."); }
    }
    void load();
  }, [loadHistory]);
  useEffect(() => {
    if (!saved || !repository.includes("/")) { setPrs([]); return; }
    let stopped = false;
    setPrs([]);
    const [owner, name] = repository.split("/");
    api<PullRequest[]>(`/api/github/repositories/${encodeURIComponent(owner)}/${encodeURIComponent(name)}/pull-requests`)
      .then((items) => { if (!stopped) setPrs(items); })
      .catch((e: Error) => { if (!stopped) setError(e.message); });
    return () => { stopped = true; };
  }, [repository, saved]);
  useEffect(() => {
    if (!selected) return;
    let stopped = false;
    async function poll() {
      try {
        const job = await api<Job>(`/api/evaluations/${encodeURIComponent(selected)}`);
        await loadHistory();
        if (job.status === "succeeded") {
          const data = await api<Result>(`/api/evaluations/${encodeURIComponent(selected)}/case`);
          const hash = encodeURIComponent(data.bundle_hash);
          if (!stopped) setResult(data);
          const [g, s, r] = await Promise.allSettled([api<Graph>(`/api/cases/${hash}/graph`), api<Semantic[]>(`/api/cases/${hash}/semantic-runs`), api<Replay>(`/api/cases/${hash}/replay`)]);
          if (!stopped) {
            if (g.status === "fulfilled") setGraph(g.value);
            if (s.status === "fulfilled") setSemantic(s.value);
            if (r.status === "fulfilled") setReplay(r.value);
            if ([g, s, r].some((item) => item.status === "rejected")) setError("Some evidence views could not be loaded. The verdict remains available.");
          }
        } else if (job.status !== "failed" && !stopped) window.setTimeout(() => { if (!stopped) void poll(); }, 1800);
      } catch (e) { if (!stopped) setError(e instanceof Error ? e.message : "Could not load evaluation."); }
    }
    setResult(null); setGraph(null); setSemantic(null); setReplay(null); void poll();
    return () => { stopped = true; };
  }, [selected, loadHistory]);

  async function saveProject() {
    setBusy(true); setError("");
    try { await api<Project>("/api/project-config", { method: "PUT", body: { jira_project: project, github_repository: repository } }); setSaved(true); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not save project."); }
    finally { setBusy(false); }
  }
  async function submit() {
    setBusy(true); setError("");
    try { const job = await api<{ id: string }>("/api/evaluations", { method: "POST", body: evaluationRequest(Number(pr), profileId) }); setSelected(job.id); await loadHistory(); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not submit evaluation."); }
    finally { setBusy(false); }
  }
  async function compare() {
    setComparing(true); setComparison(null); setError("");
    try { setComparison(await api<Comparison>(`/api/evaluations/compare?before=${encodeURIComponent(before)}&after=${encodeURIComponent(after)}`)); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not compare evaluations."); }
    finally { setComparing(false); }
  }
  const active = jobs.find((job) => job.id === selected);
  const completed = jobs.filter((job) => job.status === "succeeded");
  return <div className="ws" id="top">
    <header className="ws-head"><div><p className="eyebrow">CODEATLAS / WORKSPACE</p><h1>Evaluations</h1><p className="sub">Review changes against frozen evidence and the effective policy.</p></div><a className="btn ghost" href="/classic">Classic view ↗</a></header>
    <nav className="ws-nav" aria-label="Workspace navigation"><a href="#start">New evaluation</a><a href="#history">History</a><a href="#compare">Compare</a>{result && <a href="#evidence">Evidence</a>}<Link to="/connections">Connections</Link></nav>
    {error && <p className="notice error" role="alert">{error}</p>}
    <section className="card" id="start"><div className="section-head"><div><h2>Start an evaluation</h2><p>Select a configured Jira project and GitHub repository.</p></div><span className="tag">{setup ? `${setup.source_mode} mode` : "Loading"}</span></div>
      <div className="form-grid"><label>Jira project<select value={project} onChange={(e) => { setProject(e.target.value); setSaved(false); setPr(""); }}><option value="">Select project</option>{projects.map((p) => <option key={p.key} value={p.key}>{p.name} ({p.key})</option>)}</select></label>
      <label>Repository<select value={repository} onChange={(e) => { setRepository(e.target.value); setSaved(false); setPr(""); }}><option value="">Select repository</option>{repositories.map((r) => <option key={r.full_name}>{r.full_name}</option>)}</select></label>
      <button disabled={busy || !project || !repository || saved} onClick={() => void saveProject()}>Save selection</button></div>
      <div className="form-grid"><label>Pull request<select value={pr} disabled={!saved} onChange={(e) => setPr(e.target.value)}><option value="">{saved ? "Select pull request" : "Save selection first"}</option>{prs.map((p) => <option key={p.number} value={p.number}>#{p.number} · {p.title} · {p.author}</option>)}</select></label><ProfileSelect profiles={profiles} value={profileId} onChange={setProfileId} /><button disabled={busy || !saved || !pr} onClick={() => void submit()}>Evaluate</button></div>
    </section>
    <div className="columns"><section className="card" id="history"><div className="section-head"><h2>History</h2><button className="secondary" onClick={() => void loadHistory().catch((e: Error) => setError(e.message))}>Refresh</button></div>{jobs.length === 0 ? <p>No evaluations yet.</p> : <ul className="history">{jobs.map((job) => <li key={job.id}><button className="history-button" onClick={() => setSelected(job.id)}><strong>{job.repository} · #{job.pull_request_number}</strong><span>{job.status} · {job.verdict || job.stage}</span></button></li>)}</ul>}</section>
      <section className="card" aria-live="polite"><h2>Evaluation detail</h2>{!selected ? <p>Select an evaluation to inspect its progress and evidence.</p> : <><p><strong>{active?.status || "Loading"}</strong> · {active?.stage}</p>{active?.error && <p className="error">{active.error}</p>}{!!active?.events?.length && <details><summary>Stage history ({active.events.length})</summary><ol>{active.events.map((event) => <li key={event.id}>{event.message} <small>{event.at}</small></li>)}</ol></details>}</>}</section></div>
    <section className="card" id="compare"><h2>Compare evaluations</h2><p>Choose an earlier and a later completed evaluation. Missing evidence is not treated as a resolution.</p>
      {completed.length < 2 ? <p>At least two completed evaluations are needed.</p> : <div className="form-grid">
        <label>Before<select value={before} onChange={(e) => { setBefore(e.target.value); setComparison(null); }}><option value="">Select evaluation</option>{completed.map((job) => <option key={job.id} value={job.id}>{job.repository} · #{job.pull_request_number} · {job.verdict} · {job.created_at} · {job.id.slice(0, 8)}</option>)}</select></label>
        <label>After<select value={after} onChange={(e) => { setAfter(e.target.value); setComparison(null); }}><option value="">Select evaluation</option>{completed.map((job) => <option key={job.id} value={job.id}>{job.repository} · #{job.pull_request_number} · {job.verdict} · {job.created_at} · {job.id.slice(0, 8)}</option>)}</select></label>
        <button disabled={!before || !after || before === after || comparing} onClick={() => void compare()}>{comparing ? "Comparing…" : "Compare"}</button></div>}
      {comparison && <div aria-live="polite"><p className="notice">{comparison.directly_comparable ? "Matching recorded context." : "Not directly equivalent: " + comparison.limitations.join(" ")}</p>
        <div className="columns">{[comparison.before, comparison.after].map((side, index) => <div key={index}><h3>{index ? "After" : "Before"}: {side.verdict}</h3><p>{side.repo} · PR #{side.pr_number} · {side.source_mode || "source mode not recorded"}</p><p>Policy: {side.policy_source || "source not recorded"} · {side.policy_hash.slice(0, 12)}</p><p>Identity map: {side.identity_map_source || "source not recorded"} · {(side.identity_hash ?? "").slice(0, 12)}</p><p>Base {side.base_sha.slice(0, 12)} · head {side.head_sha.slice(0, 12)} · merge base {side.merge_base_sha.slice(0, 12)}</p><p>Cutoff {side.cutoff} · {side.ruleset_version}</p><p>Graph: {side.graph.entities} recorded entities, {side.graph.edges} edges. Semantic: {side.semantic.criteria} criteria, {side.semantic.candidates} candidates.</p><button className="secondary" onClick={() => setSelected(side.evaluation_id)}>Open {index ? "after" : "before"} evaluation</button></div>)}</div>
        <h3>Findings</h3><ul className="checks">{comparison.findings.map((finding) => <li key={finding.case}><strong>{finding.case} · {findingLabel(finding.change)}</strong><p>Before: {finding.before ? `${finding.before.outcome} · ${finding.before.severity} (${finding.before.message})` : "not recorded"}</p><p>After: {finding.after ? `${finding.after.outcome} · ${finding.after.severity} (${finding.after.message})` : "not recorded"}</p></li>)}</ul><p>{comparison.graph_note}</p><p>{comparison.semantic_note}</p></div>}
    </section>
    {result && <section className="card" id="evidence"><div className="section-head"><div><p className="eyebrow">FROZEN BUNDLE</p><h2>Verdict: {result.verdict.value}</h2></div><Link to={`/cases/${encodeURIComponent(result.bundle_hash)}`}>Open detailed evidence</Link></div><SemanticProvenance checks={result.verdict.results} rulesetVersion={result.verdict.ruleset_version} /><p>Policy source: {result.bundle.policy_source || "Not recorded"}</p><p>Identity map source: {result.bundle.identity_map_source || "Not recorded"}</p><p>Replay: {replay ? (replay.refused ? "Refused" : replay.match ? "Match" : "Mismatch") : "Not loaded"}</p>{replay?.limitations.map((note) => <p key={note}>{note}</p>)}
      <ul className="checks">{result.verdict.results.map((check) => <li key={check.case}><strong>{check.case} · {check.outcome}</strong><p>{check.message}</p><small>{check.evidence_ids.join(", ") || "No evidence references"}</small></li>)}</ul>
      {result.collection_notes.map((note) => <p key={note} className="notice">{note}</p>)}
      <h3>Graph evidence</h3><p>{graph ? `${graph.status} · ${graph.nodes.length} nodes · ${graph.edges.length} edges` : "Not loaded"}</p>{graph?.limitations.map((note) => <p key={note}>{note}</p>)}{graph && <GraphVisualization graph={graph} />}<ul>{graph?.edges.slice(0, 25).map((edge) => <li key={edge.id}>{edge.kind}: {edge.src} → {edge.dst} · {edge.confident === null ? "confidence unavailable" : edge.confident ? "confident static resolution" : "uncertain static resolution"}</li>)}</ul>{graph && graph.edges.length > 25 && <details><summary>Show the remaining {graph.edges.length - 25} recorded edges</summary><ul>{graph.edges.slice(25).map((edge) => <li key={edge.id}>{edge.kind}: {edge.src} → {edge.dst} · {edge.confident === null ? "confidence unavailable" : edge.confident ? "confident static resolution" : "uncertain static resolution"}</li>)}</ul></details>}
      <h3>Semantic suggestions</h3>{semantic === null && <p>Not loaded.</p>}{semantic?.length === 0 && <p>No criteria are available.</p>}{semantic?.map((run) => <div key={run.criterion_id}><strong>{run.criterion_id} · {run.status}</strong><p>{run.reason}</p>{run.rankers?.map((ranker) => <p key={ranker.name}>{ranker.name} · {ranker.state} · {ranker.model_id}{ranker.reason ? ` · ${ranker.reason}` : ""}</p>)}<ul>{run.candidates.map((candidate) => <li key={`${candidate.rank}-${candidate.entity_id}`}>#{candidate.rank} {candidate.entity_id} · {candidate.accepted === null ? "acceptance not recorded" : candidate.accepted ? "accepted" : "not accepted"}</li>)}</ul></div>)}
    </section>}
  </div>;
}
