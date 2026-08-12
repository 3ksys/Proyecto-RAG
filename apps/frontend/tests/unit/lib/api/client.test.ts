/**
 * client.test.ts — RED first, then GREEN.
 *
 * Tests: attaches Authorization: Bearer from authStore;
 * parses RFC 7807 -> ApiError{status,detail};
 * on 401 -> authStore.clear() + attempts silentRenew;
 * on 403 -> does NOT redirect, surfaces for a toast.
 *
 * Spec requirement: api-client-adjunta-bearer-y-maneja-errores-http
 */

import { describe, it, expect, beforeEach, vi, afterEach } from "vitest";
import { authStore } from "@/stores/authStore";
import { ApiError, apiClient } from "@/lib/api/client";

// ---------------------------------------------------------------------------
// Mock oidc silentRenew — we don't want real network calls
// ---------------------------------------------------------------------------

vi.mock("@/lib/auth/oidc", () => ({
  silentRenew: vi.fn().mockResolvedValue(undefined),
  login: vi.fn(),
  logout: vi.fn(),
  handleCallback: vi.fn(),
}));

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeJwt(payload: Record<string, unknown>): string {
  const header = btoa(JSON.stringify({ alg: "RS256", typ: "JWT" }))
    .replace(/=/g, "")
    .replace(/\+/g, "-")
    .replace(/\//g, "_");
  const body = btoa(JSON.stringify(payload))
    .replace(/=/g, "")
    .replace(/\+/g, "-")
    .replace(/\//g, "_");
  return `${header}.${body}.fake-signature`;
}

const VALID_JWT = makeJwt({
  sub: "u-1",
  org_id: "org-1",
  project_ids: ["p-1"],
  roles: { "p-1": "analyst" },
  jti: "jti-xyz",
  exp: 9999999999,
});

function makeFetchResponse(
  status: number,
  body: unknown,
  contentType = "application/json"
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": contentType },
  });
}

beforeEach(() => {
  // Reset auth store to clean state
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
  vi.clearAllMocks();
});

afterEach(() => {
  vi.restoreAllMocks();
});

// ---------------------------------------------------------------------------
// Scenario: client adjunta Authorization Bearer en cada request
// ---------------------------------------------------------------------------

describe("apiClient — bearer token", () => {
  it("test_api_client_attaches_bearer_token", async () => {
    // Set up auth store with a token
    authStore.getState().setSession(VALID_JWT);

    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(makeFetchResponse(200, { ok: true }));

    await apiClient("/query", { method: "POST", body: JSON.stringify({}) });

    expect(fetchMock).toHaveBeenCalledOnce();
    const [, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = options.headers as Record<string, string>;
    expect(headers["Authorization"]).toBe(`Bearer ${VALID_JWT}`);
  });

  // Scenario: client no adjunta Bearer si el token es null
  it("test_api_client_omits_bearer_when_no_token", async () => {
    // authStore has no token (state: anon)
    expect(authStore.getState().accessToken).toBeNull();

    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(null, {
          status: 401,
          headers: { "Content-Type": "application/problem+json" },
        })
      );

    await apiClient("/query", { method: "POST", body: JSON.stringify({}) }).catch(
      () => {}
    );

    expect(fetchMock).toHaveBeenCalledOnce();
    const [, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = (options.headers as Record<string, string>) ?? {};
    expect(headers["Authorization"]).toBeUndefined();
  });
});

// ---------------------------------------------------------------------------
// Scenario: client lanza ApiError con status 403 sin redirigir
// ---------------------------------------------------------------------------

describe("apiClient — 403 handling", () => {
  it("test_api_client_throws_403_without_redirect", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      makeFetchResponse(
        403,
        { type: "about:blank", status: 403, title: "Forbidden", detail: "Forbidden" },
        "application/problem+json"
      )
    );

    // Should throw ApiError with status 403
    await expect(
      apiClient("/sources", { method: "POST", body: "{}" })
    ).rejects.toBeInstanceOf(ApiError);

    let thrownError: ApiError | null = null;
    try {
      vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
        makeFetchResponse(
          403,
          { type: "about:blank", status: 403, title: "Forbidden", detail: "Forbidden" },
          "application/problem+json"
        )
      );
      await apiClient("/sources", { method: "POST", body: "{}" });
    } catch (e) {
      if (e instanceof ApiError) thrownError = e;
    }

    expect(thrownError).not.toBeNull();
    expect(thrownError?.status).toBe(403);
    expect(thrownError?.detail).toBe("Forbidden");
  });
});

// ---------------------------------------------------------------------------
// Scenario: client llama clear y silentRenew ante 401
// ---------------------------------------------------------------------------

