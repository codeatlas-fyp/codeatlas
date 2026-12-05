import { Outlet } from "react-router";
import { getSetup } from "../api/endpoints";
import { useResource } from "../hooks/useResource";
import { Banner } from "../ui/Banner";
import { Sidebar } from "./Sidebar";

/**
 * Wording from the approved mock-up. The Jinja setup page says it differently and
 * names a Jira project, so it cannot be copied into src/. Listed as a wording gap:
 * ideally /api/setup sends this text.
 */
export const FIXTURE_BANNER = "Fixture mode: recorded sandbox data, no live Jira or GitHub calls. Credential forms are hidden.";

export function Shell() {
  const setup = useResource(getSetup, "setup");
  const fixtures = setup.state === "ready" && setup.data.source_mode === "fixtures";
  return <div className="shell">
    <Sidebar />
    <main className="main" id="main">
      {fixtures && <Banner>{FIXTURE_BANNER}</Banner>}
      <Outlet />
    </main>
  </div>;
}
