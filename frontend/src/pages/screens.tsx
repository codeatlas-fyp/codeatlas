import { Link } from "react-router";
import { PageHeader } from "../app/PageHeader";
import { isFixtureMode, useSetup } from "../app/setup";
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
