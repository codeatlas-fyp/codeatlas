import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { AppRoutes } from "../../src/app/router";
import cases from "../fixtures/cases.json";
import evaluationStages from "../fixtures/evaluation-stages.json";
import evaluations from "../fixtures/evaluations.json";
import setupLive from "../fixtures/setup-live.json";
import { json, stubApi, type Stub } from "./api";

/** Default stubs for everything the shell reads. Tests override single routes. */
export function shellRoutes(overrides: Record<string, Stub> = {}): Record<string, Stub> {
  return {
    "/api/setup": json(setupLive),
    "/api/cases": json(cases),
    "/api/evaluations": json(evaluations),
    "/api/evaluation-stages": json(evaluationStages),
    ...overrides,
  };
}

/** Stubs for one case: its view and its replay (either may be an error or "pending"). */
export function caseRoutes(bundleHash: string, view: Stub, replay: Stub): Record<string, Stub> {
  return { [`/api/cases/${bundleHash}/view`]: view, [`/api/cases/${bundleHash}/replay`]: replay };
}

/** Render the whole app at `path` (relative to /app) with stubbed API answers. */
export function renderApp(path: string, overrides: Record<string, Stub> = {}) {
  const fetchSpy = stubApi(shellRoutes(overrides));
  const view = render(<MemoryRouter initialEntries={[path]}><AppRoutes /></MemoryRouter>);
  return { ...view, fetchSpy };
}
