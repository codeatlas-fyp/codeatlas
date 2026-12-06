import { replayJsonPath } from "../../api/endpoints";
import type { CaseView, ReplayOutcome } from "../../api/types";
import { useCase } from "../../app/caseContext";
import { replayState } from "../../app/replay";
import { ErrorNote } from "../../ui/ErrorNote";
import { HashGroups } from "../../ui/HashGroups";
import { Stamp } from "../../ui/Stamp";

// Wording below is the classic replay page's (templates/replay.html).

function title(o: ReplayOutcome): string {
  if (o.match) return "MATCH: same verdict, same hash";
  if (o.refused) return "REFUSED: the stored files fail their integrity check";
  return "MISMATCH: recomputing gives a different verdict";
}

type StepState = "ok" | "fail" | "skip";

export function replaySteps(o: ReplayOutcome): { title: string; detail: string; state: StepState }[] {
  return [
    { title: "Load the stored bundle and check its hash", state: o.refused ? "fail" : "ok",
      detail: o.refused ? `Failed: ${o.message}` : "SHA-256 of the canonical bytes equals the folder name" },
    { title: "Re-run every rule offline", state: o.refused ? "skip" : "ok",
      detail: o.refused ? "Skipped: the evidence cannot be trusted" : "Same rules, same evidence, no Jira or GitHub calls" },
    { title: "Compare verdict hashes", state: o.refused ? "skip" : o.match ? "ok" : "fail",
      detail: o.refused ? "Skipped" : o.match ? "Stored and recomputed are identical" : "They differ" },
  ];
}

const STEP_MARK: Record<StepState, string> = { ok: "✓ done", fail: "✕ failed", skip: "– skipped" };

function Facts({ bundleHash, view }: { bundleHash: string; view: CaseView | null }) {
  return <section className="card" aria-labelledby="facts-h">
    <h2 id="facts-h" style={{ fontSize: 15 }}>Facts</h2>
    <div className="tablebox"><table className="facts"><tbody>
      <tr><th scope="row">Bundle hash</th><td className="mono">{bundleHash}</td></tr>
      {view && <>
        <tr><th scope="row">Ruleset</th><td className="mono">{view.ruleset_version}</td></tr>
        <tr><th scope="row">Schema · CodeAtlas</th><td className="mono">v{view.bundle_schema_version} · {view.codeatlas_version}</td></tr>
        <tr><th scope="row">Models (frozen)</th><td className="mono">{view.model_ids.join(", ") || "none"}</td></tr>
        <tr><th scope="row">Extractors</th><td className="mono">{view.extractor_versions.map((e) => `${e.name} ${e.value}`).join(" · ")}</td></tr>
      </>}
      <tr><th scope="row">Raw JSON</th><td><a className="mono" href={replayJsonPath(bundleHash)}>{replayJsonPath(bundleHash)}</a></td></tr>
    </tbody></table></div>
  </section>;
}

/** /app/cases/:hash/replay: GET /api/cases/{hash}/replay, shown as the API reports it. */
export function ReplayTab() {
  const { bundleHash, view, replay, rerunReplay } = useCase();
  if (replay.state === "loading") return <p className="meta" role="status">Replaying the stored bundle…</p>;
  if (replay.state === "error") return <ErrorNote error={replay.error} />;
  const o = replay.data;
  const state = replayState(o);
  const caseView = view.state === "ready" ? view.data : null;
  const hasHashes = Boolean(o.stored_verdict_hash && o.recomputed_verdict_hash);
  return <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
    <section className="card" aria-labelledby="replay-h" aria-live="polite">
      <div className="between">
        <div><div className="eyebrow">{o.refused ? "Replay refused" : "Replay result"}</div><h2 id="replay-h" style={{ marginTop: 4 }}>{title(o)}</h2></div>
        <Stamp label={state.label} tone={state.tone} size="lg" />
      </div>
      <p>{o.match
        ? `Recomputing from the frozen evidence gives exactly the stored verdict${caseView ? ` (${caseView.verdict})` : ""}. Nothing was fetched from Jira or GitHub.`
        : o.message}</p>
      <button type="button" className="btn ghost" onClick={rerunReplay}>Run replay again</button>
      <ol className="hero3" aria-label="What replay does">
        {replaySteps(o).map((step, index) => <li key={step.title} className={`hstep ${step.state}`}>
          <small>STEP {index + 1} · {STEP_MARK[step.state]}</small><strong>{step.title}</strong><div className="meta">{step.detail}</div>
        </li>)}
      </ol>
    </section>

    {hasHashes
      ? <div className="grid2">
        <section className="card" aria-label="Stored verdict hash"><h3>Stored</h3><p className="meta">SHA-256 over the canonical verdict. Every group must match.</p>
          <HashGroups value={o.stored_verdict_hash as string} compareTo={o.recomputed_verdict_hash as string} label="Stored verdict hash" /></section>
        <section className="card" aria-label="Recomputed verdict hash"><h3>Recomputed just now</h3><p className="meta">Groups that differ are marked.</p>
          <HashGroups value={o.recomputed_verdict_hash as string} compareTo={o.stored_verdict_hash as string} label="Recomputed verdict hash" /></section>
      </div>
      : <p className="note">No verdict was recomputed, because the stored files did not prove their identity. This is what protects every verdict on this site from silent edits.</p>}

    {o.limitations.length > 0 && <section className="card" aria-labelledby="lim-h"><h2 id="lim-h" style={{ fontSize: 15 }}>Limitations</h2>
      <ul>{o.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul></section>}

    <Facts bundleHash={bundleHash} view={caseView} />

    <section className="card" aria-labelledby="cli-h">
      <h2 id="cli-h" style={{ fontSize: 15 }}>Same check from the CLI</h2>
      <div className="code"><span>$ uv run codeatlas replay bundles/{bundleHash.slice(0, 8)}…</span>
        <span>{o.match ? "match       yes" : o.refused ? "error (ReplayMismatchError), exit 5" : "verdict_hash differs, exit 5"}</span></div>
    </section>
  </div>;
}
