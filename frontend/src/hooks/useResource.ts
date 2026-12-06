import { useEffect, useState } from "react";

export type Resource<T> =
  | { state: "loading" }
  | { state: "error"; error: unknown }
  | { state: "ready"; data: T };

/**
 * Load one API resource. The request is aborted on unmount or when `key` changes,
 * and a late answer for an old key is ignored.
 */
export function useResource<T>(load: (signal: AbortSignal) => Promise<T>, key: string): Resource<T> {
  const [resource, setResource] = useState<Resource<T>>({ state: "loading" });
  useEffect(() => {
    const controller = new AbortController();
    setResource({ state: "loading" });
    load(controller.signal).then(
      (data) => { if (!controller.signal.aborted) setResource({ state: "ready", data }); },
      (error: unknown) => { if (!controller.signal.aborted) setResource({ state: "error", error }); },
    );
    return () => controller.abort();
    // `load` is expected to change only together with `key`.
  }, [key]);
  return resource;
}
