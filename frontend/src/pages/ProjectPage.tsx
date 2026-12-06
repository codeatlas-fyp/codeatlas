import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { getSetup, listJiraProjects, listRepositories, saveProject } from "../api/endpoints";
import type { ConnectionState } from "../api/types";
import { PageHeader } from "../app/PageHeader";
import { isFixtureMode } from "../app/setup";
import { useResource } from "../hooks/useResource";
import { ErrorNote } from "../ui/ErrorNote";
import { Tag } from "../ui/Tag";

type Outcome = { kind: "ok"; text: string } | { kind: "error"; error: unknown } | { kind: "busy" } | null;

function ConnectFirst({ jira, github }: { jira: ConnectionState; github: ConnectionState }) {
  const state = (name: string, c: ConnectionState) => `${name}.connected: ${String(c.connected)}${c.mode ? ` (${c.mode})` : ""}`;
  return <section className="card" aria-labelledby="connect-h" style={{ maxWidth: 720 }}>
    <h2 id="connect-h" style={{ fontSize: 17 }}>Connect Jira and GitHub first</h2>
    <p>The project is chosen from the Jira projects and repositories these connections can read.</p>
    <Link className="btn" to="/connections">Open Connections</Link>
    <p className="meta mono" style={{ margin: "10px 0 0" }}>{state("jira", jira)} · {state("github", github)}</p>
  </section>;
}

/** /app/project: the connections in use, the Jira project and the repository, saved via PUT /api/project-config. */
export function ProjectPage() {
  const [version, setVersion] = useState(0);
  const setup = useResource(getSetup, `setup#${version}`);
  // The catalogs are read only once /api/setup has answered, and never in live mode while a
  // connection is missing: they would only fail (UI audit 3.6).
  const missing = setup.state === "ready" && !isFixtureMode(setup) && !(setup.data.jira.connected && setup.data.github.connected);
  const catalogs = setup.state !== "ready" ? "wait" : missing ? "skip" : "read";
  const projects = useResource((signal) => (catalogs === "read" ? listJiraProjects(signal) : new Promise<never>(() => {})), `jira-projects:${catalogs}`);
  const repositories = useResource((signal) => (catalogs === "read" ? listRepositories(signal) : new Promise<never>(() => {})), `repositories:${catalogs}`);
  const [jira, setJira] = useState("");
  const [repo, setRepo] = useState("");
  const [outcome, setOutcome] = useState<Outcome>(null);

  const saved = setup.state === "ready" ? setup.data.project : null;
  useEffect(() => {
    if (saved) { setJira((v) => v || saved.jira_project); setRepo((v) => v || saved.github_repository); }
  }, [saved]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setOutcome({ kind: "busy" });
    try {
      const result = await saveProject({ jira_project: jira, github_repository: repo });
      setOutcome({ kind: "ok", text: `Saved ${result.jira_project} and ${result.github_repository}.` });
      setVersion((v) => v + 1);
    } catch (error) {
      setOutcome({ kind: "error", error });
    }
  }

  const catalogsReady = projects.state === "ready" && repositories.state === "ready";
  return <>
    <PageHeader eyebrow="Settings" title="Project" sub="The one repository and Jira project this CodeAtlas evaluates." />
    {setup.state === "error" && <ErrorNote error={setup.error} />}
    {setup.state === "ready" && <section className="card" aria-labelledby="uses-h">
      <h2 id="uses-h" style={{ fontSize: 17 }}>Connections in use</h2>
      <div className="row" style={{ marginTop: 8 }}>
        <span>Jira: {setup.data.jira.display_name ? <strong>{setup.data.jira.display_name}</strong> : <span className="missing">not connected</span>}</span>
        <span>GitHub: {setup.data.github.display_name ? <strong>{setup.data.github.display_name}</strong> : <span className="missing">not connected</span>}</span>
        <Link to="/connections">Manage connections</Link>
      </div>
      <p className="meta" style={{ margin: "8px 0 0" }}>The API keeps one Jira and one GitHub connection; the project uses both.</p>
      {saved && <p style={{ margin: "8px 0 0" }}>Current project: <Tag tone="info">{saved.jira_project}</Tag> <span className="mono">{saved.github_repository}</span></p>}
    </section>}

    {missing && setup.state === "ready" && <ConnectFirst jira={setup.data.jira} github={setup.data.github} />}
    {!missing && <form className="card" style={{ maxWidth: 720 }} onSubmit={(e) => void submit(e)} aria-label="Project selection">
      {projects.state === "loading" || repositories.state === "loading" ? <p className="meta" role="status">Loading projects and repositories…</p> : null}
      {projects.state === "error" && <ErrorNote error={projects.error} />}
      {repositories.state === "error" && <ErrorNote error={repositories.error} />}
      {(projects.state === "error" || repositories.state === "error") && <p><Link to="/connections">Open Connections</Link> to connect or reconnect the accounts.</p>}
      <div className="field">
        <label htmlFor="pjira" style={{ fontWeight: 700 }}>Jira project</label>
        <select className="input" id="pjira" value={jira} onChange={(e) => setJira(e.target.value)} required disabled={projects.state !== "ready"}>
          <option value="">{projects.state === "ready" ? "Select a Jira project" : "Not available"}</option>
          {projects.state === "ready" && projects.data.map((p) => <option key={p.key} value={p.key}>{p.name} ({p.key})</option>)}
        </select>
      </div>
      <div className="field">
        <label htmlFor="prepo" style={{ fontWeight: 700 }}>Repository</label>
        <select className="input" id="prepo" value={repo} onChange={(e) => setRepo(e.target.value)} required disabled={repositories.state !== "ready"} aria-describedby="prepo-hint">
          <option value="">{repositories.state === "ready" ? "Select a repository" : "Not available"}</option>
          {repositories.state === "ready" && repositories.data.map((r) => <option key={r.full_name} value={r.full_name}>{r.full_name}</option>)}
        </select>
        <span className="hint" id="prepo-hint">Repositories the GitHub connection can read.</span>
      </div>
      <div className="row">
        <button type="submit" className="btn" disabled={!catalogsReady || !jira || !repo || outcome?.kind === "busy"}>Save project</button>
        {saved && <Link className="btn ghost" to="/evaluate">Evaluate a pull request</Link>}
      </div>
      <div aria-live="polite" style={{ marginTop: 10 }}>
        {outcome?.kind === "busy" && <p className="meta" role="status">Saving…</p>}
        {outcome?.kind === "ok" && <p className="note" role="status">{outcome.text}</p>}
        {outcome?.kind === "error" && <ErrorNote error={outcome.error} />}
      </div>
    </form>}
    <p className="meta">One project at a time. Several projects, users and roles are out of scope.</p>
  </>;
}
