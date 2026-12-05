import { Link, useParams, useSearchParams } from "react-router";
import { PageHeader } from "../app/PageHeader";
import { isFixtureMode, useSetup } from "../app/setup";
import { shortHash } from "../app/format";
import { Workspace } from "../features/workspace/Workspace";
import { Placeholder } from "./Placeholder";

// Page headers use the wording of the approved mock-up. Bodies are placeholders
// until F2 to F5, except Evaluate, which keeps the existing working workspace.

/** Shown on Evaluate when GET /api/setup reports fixture mode. */
export function FixtureEvaluateNote() {
  return <p className="note" role="note" style={{ marginBottom: 16 }}>
    Fixture mode can evaluate only the recorded sandbox pull requests. Real cases are frozen bundles: see <Link to="/cases">Cases</Link>.
  </p>;
}

export function EvaluatePage() {
  const fixtures = isFixtureMode(useSetup());
  return <>
    {fixtures && <FixtureEvaluateNote />}
    <Workspace />
  </>;
}

export function EvaluationsPage() {
  return <>
    <PageHeader eyebrow="History" title="Evaluations" sub="Every evaluation, newest first. Open one for its stages, or select two to compare." />
    <Placeholder sources={["GET /api/evaluations"]} />
  </>;
}

export function RunPage() {
  const { id = "" } = useParams();
  return <>
    <PageHeader crumbs={[{ label: "Evaluations", to: "/evaluations" }, { label: shortHash(id, 8), mono: true }]} eyebrow="Evaluation" title="Run" sub="This page will update by itself while the evaluation runs." />
    <Placeholder sources={[`GET /api/evaluations/${id}`, "GET /api/evaluation-stages"]} />
  </>;
}

export function ComparePage() {
  const [params] = useSearchParams();
  const before = params.get("before") ?? "";
  const after = params.get("after") ?? "";
  return <>
    <PageHeader crumbs={[{ label: "Evaluations", to: "/evaluations" }, { label: "Compare" }]} eyebrow="Compare" title="Compare two evaluations" sub="Same pull request, evaluated twice. What changed between the two stored cases." />
    <Placeholder sources={["GET /api/evaluations/compare"]}>
      {before && after ? <>Before <span className="mono">{shortHash(before, 8)}</span> · after <span className="mono">{shortHash(after, 8)}</span>.</> : "Select two evaluations in History."}
    </Placeholder>
  </>;
}

export function CasesPage() {
  return <>
    <PageHeader eyebrow="Stored cases" title="Cases" sub="Every stored evaluation. Corrupt cases stay listed and are never hidden." />
    <Placeholder sources={["GET /api/cases"]} />
  </>;
}

export function CaseOverviewTab() {
  const { hash = "" } = useParams();
  return <Placeholder sources={[`GET /api/cases/${shortHash(hash)}/view`]} />;
}

export function RequirementTab() {
  const { hash = "", key = "" } = useParams();
  return <Placeholder sources={[`GET /api/cases/${shortHash(hash)}/requirements/${key}/view`]} />;
}

export function LinksTab() {
  const { hash = "" } = useParams();
  return <Placeholder sources={[`GET /api/cases/${shortHash(hash)}/links/view`, "…/semantic-runs"]} />;
}

export function GraphTab() {
  const { hash = "" } = useParams();
  return <Placeholder sources={[`GET /api/cases/${shortHash(hash)}/graph`]} />;
}

export function ReplayTab() {
  const { hash = "" } = useParams();
  return <Placeholder sources={[`GET /api/cases/${shortHash(hash)}/replay`]} />;
}

export function ConnectionsPage() {
  return <>
    <PageHeader eyebrow="Settings" title="Connections" sub="CodeAtlas reads Jira and GitHub. It never writes to either." />
    <Placeholder sources={["GET /api/setup", "POST /api/connections/jira", "POST /api/connections/github"]} />
  </>;
}

export function ProjectPage() {
  return <>
    <PageHeader eyebrow="Settings" title="Project" sub="The one repository and Jira project this CodeAtlas evaluates." />
    <Placeholder sources={["GET /api/jira/projects", "GET /api/github/repositories", "PUT /api/project-config"]} />
  </>;
}
