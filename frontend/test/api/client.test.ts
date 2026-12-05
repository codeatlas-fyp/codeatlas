import { describe, expect, it, vi } from "vitest";
import { ApiError, errorMessage, readError, request } from "../../src/api/client";
import { getCaseView, getEvaluationStages, getReplay, getSetup, listCases, listEvaluations, replayJsonPath } from "../../src/api/endpoints";
import bundleCorrupt from "../fixtures/error-bundle-corrupt.json";
import requestRejected from "../fixtures/error-request-rejected.json";
import { calledPaths, json, stubApi } from "../support/api";

describe("readError", () => {
  it("reads the case error envelope {error: {code, message}}", () => {
    const error = readError(bundleCorrupt, 422);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.code).toBe("bundle_corrupt");
    expect(error.message).toBe("Stored evaluation data failed validation.");
    expect(error.status).toBe(422);
  });

  it("reads the specific code nested inside request_rejected (GAP-E1)", () => {
    const error = readError(requestRejected, 409);
    expect(error.code).toBe("pull_request_not_open");
    expect(error.message).toBe("Pull request #2 is not open.");
  });

  it("keeps the outer code when the nested message is plain text", () => {
    const error = readError({ error: { code: "request_rejected", message: "Not Found", details: {} } }, 404);
    expect(error.code).toBe("request_rejected");
    expect(error.message).toBe("Not Found");
  });

  it("reads FastAPI {detail} as text, as {code, message} and as a validation list", () => {
    expect(readError({ detail: "Method Not Allowed" }, 405).message).toBe("Method Not Allowed");
    const nested = readError({ detail: { code: "jira_credentials_rejected", message: "Jira rejected the credentials or they lack read permission." } }, 422);
    expect(nested.code).toBe("jira_credentials_rejected");
    expect(nested.message).toBe("Jira rejected the credentials or they lack read permission.");
    const list = readError({ detail: [{ msg: "Field required" }, { msg: "Input should be a valid integer" }] }, 422);
    expect(list.message).toBe("Field required; Input should be a valid integer");
  });

  it("falls back to the status only when the body has no message", () => {
    for (const body of [null, "text", {}, { error: {} }, { detail: [] }]) {
      const error = readError(body, 502);
      expect(error.message).toBe("Request failed (502).");
      expect(error.code).toBeNull();
    }
  });
});

describe("request", () => {
  it("GETs same-origin JSON without a body or content type", async () => {
    const spy = stubApi({ "/api/cases": json([]) });
    await expect(request("/api/cases")).resolves.toEqual([]);
    const [, init] = spy.mock.calls[0];
    expect(init?.method).toBe("GET");
    expect(init?.body).toBeUndefined();
    expect(init?.credentials).toBe("same-origin");
    expect((init?.headers as Record<string, string>)["Content-Type"]).toBeUndefined();
  });

  it("sends a JSON body with the JSON content type", async () => {
    const spy = stubApi({ "/api/project-config": json({ ok: true }) });
    await request("/api/project-config", { method: "PUT", body: { jira_project: "X" } });
    const [, init] = spy.mock.calls[0];
    expect(init?.method).toBe("PUT");
    expect(init?.body).toBe('{"jira_project":"X"}');
    expect((init?.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
  });

  it("adds extra headers such as Idempotency-Key", async () => {
    const spy = stubApi({ "/api/evaluations": json({ id: "e1" }, 202) });
    await request("/api/evaluations", { method: "POST", body: { pull_request_number: 1 }, headers: { "Idempotency-Key": "k-1" } });
    const headers = spy.mock.calls[0][1]?.headers as Record<string, string>;
    expect(headers["Idempotency-Key"]).toBe("k-1");
    expect(headers.Accept).toBe("application/json");
  });

  it("throws the API message as is", async () => {
    stubApi({ "/api/evaluations": json(requestRejected, 409) });
    const error = await request("/api/evaluations", { method: "POST", body: { pull_request_number: 2 } }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).message).toBe("Pull request #2 is not open.");
    expect((error as ApiError).code).toBe("pull_request_not_open");
    expect((error as ApiError).status).toBe(409);
  });

  it("handles a non-JSON error body", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("<html>bad gateway</html>", { status: 502 })));
    await expect(request("/api/cases")).rejects.toThrow("Request failed (502).");
  });

  it("returns undefined for 204", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 204 })));
    await expect(request("/api/x")).resolves.toBeUndefined();
  });

  it("turns a network failure into an ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    const error = await request("/api/cases").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("network_error");
  });

  it("re-throws aborts unchanged", async () => {
    const abort = new DOMException("The operation was aborted.", "AbortError");
    vi.stubGlobal("fetch", vi.fn(async () => { throw abort; }));
    await expect(request("/api/cases")).rejects.toBe(abort);
  });

  it("never logs or stores what it sends", async () => {
    stubApi({ "/api/connections/github": json({ connected: true }, 201) });
    const logs = (["log", "info", "warn", "error", "debug"] as const).map((name) => vi.spyOn(console, name));
    const setItem = vi.spyOn(Storage.prototype, "setItem");
    await request("/api/connections/github", { method: "POST", body: { personal_access_token: "secret-value" } });
    for (const log of logs) expect(log).not.toHaveBeenCalled();
    expect(setItem).not.toHaveBeenCalled();
  });
});

describe("errorMessage", () => {
  it("returns the error's message, or a generic line for non-errors", () => {
    expect(errorMessage(new ApiError("As sent.", "x", 400))).toBe("As sent.");
    expect(errorMessage(42)).toBe("Something went wrong.");
  });
});

describe("endpoints", () => {
  it("call the documented paths and encode path segments", async () => {
    const spy = stubApi({
      "/api/setup": json({}), "/api/cases": json([]), "/api/evaluations": json([]),
      "/api/cases/a%2Fb%3Fc/view": json({}), "/api/cases/a%2Fb%3Fc/replay": json({}), "/api/evaluation-stages": json({}),
    });
    await getSetup(); await listCases(); await listEvaluations(); await getCaseView("a/b?c"); await getReplay("a/b?c"); await getEvaluationStages();
    expect(calledPaths(spy)).toEqual(["/api/setup", "/api/cases", "/api/evaluations", "/api/cases/a%2Fb%3Fc/view", "/api/cases/a%2Fb%3Fc/replay", "/api/evaluation-stages"]);
    expect(replayJsonPath("a/b?c")).toBe("/api/cases/a%2Fb%3Fc/replay");
  });
});
