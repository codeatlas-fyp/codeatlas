import { vi } from "vitest";

/** A stubbed answer: JSON with a status, or a promise that never settles. */
export type Stub = { status?: number; body: unknown } | "pending";

export function json(body: unknown, status = 200): Stub {
  return { status, body };
}

const NOT_FOUND = { error: { code: "request_rejected", message: "Not Found", details: {} } };

/**
 * Replace fetch. Routes are matched on the path without the query string.
 * Unknown paths answer 404 in the backend's error shape. Returns the fetch spy.
 */
export function stubApi(routes: Record<string, Stub>) {
  const spy = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    void init;
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const path = url.split("?")[0];
    const stub = routes[path] ?? { status: 404, body: NOT_FOUND };
    if (stub === "pending") return new Promise<Response>(() => {});
    return new Response(JSON.stringify(stub.body), { status: stub.status ?? 200, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", spy);
  return spy;
}

/** Paths fetch was called with, in order. */
export function calledPaths(spy: ReturnType<typeof stubApi>): string[] {
  return spy.mock.calls.map(([input]) => String(input));
}
