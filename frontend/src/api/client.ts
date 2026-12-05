/**
 * The only module that calls fetch. Every request is same-origin JSON.
 *
 * Errors: the backend sends {"error": {code, message, details}}. Routes that raise
 * HTTPException(detail={code, message}) are wrapped as
 * {"error": {"code": "request_rejected", "message": {code, message}}}, so the
 * specific code sits inside `message` (GAP-E1). FastAPI's own errors use
 * {"detail": ...}. All three are read here; the innermost code wins and the
 * message text is passed on unchanged.
 *
 * Nothing here logs, stores or echoes request bodies, so credentials sent in a
 * body never leave this function.
 */

export class ApiError extends Error {
  readonly code: string | null;
  readonly status: number | null;

  constructor(message: string, code: string | null, status: number | null) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Turn an error response body into an ApiError, keeping the API's own message text. */
export function readError(body: unknown, status: number): ApiError {
  const found: { code: string | null; message: string | null } = { code: null, message: null };

  function take(value: unknown): void {
    if (typeof value === "string") {
      found.message = value;
    } else if (Array.isArray(value)) {
      // FastAPI request validation: a list of {msg, ...} items.
      const messages = value.flatMap((item) => (isRecord(item) && typeof item.msg === "string" ? [item.msg] : []));
      if (messages.length) found.message = messages.join("; ");
    } else if (isRecord(value)) {
      if (typeof value.code === "string") found.code = value.code;
      if ("message" in value) take(value.message);
    }
  }

  if (isRecord(body)) {
    if ("error" in body) take(body.error);
    else if ("detail" in body) take(body.detail);
  }
  return new ApiError(found.message ?? `Request failed (${status}).`, found.code, status);
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  /** Serialised as JSON. Never logged or kept. */
  body?: unknown;
  signal?: AbortSignal;
  /** Extra request headers, e.g. Idempotency-Key. Never credentials. */
  headers?: Record<string, string>;
}

function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json", ...options.headers };
  let body: string | undefined;
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }
  let response: Response;
  try {
    response = await fetch(path, {
      method: options.method ?? "GET",
      headers,
      body,
      signal: options.signal,
      credentials: "same-origin",
    });
  } catch (error) {
    if (isAbort(error)) throw error;
    throw new ApiError("Could not reach the CodeAtlas server.", "network_error", null);
  }
  if (!response.ok) {
    const data: unknown = await response.json().catch(() => null);
    throw readError(data, response.status);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** The text to show for any thrown value: the API message as is. */
export function errorMessage(error: unknown): string {
  if (error instanceof Error && error.message) return error.message;
  return "Something went wrong.";
}
