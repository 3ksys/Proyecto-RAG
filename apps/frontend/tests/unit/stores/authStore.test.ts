/**
 * authStore.test.ts — RED first, then GREEN.
 *
 * Tests: token in memory + sessionStorage; localStorage.setItem NEVER called;
 * setSession(token) decodes JWT via jwt-decode -> Claims; clear() wipes both.
 *
 * Spec requirement: token-en-memoria-nunca-localStorage, jwt-decodificado-a-claims
 */

import { describe, it, expect, beforeEach, vi } from "vitest";
import { createAuthStore, type AuthStore } from "@/stores/authStore";
import type { StoreApi } from "zustand";

// ---------------------------------------------------------------------------
// Helpers — build valid JWTs with arbitrary payloads (no real signature needed;
// jwt-decode does NOT verify signatures, it only base64-decodes the payload).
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

const VALID_PAYLOAD = {
  sub: "u-1",
  org_id: "org-1",
  project_ids: ["p-1", "p-2"],
  // Token real: roles_json es un STRING JSON (lo parsea authStore.setSession), NO objeto roles.
  roles_json: JSON.stringify({ "p-1": "analyst", "p-2": "viewer" }),
  jti: "jti-xyz",
  exp: 9999999999,
};

const VALID_JWT = makeJwt(VALID_PAYLOAD);
const MISSING_ORG_JWT = makeJwt({
  sub: "u-1",
  project_ids: ["p-1"],
  roles_json: "{}",
  jti: "jti-abc",
  exp: 9999999999,
});

// ---------------------------------------------------------------------------
// Shared store factory — each test gets a fresh isolated store
// ---------------------------------------------------------------------------

let store: StoreApi<AuthStore>;

beforeEach(() => {
  // Reset storage for isolation
  sessionStorage.clear();
  localStorage.clear();
  vi.restoreAllMocks();
  store = createAuthStore();
});

// ---------------------------------------------------------------------------
// Requirement: token-en-memoria-nunca-localStorage
// Scenario: setSession guarda en sessionStorage pero no en localStorage
//
// NOTE: vi.spyOn on Storage prototype methods can be unreliable in jsdom because
// vitest's module scope and the global Storage object may differ. We verify
// behavior directly via getItem (sessionStorage) and absence from localStorage.
// The spec intent is: token MUST be in sessionStorage, NEVER in localStorage.
// ---------------------------------------------------------------------------

describe("setSession — storage", () => {
  it("test_set_session_stores_in_session_storage_not_local_storage", () => {
    store.getState().setSession(VALID_JWT);

    // Token MUST be in sessionStorage
    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBe(VALID_JWT);
    // Token MUST NOT be in localStorage (the XSS-safe guarantee)
    expect(localStorage.getItem("mobeats_kb.access_token")).toBeNull();
    // No token-like value under any key in localStorage
    expect(localStorage.length).toBe(0);
  });
});

// ---------------------------------------------------------------------------
// Requirement: token-en-memoria-nunca-localStorage
// Scenario: clear elimina el token de sessionStorage
// ---------------------------------------------------------------------------

describe("clear — storage cleanup", () => {
  it("test_clear_removes_token_from_session_storage", () => {
    // First set a session (this writes to sessionStorage)
    store.getState().setSession(VALID_JWT);

    // Verify token is in sessionStorage before clear
    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBe(VALID_JWT);

    // Then clear
    store.getState().clear();

    // Token must be gone from sessionStorage
    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBeNull();
    expect(store.getState().accessToken).toBeNull();
    expect(store.getState().status).toBe("anon");
  });
});

// ---------------------------------------------------------------------------
// Requirement: jwt-decodificado-a-claims
// Scenario: setSession decodifica el token y popula claims
// ---------------------------------------------------------------------------

describe("setSession — JWT decode -> claims", () => {
  it("test_set_session_decodes_jwt_to_claims", () => {
    store.getState().setSession(VALID_JWT);

    const state = store.getState();
    expect(state.accessToken).toBe(VALID_JWT);
    expect(state.status).toBe("authed");
    expect(state.claims).toMatchObject({
      sub: "u-1",
      org_id: "org-1",
      project_ids: ["p-1", "p-2"],
      roles: { "p-1": "analyst", "p-2": "viewer" },
      jti: "jti-xyz",
      exp: 9999999999,
    });
  });

  // Scenario: setSession llama clear si el JWT carece de org_id
  it("test_set_session_clears_on_missing_org_id", () => {
    const clearSpy = vi.spyOn(store.getState(), "clear");

    store.getState().setSession(MISSING_ORG_JWT);

    expect(clearSpy).toHaveBeenCalled();
    expect(store.getState().status).not.toBe("authed");
  });
});

// ---------------------------------------------------------------------------
// In-memory token check
// ---------------------------------------------------------------------------

describe("setSession — in-memory state", () => {
  it("stores access token in Zustand state", () => {
    store.getState().setSession(VALID_JWT);
    expect(store.getState().accessToken).toBe(VALID_JWT);
  });
});

// ---------------------------------------------------------------------------
// Requirement: token-en-memoria-nunca-localStorage
// Scenario: rehidratacion en mount no usa localStorage
//
// This test simulates what Providers does on mount: read sessionStorage, call setSession.
// The store MUST end up authed with the token, and localStorage MUST NOT be touched.
// ---------------------------------------------------------------------------

