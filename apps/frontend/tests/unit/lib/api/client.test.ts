/**
 * client.test.ts — RED first, then GREEN.
 *
 * Tests: attaches Authorization: Bearer from authStore;
 * parses RFC 7807 -> ApiError{status,detail};
 * on 401 -> authStore.clear(), and NO renewal (silentRenew is retired, design D8);
 * on 403 -> does NOT redirect, surfaces for a toast.
 *
 * Spec requirement: api-client-adjunta-bearer-y-maneja-errores-http
 */

import { describe, it, expect, beforeEach, vi, afterEach } from "vitest";
import { authStore } from "@/stores/authStore";
import {
  ApiError,
  apiClient,
  ApiTimeoutError,
  DEFAULT_TIMEOUT_MS,
} from "@/lib/api/client";
import { makeJwt } from "@/tests/unit/helpers/jwt";

// ---------------------------------------------------------------------------
// Mock the oidc module — no real network calls. `silentRenew` is NOT listed any
// more: it no longer exists (design D8), and keeping a mock for a function the
// module does not export would let a test assert against a ghost.
// ---------------------------------------------------------------------------

vi.mock("@/lib/auth/oidc", () => ({
  devRenew: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  handleCallback: vi.fn(),
}));

const VALID_JWT = makeJwt({ sub: "u-1", jti: "jti-xyz", exp: 9999999999 });

/**
 * Seeds the store with a token directly (not via `setSession`, now async and
 * GET-/me-backed) — every test in this file exercises `apiClient`'s use of
 * `authStore.accessToken`, not the auth resolution flow itself (see
 * `authStore.test.ts` for that).
 */
function seedToken(token: string): void {
  authStore.setState({ accessToken: token, status: "authed", claims: null });
}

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
    seedToken(VALID_JWT);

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
// Scenario: a 401 clears the session and attempts NO renewal
// ---------------------------------------------------------------------------

