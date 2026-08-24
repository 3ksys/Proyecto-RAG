/**
 * authStore.test.ts — RED first, then GREEN.
 *
 * identity-authz-and-areas (frontend-auth delta, requirement jwt-decodificado-a-claims):
 * `setSession` no longer reads `org_id`/`project_ids`/`roles` from the JWT payload — it
 * decodes ONLY identity fields (`sub`, `jti`, `exp`) synchronously, then calls
 * `GET /me` to resolve permissions from the database. This makes `setSession` async
 * and introduces the 'resolving' status: token valid, permissions in flight.
 *
 * Spec requirement: token-en-memoria-nunca-localStorage, jwt-decodificado-a-claims
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import {
  createAuthStore,
  rehydrateFromSessionStorage,
  SESSION_STORAGE_KEY,
  type AuthStore,
} from "@/stores/authStore";
import { makeJwt } from "@/tests/unit/helpers/jwt";
import type { StoreApi } from "zustand";
import type { MeResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// Helpers — build valid JWTs (identity only) and mock GET /me via global fetch.
// ---------------------------------------------------------------------------

const VALID_JWT = makeJwt({ sub: "u-1", jti: "jti-xyz", exp: 9999999999 });

const ME_ACTIVE: MeResponse = {
  org_id: "org-1",
  status: "active",
  project_ids: ["p-1", "p-2"],
  roles: { "p-1": "analyst", "p-2": "viewer" },
};

/** Stubs global fetch to answer GET /me with the given response body/status. */
function mockMe(body: MeResponse, ok = true, status = 200): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn().mockResolvedValue({
    ok,
    status,
    json: async () => body,
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

/** Stubs global fetch to reject GET /me (network failure). */
function mockMeNetworkFailure(): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn().mockRejectedValue(new Error("network down"));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

// ---------------------------------------------------------------------------
// Shared store factory — each test gets a fresh isolated store
// ---------------------------------------------------------------------------

let store: StoreApi<AuthStore>;

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
  vi.restoreAllMocks();
  store = createAuthStore();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

// ---------------------------------------------------------------------------
// Requirement: token-en-memoria-nunca-localStorage
// ---------------------------------------------------------------------------

describe("setSession — storage", () => {
  it("test_set_session_stores_in_session_storage_not_local_storage", async () => {
    mockMe(ME_ACTIVE);

    await store.getState().setSession(VALID_JWT);

    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBe(VALID_JWT);
    expect(localStorage.getItem("mobeats_kb.access_token")).toBeNull();
    expect(localStorage.length).toBe(0);
  });
});

describe("clear — storage cleanup", () => {
  it("test_clear_removes_token_from_session_storage", async () => {
    mockMe(ME_ACTIVE);
    await store.getState().setSession(VALID_JWT);
    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBe(VALID_JWT);

    store.getState().clear();

    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBeNull();
    expect(store.getState().accessToken).toBeNull();
    expect(store.getState().status).toBe("anon");
  });
});

// ---------------------------------------------------------------------------
// Requirement: jwt-decodificado-a-claims (MODIFIED) — permissions come from GET /me,
// not the JWT payload.
// ---------------------------------------------------------------------------

describe("setSession — permissions resolved from GET /me, not the JWT payload", () => {
  it("test_set_session_populates_permissions_from_get_me_not_jwt_payload", async () => {
    // The JWT itself carries DIFFERENT org_id/project_ids/roles-shaped junk (which
    // setSession must never read) — proves the source really is GET /me.
    const jwtWithDecoyClaims = makeJwt({
      sub: "u-1",
      jti: "jti-xyz",
      exp: 9999999999,
      org_id: "decoy-org",
      project_ids: ["decoy-p"],
      roles_json: JSON.stringify({ "decoy-p": "org_admin" }),
    });
    mockMe(ME_ACTIVE);

    const result = await store.getState().setSession(jwtWithDecoyClaims);

    expect(result).toEqual({ ok: true });
    const { claims, status } = store.getState();
    expect(status).toBe("authed");
    expect(claims).toMatchObject({
      sub: "u-1",
      org_id: "org-1",
      project_ids: ["p-1", "p-2"],
      roles: { "p-1": "analyst", "p-2": "viewer" },
      jti: "jti-xyz",
      exp: 9999999999,
    });
  });

  it("accepts a token WITHOUT org_id or project_ids at all", async () => {
    const bareJwt = makeJwt({ sub: "u-1", jti: "jti-xyz", exp: 9999999999 });
    mockMe(ME_ACTIVE);

    const result = await store.getState().setSession(bareJwt);

    expect(result).toEqual({ ok: true });
    expect(store.getState().status).toBe("authed");
  });
});

// ---------------------------------------------------------------------------
// The 'resolving' state — token valid, GET /me in flight.
// ---------------------------------------------------------------------------

describe("setSession — 'resolving' state while GET /me is in flight", () => {
  it("stays 'resolving' (not 'no_access', not 'authed') while /me is pending, even for a token with no org_id/project_ids", async () => {
    // A pending fetch promise that never resolves during this test's lifetime —
    // lets us observe the state machine mid-flight.
    type MeFetchResponse = { ok: boolean; status: number; json: () => Promise<unknown> };
    let resolvePending!: (value: MeFetchResponse) => void;
    const pending = new Promise<MeFetchResponse>((resolve) => {
      resolvePending = resolve;
    });
    vi.stubGlobal("fetch", vi.fn().mockReturnValue(pending));

    const bareJwt = makeJwt({ sub: "u-1", jti: "jti-xyz", exp: 9999999999 });
    const promise = store.getState().setSession(bareJwt);

    // Synchronously right after calling setSession (before awaiting it) — the
    // identity-decode half already ran (it's before the first `await`).
    expect(store.getState().status).toBe("resolving");
    expect(store.getState().claims).toBeNull();
    expect(store.getState().accessToken).toBe(bareJwt);

    resolvePending({ ok: true, status: 200, json: async () => ME_ACTIVE });
    await promise;
    expect(store.getState().status).toBe("authed");
  });
});

// ---------------------------------------------------------------------------
// no_access — two distinguishable causes.
// ---------------------------------------------------------------------------

describe("setSession — GET /me resolves no_access", () => {
  it("test_set_session_no_access_when_status_is_inactive", async () => {
    mockMe({ org_id: "org-1", status: "inactive", project_ids: ["p-1"], roles: {} });

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({ ok: false, reason: "no_access", cause: "inactive_status" });
    expect(store.getState().status).toBe("anon");
    expect(store.getState().claims).toBeNull();
    expect(store.getState().accessToken).toBeNull();
  });

  it("test_set_session_no_access_when_project_ids_is_empty", async () => {
    mockMe({ org_id: "org-1", status: "active", project_ids: [], roles: {} });

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({ ok: false, reason: "no_access", cause: "empty_project_ids" });
    expect(store.getState().status).toBe("anon");
  });
});

// ---------------------------------------------------------------------------
// GET /me failing — MUST fail closed, never leave the user 'authed'.
// ---------------------------------------------------------------------------

describe("setSession — GET /me failing", () => {
  it("test_set_session_clears_store_when_get_me_fails: network error", async () => {
    mockMeNetworkFailure();

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({ ok: false, reason: "me_request_failed" });
    expect(store.getState().status).not.toBe("authed");
    expect(store.getState().status).toBe("anon");
    expect(store.getState().claims).toBeNull();
    expect(store.getState().accessToken).toBeNull();
  });

  it("test_set_session_clears_store_when_get_me_fails: HTTP 401", async () => {
    mockMe(ME_ACTIVE, false, 401);

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({ ok: false, reason: "me_request_failed" });
    expect(store.getState().status).toBe("anon");
  });

  it("test_set_session_clears_store_when_get_me_fails: HTTP 403", async () => {
    mockMe(ME_ACTIVE, false, 403);

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({ ok: false, reason: "me_request_failed" });
    expect(store.getState().status).toBe("anon");
  });

  it("never leaves claims populated with an empty/stale shape (no fail-open)", async () => {
    mockMeNetworkFailure();

    await store.getState().setSession(VALID_JWT);

    // Fail-closed means null claims, NOT `{ org_id: '', project_ids: [], roles: {} }` —
    // a caller must be unable to distinguish "resolved to nothing" from "unauthenticated".
    expect(store.getState().claims).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// Requirement: setSession MUST report WHY it rejected a token BEFORE ever calling
// GET /me — an unusable token never reaches the network.
// ---------------------------------------------------------------------------

describe("setSession — token-shape rejections never call GET /me", () => {
  it("reports an undecodable token as malformed without calling fetch", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);

    const result = await store.getState().setSession("not-a-jwt");

    expect(result).toEqual({ ok: false, reason: "malformed_token" });
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(store.getState().status).toBe("anon");
  });

  it("reports missing sub/jti/exp as missing_claims without calling fetch", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    const noIdentityJwt = makeJwt({});

    const result = await store.getState().setSession(noIdentityJwt);

    expect(result).toEqual({
      ok: false,
      reason: "missing_claims",
      missing: ["sub", "jti", "exp"],
    });
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("reports a single missing identity claim", async () => {
    const jwt = makeJwt({ sub: "u-1", exp: 9999999999 }); // jti absent

    const result = await store.getState().setSession(jwt);

    expect(result).toEqual({ ok: false, reason: "missing_claims", missing: ["jti"] });
  });

  it("rejects an already-expired token without calling fetch", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    const expiredJwt = makeJwt({ sub: "u-1", jti: "jti-exp", exp: 1 });

    const result = await store.getState().setSession(expiredJwt);

    expect(result).toEqual({ ok: false, reason: "expired" });
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(store.getState().status).toBe("anon");
    expect(store.getState().claims).toBeNull();
    expect(store.getState().accessToken).toBeNull();
    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// Requirement: OIDC ID token carries email + name (scope includes 'email profile').
// ---------------------------------------------------------------------------

describe("setSession — email and name extraction from the OIDC ID token", () => {
  it("test_set_session_populates_email_and_name_when_present", async () => {
    mockMe(ME_ACTIVE);
    const jwt = makeJwt({
      sub: "u-1",
      jti: "jti-xyz",
      exp: 9999999999,
      email: "ana@tekiio.com",
      name: "Ana García",
    });

    await store.getState().setSession(jwt);

    const { claims } = store.getState();
    expect(claims!.email).toBe("ana@tekiio.com");
    expect(claims!.name).toBe("Ana García");
    expect(claims!.sub).toBe("u-1");
    expect(store.getState().status).toBe("authed");
  });

  it("test_set_session_leaves_email_and_name_undefined_when_absent", async () => {
    mockMe(ME_ACTIVE);

    await store.getState().setSession(VALID_JWT);

    const { claims } = store.getState();
    expect(claims!.email).toBeUndefined();
    expect(claims!.name).toBeUndefined();
    expect(store.getState().status).toBe("authed");
  });
});

// ---------------------------------------------------------------------------
// Requirement: the eager rehydration at module load must not fail mute either.
// ---------------------------------------------------------------------------

describe("rehydrateFromSessionStorage", () => {
  it("authenticates from a valid stored token", async () => {
    mockMe(ME_ACTIVE);
    const { rehydrateFromSessionStorage, SESSION_STORAGE_KEY } = await import(
      "@/stores/authStore"
    );
    sessionStorage.setItem(SESSION_STORAGE_KEY, VALID_JWT);

    const result = await rehydrateFromSessionStorage(store);

    expect(result).toEqual({ ok: true });
    expect(store.getState().status).toBe("authed");
  });

  it("logs the reason when the stored token is refused (expired)", async () => {
    const { rehydrateFromSessionStorage, SESSION_STORAGE_KEY } = await import(
      "@/stores/authStore"
    );
    sessionStorage.setItem(
      SESSION_STORAGE_KEY,
      makeJwt({ sub: "u-1", jti: "jti-exp", exp: 1 })
    );
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    const result = await rehydrateFromSessionStorage(store);

    expect(result).toEqual({ ok: false, reason: "expired" });
    expect(errorSpy).toHaveBeenCalled();
    expect(errorSpy.mock.calls.flat().join(" ")).toContain("expired");
  });

  it("logs the cause when the stored token resolves no_access", async () => {
    mockMe({ org_id: "org-1", status: "inactive", project_ids: [], roles: {} });
    const { rehydrateFromSessionStorage, SESSION_STORAGE_KEY } = await import(
      "@/stores/authStore"
    );
    sessionStorage.setItem(SESSION_STORAGE_KEY, VALID_JWT);
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    const result = await rehydrateFromSessionStorage(store);

    expect(result).toEqual({ ok: false, reason: "no_access", cause: "inactive_status" });
    expect(errorSpy.mock.calls.flat().join(" ")).toContain("inactive_status");
  });

  it("does nothing and stays silent when there is no stored token", async () => {
    const { rehydrateFromSessionStorage } = await import("@/stores/authStore");
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    const result = await rehydrateFromSessionStorage(store);

    expect(result).toBeNull();
    expect(errorSpy).not.toHaveBeenCalled();
    expect(store.getState().status).toBe("anon");
  });
});

// ---------------------------------------------------------------------------
// token-en-memoria-nunca-localStorage — the REHYDRATION path
//
// These cover what `test_set_session_stores_in_session_storage_not_local_storage`
// above does NOT: the exported `rehydrateFromSessionStorage` entry point, and the
// no-op-when-empty property. The retired
// `test_auth_provider_rehydrates_from_session_storage_not_local_storage` simulated
// the storage read inline; this calls the real function, so a change to how
// rehydration reads storage is covered instead of duplicated in the test.
//
// Why the invariant is worth two entry points: `lib/auth/oidc.ts` overrides BOTH
// oidc-client-ts stores to sessionStorage, `stateStore` included — it defaults to
// localStorage in v3 and holds the PKCE verifier (AD-B6-2, XSS vector). A leak can
// therefore come from setSession OR from the module-load rehydration.
//
// `tests/e2e/token-storage.spec.ts` asserts the same thing more strongly, reading
// real localStorage keys in a real browser — but the Playwright suite is NOT wired
// into CI (`.gitlab/ci/test.yml` has no playwright job), so it does not run on a
// pipeline. Unit coverage here is what actually gates every commit.
// ---------------------------------------------------------------------------

describe("authStore — rehydration never touches localStorage", () => {
  it("test_rehydrates_from_session_storage_and_never_writes_local_storage", async () => {
    mockMe(ME_ACTIVE);
    sessionStorage.setItem(SESSION_STORAGE_KEY, VALID_JWT);

    const result = await rehydrateFromSessionStorage(store);

    expect(result?.ok).toBe(true);
    expect(store.getState().accessToken).toBe(VALID_JWT);
    expect(store.getState().status).toBe("authed");

    // The guard: nothing reached localStorage, under any key.
    expect(localStorage.length).toBe(0);
    expect(localStorage.getItem(SESSION_STORAGE_KEY)).toBeNull();
  });

  it("test_rehydration_is_a_noop_when_session_storage_is_empty", async () => {
    const fetchMock = mockMe(ME_ACTIVE);

    const result = await rehydrateFromSessionStorage(store);

    // No stored token -> null, and NO request: rehydration must not probe the
    // backend for a session that was never there.
    expect(result).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(store.getState().status).toBe("anon");
    expect(localStorage.length).toBe(0);
  });
});
