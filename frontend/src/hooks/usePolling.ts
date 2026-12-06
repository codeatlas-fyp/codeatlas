import { useEffect, useRef, useState } from "react";
import type { Resource } from "./useResource";

export const FIRST_DELAY = 1800;
export const MAX_DELAY = 5000;

/** Next delay: 1.5 times the last one, capped at MAX_DELAY. */
export function nextDelay(delay: number): number {
  return Math.min(MAX_DELAY, Math.round(delay * 1.5));
}

/**
 * Load a resource and poll it until `isDone` says the answer is final. Polling backs off from
 * 1.8 s to 5 s, stops on unmount and while the tab is hidden, and resumes when it is visible.
 * An error stops polling; the error is returned like any other state.
 */
export function usePolling<T>(load: (signal: AbortSignal) => Promise<T>, key: string, isDone: (data: T) => boolean): Resource<T> {
  const [resource, setResource] = useState<Resource<T>>({ state: "loading" });
  const done = useRef(isDone);
  done.current = isDone;

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let controller: AbortController | undefined;
    let delay = FIRST_DELAY;
    let finished = false;
    setResource({ state: "loading" });

    async function tick() {
      if (stopped || finished) return;
      if (typeof document !== "undefined" && document.visibilityState === "hidden") return; // resumes on visibility
      controller = new AbortController();
      try {
        const data = await load(controller.signal);
        if (stopped) return;
        setResource({ state: "ready", data });
        if (done.current(data)) { finished = true; return; }
        timer = setTimeout(() => void tick(), delay);
        delay = nextDelay(delay);
      } catch (error) {
        if (stopped) return;
        finished = true;
        setResource({ state: "error", error });
      }
    }

    function onVisible() {
      if (document.visibilityState === "visible" && !finished && !stopped) {
        clearTimeout(timer);
        void tick();
      }
    }
    document.addEventListener("visibilitychange", onVisible);
    void tick();
    return () => {
      stopped = true;
      clearTimeout(timer);
      controller?.abort();
      document.removeEventListener("visibilitychange", onVisible);
    };
    // `load` is expected to change only together with `key`.
  }, [key]);
  return resource;
}