describe("apiClient — 401 handling", () => {
  it("test_api_client_clears_and_attempts_no_renewal_on_401", async () => {
    // BEHAVIOUR CHANGE, pinned deliberately (design D8): a 401 used to attempt a
    // silent renewal. There is no renewal mechanism any more — Google answers the
    // authorize endpoint with X-Frame-Options: DENY, so the iframe transport
    // signinSilent needs does not exist. A 401 now means expired or revoked, and
    // clearing drops the store to 'anon', which is what AuthGuard watches.
    seedToken(VALID_JWT);

    const clearSpy = vi.spyOn(authStore.getState(), "clear");
    const { devRenew } = await import("@/lib/auth/oidc");

    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(null, {
        status: 401,
        headers: { "Content-Type": "application/problem+json" },
      })
    );

    await apiClient("/query", { method: "POST", body: "{}" }).catch(() => {});

    expect(clearSpy).toHaveBeenCalled();
    // And nothing tried to recover. `devRenew` is gated on NEXT_PUBLIC_DEV_AUTOLOGIN,
    // which is unset here, so asserting it was NOT called also pins that gate.
    expect(devRenew).not.toHaveBeenCalled();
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

    seedToken(VALID_JWT);
    const result = await apiClient("/query", { method: "DELETE" });
    expect(result).toBeUndefined();
  });

  it("merges provided headers with Authorization", async () => {
    seedToken(VALID_JWT);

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
    seedToken(VALID_JWT);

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
    seedToken(VALID_JWT);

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
    seedToken(VALID_JWT);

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

// ---------------------------------------------------------------------------
// Scenario: cada request está acotada por un límite de tiempo, distinguible
// de forma estructural de un rechazo del servidor (design.md D1-D4, task 2.1)
// ---------------------------------------------------------------------------

describe("apiClient — timeout (D1-D4)", () => {
  // A hanging fetch that respects AbortSignal — mirrors real fetch behaviour:
  // it never resolves on its own, but rejects with an AbortError the moment
  // the signal it was given is aborted.
  function hangingFetch() {
    return vi.fn((_url: string, options?: RequestInit) => {
      return new Promise<Response>((_resolve, reject) => {
        options?.signal?.addEventListener("abort", () => {
          reject(new DOMException("The operation was aborted.", "AbortError"));
        });
      });
    });
  }

  afterEach(() => {
    vi.useRealTimers();
    delete process.env.NEXT_PUBLIC_DEV_AUTOLOGIN;
  });

  it("test_api_client_rejects_with_ApiTimeoutError_after_default_timeout", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", hangingFetch());

    const promise = apiClient("/query", { method: "GET" });
    const assertion = expect(promise).rejects.toBeInstanceOf(ApiTimeoutError);

    await vi.advanceTimersByTimeAsync(DEFAULT_TIMEOUT_MS);

    await assertion;
  });

  it("test_explicit_timeout_ms_overrides_the_default", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", hangingFetch());

    const promise = apiClient("/query", { method: "GET" }, 500);
    const assertion = expect(promise).rejects.toBeInstanceOf(ApiTimeoutError);

    await vi.advanceTimersByTimeAsync(500);

    await assertion;
  });

  // Task 2.1(b): the dev-autologin retry site (client.ts:101) must also be
  // bounded — a throttled background tab that takes the 401-retry path
  // cannot escape the timeout guarantee.
  it("test_dev_autologin_retry_site_also_rejects_with_ApiTimeoutError", async () => {
    process.env.NEXT_PUBLIC_DEV_AUTOLOGIN = "true";
    const { devRenew } = await import("@/lib/auth/oidc");
    vi.mocked(devRenew).mockResolvedValueOnce(true);

    vi.useFakeTimers();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(null, {
          status: 401,
          headers: { "Content-Type": "application/problem+json" },
        })
      )
      .mockImplementationOnce((_url: string, options?: RequestInit) => {
        return new Promise<Response>((_resolve, reject) => {
          options?.signal?.addEventListener("abort", () => {
            reject(new DOMException("The operation was aborted.", "AbortError"));
          });
        });
      });
    vi.stubGlobal("fetch", fetchMock);

    const promise = apiClient("/query", { method: "GET" });
    const assertion = expect(promise).rejects.toBeInstanceOf(ApiTimeoutError);

    await vi.advanceTimersByTimeAsync(DEFAULT_TIMEOUT_MS);

    await assertion;
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  // Task 2.1(c): the 401-retry MUST inherit the remaining budget of the
  // original request, never a fresh one — sharing one AbortController.signal
  // is how the implementation guarantees that (design.md D4).
  it("test_both_fetch_calls_share_the_same_abort_signal", async () => {
    process.env.NEXT_PUBLIC_DEV_AUTOLOGIN = "true";
    const { devRenew } = await import("@/lib/auth/oidc");
    vi.mocked(devRenew).mockResolvedValueOnce(true);

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(null, {
          status: 401,
          headers: { "Content-Type": "application/problem+json" },
        })
      )
      .mockResolvedValueOnce(makeFetchResponse(200, { ok: true }));
    vi.stubGlobal("fetch", fetchMock);

    await apiClient("/query", { method: "GET" });

    expect(fetchMock).toHaveBeenCalledTimes(2);
    const [, firstOptions] = fetchMock.mock.calls[0] as [string, RequestInit];
    const [, secondOptions] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(firstOptions.signal).toBeDefined();
    expect(firstOptions.signal).toBe(secondOptions.signal);
  });

  // Task 2.1(d): a settled request must not leave a dangling timer behind —
  // this is what lets D4 avoid any vitest.setup.ts polyfill.
  it("test_settled_request_leaves_no_pending_timer", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(makeFetchResponse(200, { ok: true }))
    );

    await apiClient("/query", { method: "GET" });

    expect(vi.getTimerCount()).toBe(0);
  });

  // Task 2.1(f) — RESIL-102 regression guard: an offline TypeError (fetch
  // rejects itself, before any timeout fires) must propagate UNWRAPPED, not
  // be reinterpreted as a timeout.
  it("test_offline_type_error_propagates_unwrapped", async () => {
    const offlineError = new TypeError("Failed to fetch");
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(offlineError);

    await expect(apiClient("/query", { method: "GET" })).rejects.toBe(offlineError);
  });

  // RESIL-002 + RISK-002 (review correction): the background timer is a real
  // `setTimeout` that fires at wall-clock `timeoutMs` REGARDLESS of what the
  // code is doing — including an unbounded `devRenew()` call (`silentRenew()` is
  // retired, design D8, so `devRenew()` is the only one left, and it is not
  // wrapped by `controller.signal`). If that call is
  // slow enough that the timer fires WHILE it is still pending, `timedOut`
  // flips to true even though nothing was ever aborted. The OLD catch block
  // (`if (timedOut) throw new ApiTimeoutError(...)`) would then discard a
  // perfectly real, deliberately-thrown `ApiError(401)` and report a timeout
  // instead — hiding a genuine auth failure. This test proves the 401
  // survives that race.
  it("test_a_slow_401_renewal_does_not_get_misreported_as_a_timeout", async () => {
    // RETARGETED from silentRenew to devRenew (design D8). The property under test is
    // unchanged — a deliberately-thrown 401 must survive the background timer firing
    // during an unbounded renewal call — and devRenew is the unbounded call that
    // remains, so the guarantee stays verified rather than being deleted with the
    // function that used to demonstrate it.
    process.env.NEXT_PUBLIC_DEV_AUTOLOGIN = "true";
    const { devRenew } = await import("@/lib/auth/oidc");
    let resolveRenew: (renewed: boolean) => void = () => {};
    vi.mocked(devRenew).mockImplementationOnce(
      () =>
        new Promise<boolean>((resolve) => {
          resolveRenew = resolve;
        })
    );

    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(
        new Response(null, {
          status: 401,
          headers: { "Content-Type": "application/problem+json" },
        })
      )
    );

    const promise = apiClient("/query", { method: "GET" });
    const assertion = expect(promise).rejects.toMatchObject({ status: 401 });

    // Let the background timer fire WHILE devRenew() is still pending — this is the
    // race: `timedOut` becomes true for a reason that has nothing to do with the
    // eventual, deliberately-thrown ApiError(401).
    await vi.advanceTimersByTimeAsync(DEFAULT_TIMEOUT_MS);
    // Resolves FALSE: no renewal happened, so the flow falls through to clear() and
    // the 401 throw — which is the path whose survival this test is about.
    resolveRenew(false);

    await assertion;
  });

  // RELI-006 — spec `api-client-adjunta-bearer-y-maneja-errores-http`:
  // "un reintento interno tras un 401 no reinicia el límite de tiempo ...
  // nunca el doble". No prior test discriminates "remaining budget" from "a
  // fresh budget per retry", because in every prior test the 401 response
  // and the retry both start at effectively t=0 (mocked promises resolve
  // instantly) — a fresh-budget bug and a remaining-budget-correct
  // implementation are indistinguishable when zero time has elapsed. This
  // test makes the first response take real (fake-clock) time so the two
  // implementations diverge.
  it("test_401_retry_consumes_the_remaining_budget_not_a_fresh_one", async () => {
    process.env.NEXT_PUBLIC_DEV_AUTOLOGIN = "true";
    const { devRenew } = await import("@/lib/auth/oidc");
    vi.mocked(devRenew).mockResolvedValueOnce(true);

    vi.useFakeTimers();

    const fetchMock = vi
      .fn()
      // First call: the server takes 7s of the 10s DEFAULT_TIMEOUT_MS budget
      // to answer with a 401 — a slow-but-real response, not an instant one.
      .mockImplementationOnce(
        () =>
          new Promise<Response>((resolve) => {
            setTimeout(
              () =>
                resolve(
                  new Response(null, {
                    status: 401,
                    headers: { "Content-Type": "application/problem+json" },
                  })
                ),
              7_000
            );
          })
      )
      // Retry: hangs — only settles once its shared signal is aborted.
      .mockImplementationOnce((_url: string, options?: RequestInit) => {
        return new Promise<Response>((_resolve, reject) => {
          options?.signal?.addEventListener("abort", () => {
            reject(new DOMException("The operation was aborted.", "AbortError"));
          });
        });
      });
    vi.stubGlobal("fetch", fetchMock);

    const promise = apiClient("/query", { method: "GET" });
    const assertion = expect(promise).rejects.toBeInstanceOf(ApiTimeoutError);

    // Exactly DEFAULT_TIMEOUT_MS from the START must be enough: 7s for the
    // slow 401 + only the REMAINING 3s. A "fresh budget per retry" bug would
    // need 7s + 10s = 17s and would still be pending here, so this assertion
    // would hang instead of settling.
    await vi.advanceTimersByTimeAsync(DEFAULT_TIMEOUT_MS);

    await assertion;
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  // R2-009 (review correction): `init: Omit<RequestInit, "signal">` only
  // rejects a caller-supplied `signal` at compile time for an OBJECT
  // LITERAL argument — TypeScript's excess-property check does not apply to
  // a value already typed as the wider `RequestInit`. This test proves the
  // RUNTIME contract holds either way: apiClient's own `controller.signal`
  // always wins at the fetch call site, so even a caller that bypasses the
  // compile-time check can never smuggle a signal through.
  it("test_caller_supplied_signal_is_overridden_by_apiClients_own_signal_at_runtime", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(makeFetchResponse(200, {}));

    const callerSignal = new AbortController().signal;
    const callerInit = { method: "GET", signal: callerSignal } as Omit<
      RequestInit,
      "signal"
    >;

    await apiClient("/query", callerInit);

    const [, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(options.signal).not.toBe(callerSignal);
  });
});

