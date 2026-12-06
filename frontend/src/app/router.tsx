import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import { CaseOverviewTab } from "../pages/case/CaseOverviewTab";
import { GraphTab } from "../pages/case/GraphTab";
import { LinksTab } from "../pages/case/LinksTab";
import { ReplayTab } from "../pages/case/ReplayTab";
import { TimelineTab } from "../pages/case/TimelineTab";
import { CasesPage } from "../pages/CasesPage";
import { OverviewPage } from "../pages/OverviewPage";
import { EvaluationComparePage } from "../pages/EvaluationComparePage";
import { EvaluationsPage } from "../pages/EvaluationsPage";
import { RunPage } from "../pages/RunPage";
import { ComparePage } from "../pages/ComparePage";
import { ConnectionsPage } from "../pages/ConnectionsPage";
import { ProjectPage } from "../pages/ProjectPage";
import { EvaluatePage } from "../pages/EvaluatePage";
import { CaseLayout } from "./CaseLayout";
import { NotFound } from "./NotFound";
import { Shell } from "./Shell";

/**
 * Every screen lives under /app (plan §2). The backend's GET /app/{path:path} fallback (PR A1)
 * returns index.html for every deep link, so a reload or a bookmark opens the same screen.
 */
export const BASENAME = "/app";

export function AppRoutes() {
  return <Routes>
    <Route element={<Shell />}>
      <Route index element={<Navigate to="/overview" replace />} />
      <Route path="overview" element={<OverviewPage />} />
      <Route path="evaluate" element={<EvaluatePage />} />
      <Route path="evaluations" element={<EvaluationsPage />} />
      <Route path="evaluations/compare" element={<EvaluationComparePage />} />
      <Route path="evaluations/:id" element={<RunPage />} />
      <Route path="compare" element={<ComparePage />} />
      <Route path="cases" element={<CasesPage />} />
      <Route path="cases/:hash" element={<CaseLayout />}>
        <Route index element={<CaseOverviewTab />} />
        <Route path="requirements/:key" element={<TimelineTab />} />
        <Route path="links" element={<LinksTab />} />
        <Route path="graph" element={<GraphTab />} />
        <Route path="replay" element={<ReplayTab />} />
      </Route>
      <Route path="connections" element={<ConnectionsPage />} />
      <Route path="project" element={<ProjectPage />} />
      <Route path="*" element={<NotFound />} />
    </Route>
  </Routes>;
}

export function App() {
  return <BrowserRouter basename={BASENAME}><AppRoutes /></BrowserRouter>;
}
