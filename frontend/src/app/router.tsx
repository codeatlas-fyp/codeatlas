import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import { OverviewPage } from "../pages/OverviewPage";
import {
  CaseOverviewTab, CasesPage, ComparePage, ConnectionsPage, EvaluatePage, EvaluationsPage,
  GraphTab, LinksTab, ProjectPage, ReplayTab, RequirementTab, RunPage,
} from "../pages/screens";
import { CaseLayout } from "./CaseLayout";
import { NotFound } from "./NotFound";
import { Shell } from "./Shell";

/**
 * Every screen lives under /app (plan §2). The backend serves index.html for /app
 * only until PR A1 adds GET /app/{path:path}; until then a reload on a deeper
 * path returns the backend 404. If a deployment cannot add that route, swap
 * BrowserRouter for HashRouter here; nothing else changes.
 */
export const BASENAME = "/app";

export function AppRoutes() {
  return <Routes>
    <Route element={<Shell />}>
      <Route index element={<Navigate to="/evaluate" replace />} />
      <Route path="overview" element={<OverviewPage />} />
      <Route path="evaluate" element={<EvaluatePage />} />
      <Route path="evaluations" element={<EvaluationsPage />} />
      <Route path="evaluations/:id" element={<RunPage />} />
      <Route path="compare" element={<ComparePage />} />
      <Route path="cases" element={<CasesPage />} />
      <Route path="cases/:hash" element={<CaseLayout />}>
        <Route index element={<CaseOverviewTab />} />
        <Route path="requirements/:key" element={<RequirementTab />} />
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
