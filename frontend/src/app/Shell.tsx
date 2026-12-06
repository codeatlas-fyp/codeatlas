import { Outlet } from "react-router";
import { Banner } from "../ui/Banner";
import { CasesProvider } from "./cases";
import { isFixtureMode, SetupProvider, useSetup } from "./setup";
import { Sidebar } from "./Sidebar";

/**
 * Fixture mode is the mode of new evaluations only: stored cases keep the origin their bundle
 * records (UI audit 3.3). Listed as a wording gap: ideally /api/setup sends this text.
 */
export const FIXTURE_BANNER = "Fixture mode: new evaluations use recorded sandbox data. Stored cases keep their own origin.";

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