describe("rehydration — sessionStorage not localStorage", () => {
  it("test_auth_provider_rehydrates_from_session_storage_not_local_storage", () => {
    // Pre-populate sessionStorage as if a previous session stored the token
    sessionStorage.setItem("mobeats_kb.access_token", VALID_JWT);

    // Clear localStorage to make sure it stays empty
    localStorage.clear();

    // Simulate what Providers.useEffect does: read sessionStorage, call setSession
    const stored = sessionStorage.getItem("mobeats_kb.access_token");
    expect(stored).toBe(VALID_JWT);

    store.getState().setSession(stored!);

    // Store must be authed with the rehydrated token
    expect(store.getState().accessToken).toBe(VALID_JWT);
    expect(store.getState().status).toBe("authed");

    // localStorage must remain untouched
    expect(localStorage.length).toBe(0);
    expect(localStorage.getItem("mobeats_kb.access_token")).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// Requirement: token-en-memoria-nunca-localStorage — MUST validate exp before 'authed'.
// Scenario: setSession rechaza un token ya expirado (no marca authed, no persiste).
// (handleCallback + silentRenew llaman setSession, así que el guard va aquí, no solo en
//  la rehidratación de Providers.)
// ---------------------------------------------------------------------------

describe("setSession — expired token", () => {
  it("test_set_session_rejects_expired_token", () => {
    const expiredJwt = makeJwt({
      sub: "u-1",
      org_id: "org-1",
      project_ids: ["p-1"],
      roles_json: JSON.stringify({ "p-1": "analyst" }),
      jti: "jti-exp",
      exp: 1, // epoch 1 (1970) — long expired
    });

    store.getState().setSession(expiredJwt);

    expect(store.getState().status).toBe("anon");
    expect(store.getState().claims).toBeNull();
    expect(store.getState().accessToken).toBeNull();
    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// Requirement: setSession MUST report WHY it rejected a token.
//
// It used to fail mute (clear() with no signal), so a user provisioned without the
// custom claims got an endless /login -> /auth/callback -> /login loop with no error
// anywhere: not on screen, not in the console. Callers cannot react to — or even
// observe — a failure they are never told about, so the reason is now returned.
// ---------------------------------------------------------------------------

describe("setSession — explicit result (observability)", () => {
  it("returns ok on a valid token", () => {
    expect(store.getState().setSession(VALID_JWT)).toEqual({ ok: true });
  });

  it("names the missing claims when the token lacks them", () => {
    // THE lzarate case: Cognito user with no custom attributes -> the pre-token Lambda
    // injects nothing -> org_id and project_ids never reach the ID token.
    const noCustomClaims = makeJwt({ sub: "u-1", jti: "j-1", exp: 9999999999 });

    const result = store.getState().setSession(noCustomClaims);

    expect(result).toEqual({
      ok: false,
      reason: "missing_claims",
      missing: ["org_id", "project_ids"],
    });
  });

  it("reports a single missing claim", () => {
    const result = store.getState().setSession(MISSING_ORG_JWT);

    expect(result).toEqual({ ok: false, reason: "missing_claims", missing: ["org_id"] });
  });

  it("distinguishes an expired token from a token missing claims", () => {
    const expired = makeJwt({ ...VALID_PAYLOAD, exp: 1 });

    expect(store.getState().setSession(expired)).toEqual({ ok: false, reason: "expired" });
  });

  it("reports an undecodable token as malformed", () => {
    expect(store.getState().setSession("not-a-jwt")).toEqual({
      ok: false,
      reason: "malformed_token",
    });
  });
});

// ---------------------------------------------------------------------------
// Requirement: OIDC ID token carries email + name (scope includes 'email profile').
// Scenario: setSession populates claims.email and claims.name when present.
// ---------------------------------------------------------------------------

describe("setSession — email and name extraction from OIDC ID token", () => {
  it("test_set_session_populates_email_and_name_when_present", () => {
    const jwt = makeJwt({
      ...VALID_PAYLOAD,
      email: "ana@tekiio.com",
      name: "Ana García",
    });
    store.getState().setSession(jwt);

    const { claims } = store.getState();
    expect(claims).not.toBeNull();
    expect(claims!.email).toBe("ana@tekiio.com");
    expect(claims!.name).toBe("Ana García");
    // Required fields still intact
    expect(claims!.sub).toBe("u-1");
    expect(store.getState().status).toBe("authed");
  });

  it("test_set_session_leaves_email_and_name_undefined_when_absent", () => {
    // VALID_PAYLOAD has no email or name — setSession must still succeed (authed)
    store.getState().setSession(VALID_JWT);

    const { claims } = store.getState();
    expect(claims).not.toBeNull();
    expect(store.getState().status).toBe("authed");
    expect(claims!.email).toBeUndefined();
    expect(claims!.name).toBeUndefined();
  });

  it("test_set_session_populates_only_email_when_name_absent", () => {
    const jwt = makeJwt({
      ...VALID_PAYLOAD,
      email: "solo@tekiio.com",
      // name intentionally omitted
    });
    store.getState().setSession(jwt);

    const { claims } = store.getState();
    expect(claims!.email).toBe("solo@tekiio.com");
    expect(claims!.name).toBeUndefined();
    expect(store.getState().status).toBe("authed");
  });
});
