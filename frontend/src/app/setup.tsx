import { createContext, useContext, type ReactNode } from "react";
import { getSetup } from "../api/endpoints";
import type { Setup } from "../api/types";
import { useResource, type Resource } from "../hooks/useResource";

const SetupContext = createContext<Resource<Setup>>({ state: "loading" });

/** Loads GET /api/setup once for the whole shell (mode badge, fixture banner, Evaluate note). */
export function SetupProvider({ children }: { children: ReactNode }) {
  const setup = useResource(getSetup, "setup");
  return <SetupContext.Provider value={setup}>{children}</SetupContext.Provider>;
}

export function useSetup(): Resource<Setup> {
  return useContext(SetupContext);
}

/** True only when the API says the service runs on recorded fixtures. */
export function isFixtureMode(setup: Resource<Setup>): boolean {
  return setup.state === "ready" && setup.data.source_mode === "fixtures";
}
