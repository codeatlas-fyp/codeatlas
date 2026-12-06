import { Outlet } from "react-router";
import { Banner } from "../ui/Banner";
import { CasesProvider } from "./cases";
import { isFixtureMode, SetupProvider, useSetup } from "./setup";
import { Sidebar } from "./Sidebar";

/**
 * Wording from the approved mock-up. The Jinja setup page says it differently and
 * names a Jira project, so it cannot be copied into src/. Listed as a wording gap:
 * ideally /api/setup sends this text.
 */
export const FIXTURE_BANNER = "Fixture mode: recorded sandbox data, no live Jira or GitHub calls. Credential forms are hidden.";

function Frame() {
  const fixtures = isFixtureMode(useSetup());
  return <div className="shell">
    <Sidebar />
    <main className="main" id="main">
      {fixtures && <Banner>{FIXTURE_BANNER}</Banner>}
      <Outlet />
    </main>
  </div>;
}

export function Shell() {
  return <SetupProvider><CasesProvider><Frame /></CasesProvider></SetupProvider>;
}