// ---------------------------------------------------------------------------
// ApiError.problem (source-duplicate-detection, design.md D4, task 3.1) —
// client.ts today copies only status/detail/type/title from the parsed RFC
// 7807 body and DISCARDS the rest (the pre-change `:249-256` branch). A 409
// duplicate-name conflict carries extension members
// (existing_source_id/existing_source_type/overwrite_available/suggested_name)
// the UI needs to render `DuplicateNameDialog` — this is the additive 5th
// constructor param that lets them reach the component.
// ---------------------------------------------------------------------------

describe("apiClient — ApiError.problem (source-duplicate-detection D4)", () => {
  it("test_api_error_carries_the_full_parsed_problem_body_on_a_409_conflict", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      makeFetchResponse(
        409,
        {
          type: "https://mobeats.io/problems/duplicate-source-name",
          title: "Duplicate source name",
          status: 409,
          detail: "Ya existe una fuente activa con ese nombre en el proyecto.",
          existing_source_id: "src-1",
          existing_source_type: "manual",
          overwrite_available: false,
          suggested_name: "Informe (2)",
        },
        "application/problem+json"
      )
    );

    let err: ApiError | null = null;
    try {
      await apiClient("/projects/p-1/sources", { method: "POST", body: "{}" });
    } catch (e) {
      if (e instanceof ApiError) err = e;
    }

    expect(err).not.toBeNull();
    expect(err?.problem).toMatchObject({
      existing_source_id: "src-1",
      existing_source_type: "manual",
      overwrite_available: false,
      suggested_name: "Informe (2)",
    });
  });

  // Regression guard: a non-problem+json error response never had a body to
  // parse in the first place — `.problem` must stay `undefined`, never `{}`
  // or a partial/garbage object.
  it("test_api_error_problem_is_undefined_for_non_problem_json_responses", async () => {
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
    expect(err?.problem).toBeUndefined();
  });

  // Additive contract (design.md D4): existing 4-arg call sites (401/403
  // branches, the generic non-problem+json fallback) must keep constructing
  // a valid ApiError with `.problem` simply absent — never a compile or
  // runtime error from a missing 5th argument.
  it("test_api_error_four_arg_constructor_call_still_works_without_problem", () => {
    const err = new ApiError(403, "Forbidden", "about:blank", "Forbidden");
    expect(err.status).toBe(403);
    expect(err.problem).toBeUndefined();
  });
});