describe("apiClient — 401 handling", () => {
  it("test_api_client_calls_clear_and_silent_renew_on_401", async () => {
    authStore.getState().setSession(VALID_JWT);

    const clearSpy = vi.spyOn(authStore.getState(), "clear");

    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(null, {
        status: 401,
        headers: { "Content-Type": "application/problem+json" },
      })
    );

    // silentRenew is mocked to resolve successfully
    const { silentRenew } = await import("@/lib/auth/oidc");

    await apiClient("/query", { method: "POST", body: "{}" }).catch(() => {});

    expect(clearSpy).toHaveBeenCalled();
    expect(silentRenew).toHaveBeenCalled();
  });
});

// ---------------------------------------------------------------------------
// RFC 7807 parsing
// ---------------------------------------------------------------------------

describe("apiClient — RFC 7807 parsing", () => {
  it("parses application/problem+json and throws ApiError", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      makeFetchResponse(
        422,
        { type: "about:blank", status: 422, title: "Unprocessable", detail: "Invalid input" },
        "application/problem+json"
      )
    );

    let err: ApiError | null = null;
    try {
      await apiClient("/query", { method: "POST", body: "{}" });
    } catch (e) {
      if (e instanceof ApiError) err = e;
    }

    expect(err).not.toBeNull();
    expect(err?.status).toBe(422);
    expect(err?.detail).toBe("Invalid input");
  });

  it("throws generic ApiError for non-problem+json error responses", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response("Internal Server Error", {
        status: 500,
        statusText: "Internal Server Error",
        headers: { "Content-Type": "text/plain" },
      })
    );

    let err: ApiError | null = null;
    try {
      await apiClient("/query", { method: "POST" });
    } catch (e) {
      if (e instanceof ApiError) err = e;
    }

    expect(err).not.toBeNull();
    expect(err?.status).toBe(500);
  });

  it("handles 204 No Content successfully", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(null, { status: 204 })
    );

    authStore.getState().setSession(VALID_JWT);
    const result = await apiClient("/query", { method: "DELETE" });
    expect(result).toBeUndefined();
  });

  it("merges provided headers with Authorization", async () => {
    authStore.getState().setSession(VALID_JWT);

    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      makeFetchResponse(200, {})
    );

    await apiClient("/query", {
      method: "GET",
      headers: { "X-Custom": "value" },
    });

    const [, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = options.headers as Record<string, string>;
    expect(headers["X-Custom"]).toBe("value");
    expect(headers["Authorization"]).toBe(`Bearer ${VALID_JWT}`);
  });
});

// ---------------------------------------------------------------------------
// Scenario: FormData body — Content-Type must be OMITTED so the browser can
// generate the multipart boundary itself (Phase 13, design.md client.ts:57-60).
// ---------------------------------------------------------------------------

describe("apiClient — FormData body handling", () => {
  it("test_api_client_omits_content_type_for_formdata_body", async () => {
    authStore.getState().setSession(VALID_JWT);

    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(makeFetchResponse(201, { ok: true }));

    const form = new FormData();
    form.append("name", "doc.pdf");
    form.append("content_type", "application/pdf");
    form.append("file", new Blob(["hi"]), "doc.pdf");

    await apiClient("/projects/proj-1/sources/upload", {
      method: "POST",
      body: form,
    });

    expect(fetchMock).toHaveBeenCalledOnce();
    const [, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = (options.headers as Record<string, string>) ?? {};
    expect(headers["Content-Type"]).toBeUndefined();
    // Authorization must still be attached for a FormData request
    expect(headers["Authorization"]).toBe(`Bearer ${VALID_JWT}`);
    expect(options.body).toBe(form);
  });

  it("test_api_client_still_sets_json_content_type_for_non_formdata_body", async () => {
    authStore.getState().setSession(VALID_JWT);

    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(makeFetchResponse(200, { ok: true }));

    await apiClient("/query", { method: "POST", body: JSON.stringify({}) });

    const [, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = options.headers as Record<string, string>;
    expect(headers["Content-Type"]).toBe("application/json");
    expect(headers["Authorization"]).toBe(`Bearer ${VALID_JWT}`);
  });

  it("test_api_client_explicit_content_type_header_wins_over_formdata_default", async () => {
    authStore.getState().setSession(VALID_JWT);

    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(makeFetchResponse(201, { ok: true }));

    const form = new FormData();
    form.append("name", "doc.pdf");

    // An explicit caller-supplied Content-Type must still win, even for FormData.
    await apiClient("/projects/proj-1/sources/upload", {
      method: "POST",
      body: form,
      headers: { "Content-Type": "multipart/form-data; boundary=custom" },
    });

    const [, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = options.headers as Record<string, string>;
    expect(headers["Content-Type"]).toBe("multipart/form-data; boundary=custom");
  });
});
