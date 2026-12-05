import { useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { getSetup, saveConnection, validateConnection, type Provider } from "../api/endpoints";
import type { ConnectionState } from "../api/types";
import { formatUtc } from "../app/format";
import { PageHeader } from "../app/PageHeader";
import { useResource } from "../hooks/useResource";
import { ErrorNote } from "../ui/ErrorNote";
import { Tag } from "../ui/Tag";

interface Field { name: string; label: string; type: string; autoComplete: string; placeholder?: string; secret?: boolean; hint?: string }

/** Same fields as the classic setup page (setup.html and static/app.js). */
const FORMS: Record<Provider, { title: string; sub: string; fields: Field[] }> = {
  jira: {
    title: "Jira Cloud",
    sub: "Read-only access to projects, issues, changelogs, and policy groups.",
    fields: [
      { name: "base_url", label: "Site URL", type: "url", autoComplete: "url", placeholder: "https://example.atlassian.net" },
      { name: "email", label: "Account email", type: "email", autoComplete: "username" },
      { name: "api_token", label: "API token", type: "password", autoComplete: "new-password", secret: true, hint: "Sent once, then cleared from this form. Never shown again." },
    ],
  },
  github: {
    title: "GitHub",
    sub: "Use a read-only token that can access the repositories you want to evaluate.",
    fields: [
      { name: "personal_access_token", label: "Personal access token", type: "password", autoComplete: "new-password", secret: true, hint: "Sent once, then cleared from this form. Never shown again." },
    ],
  },
};

type Outcome = { kind: "ok"; text: string } | { kind: "error"; error: unknown } | { kind: "busy"; text: string } | null;

function Status({ state }: { state: ConnectionState }) {
  return <div className="row" style={{ marginBottom: 10 }}>
    <Tag tone={state.connected ? "pass" : "muted"}>{state.connected ? "connected" : "not connected"}</Tag>
    {state.mode && <Tag>{state.mode}</Tag>}
    {state.display_name && <span>Connected as <strong>{state.display_name}</strong></span>}
    {state.configuration?.base_url && <span className="mono meta">{state.configuration.base_url}</span>}
    {state.updated_at && <span className="meta">saved {formatUtc(state.updated_at)}</span>}
  </div>;
}

function ConnectionForm({ provider, onSaved }: { provider: Provider; onSaved: () => void }) {
  const form = useRef<HTMLFormElement>(null);
  const [outcome, setOutcome] = useState<Outcome>(null);
  const spec = FORMS[provider];

  /** Read the fields once, then clear every secret field so no token stays in the page. */
  function takeFields(): Record<string, string> {
    const element = form.current as HTMLFormElement;
    const values: Record<string, string> = {};
    for (const field of spec.fields) {
      const input = element.elements.namedItem(field.name) as HTMLInputElement;
      values[field.name] = input.value;
      if (field.secret) input.value = "";
    }
    return values;
  }

  async function run(event: FormEvent | null, save: boolean) {
    event?.preventDefault();
    if (!form.current?.reportValidity()) return;
    const body = takeFields();
    setOutcome({ kind: "busy", text: "Validating credentials…" });
    try {
      const checked = await validateConnection(provider, body);
      if (!save) { setOutcome({ kind: "ok", text: `Credentials are valid for ${checked.display_name}. Nothing was saved.` }); return; }
      const saved = await saveConnection(provider, body);
      setOutcome({ kind: "ok", text: `Connection validated and encrypted for storage as ${saved.display_name}.` });
      onSaved();
    } catch (error) {
      setOutcome({ kind: "error", error });
    }
  }

  const busy = outcome?.kind === "busy";
  return <form ref={form} onSubmit={(e) => void run(e, true)} aria-label={`${spec.title} credentials`} autoComplete="off">
    {spec.fields.map((field) => <div className="field" key={field.name}>
      <label htmlFor={`${provider}-${field.name}`} style={{ fontWeight: 700 }}>{field.label}</label>
      <input className="input" id={`${provider}-${field.name}`} name={field.name} type={field.type} autoComplete={field.autoComplete} placeholder={field.placeholder} required
        aria-describedby={field.hint ? `${provider}-${field.name}-hint` : undefined} />
      {field.hint && <span className="hint" id={`${provider}-${field.name}-hint`}>{field.hint}</span>}
    </div>)}
    <div className="row">
      <button type="button" className="btn ghost" disabled={busy} onClick={() => void run(null, false)}>Test connection</button>
      <button type="submit" className="btn" disabled={busy}>Validate and save {spec.title === "Jira Cloud" ? "Jira" : spec.title}</button>
    </div>
    <div aria-live="polite" style={{ marginTop: 10 }}>
      {outcome?.kind === "busy" && <p className="meta" role="status">{outcome.text}</p>}
      {outcome?.kind === "ok" && <p className="note" role="status">{outcome.text}</p>}
      {outcome?.kind === "error" && <ErrorNote error={outcome.error} />}
    </div>
  </form>;
}

/** /app/connections: GET /api/setup, plus the validate and save routes for Jira and GitHub. */
export function ConnectionsPage() {
  const [version, setVersion] = useState(0);
  const setup = useResource(getSetup, `setup#${version}`);
  const reload = () => setVersion((v) => v + 1);
  return <>
    <PageHeader eyebrow="Settings" title="Connections" sub="CodeAtlas reads Jira and GitHub. It never writes to either." />
    {setup.state === "loading" && <p className="meta" role="status">Loading connections…</p>}
    {setup.state === "error" && <ErrorNote error={setup.error} />}
    {setup.state === "ready" && <>
      {setup.data.source_mode === "fixtures" && <p className="note" role="note">Fixture mode: recorded sandbox data, no live Jira or GitHub calls. Credential forms are hidden; saving a project sets up the fixture connections.</p>}
      <div className="grid2">
        {(["jira", "github"] as const).map((provider) => <section key={provider} className="card" aria-labelledby={`${provider}-h`}>
          <h2 id={`${provider}-h`}>{FORMS[provider].title}</h2>
          <p className="sub" style={{ marginBottom: 10 }}>{FORMS[provider].sub}</p>
          <Status state={setup.data[provider]} />
          {setup.data.source_mode !== "fixtures" && <ConnectionForm provider={provider} onSaved={reload} />}
        </section>)}
      </div>
      <p className="meta">Saving new credentials replaces the connection. Tokens are encrypted on the server and never sent back, stored in the browser or logged. Next: <Link to="/project">choose the project</Link>.</p>
    </>}
  </>;
}
