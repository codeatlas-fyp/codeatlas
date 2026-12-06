import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { listCases } from "../api/endpoints";
import type { CaseSummary } from "../api/types";
import type { Resource } from "../hooks/useResource";

interface CasesState {
  cases: Resource<CaseSummary[]>;
  /** Load GET /api/cases again; the last list stays shown until the new one arrives. */
  refresh: () => void;
}

const CasesContext = createContext<CasesState>({ cases: { state: "loading" }, refresh: () => {} });

/**
 * Loads GET /api/cases once for the whole shell: the sidebar, Overview, Cases and Compare share
 * one answer instead of four requests. `refresh` reloads it (after an evaluation finishes).
 */
export function CasesProvider({ children }: { children: ReactNode }) {
  const [cases, setCases] = useState<Resource<CaseSummary[]>>({ state: "loading" });
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    listCases(controller.signal).then(
      (data) => { if (!controller.signal.aborted) setCases({ state: "ready", data }); },
      (error: unknown) => { if (!controller.signal.aborted) setCases((now) => (now.state === "ready" ? now : { state: "error", error })); },
    );
    return () => controller.abort();
  }, [version]);
  const refresh = useCallback(() => setVersion((v) => v + 1), []);
  return <CasesContext.Provider value={{ cases, refresh }}>{children}</CasesContext.Provider>;
}

export function useCases(): Resource<CaseSummary[]> {
  return useContext(CasesContext).cases;
}

/**
 * Refresh the shared list once when a finished evaluation's bundle is not in it yet, so the
 * sidebar, Overview and Cases show the new case without a page reload.
 */
export function useRefreshCasesFor(bundleHash: string | null, finished: boolean): void {
  const { cases, refresh } = useContext(CasesContext);
  const asked = useRef<string | null>(null);
  useEffect(() => {
    if (!finished || !bundleHash || cases.state === "loading" || asked.current === bundleHash) return;
    if (cases.state === "ready" && cases.data.some((c) => c.bundle_hash === bundleHash)) return;
    asked.current = bundleHash;
    refresh();
  }, [bundleHash, finished, cases, refresh]);
}
