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
import { makeJwt } from "@/tests/unit/helpers/jwt";
import type { StoreApi } from "zustand";

// ---------------------------------------------------------------------------
// Helpers — build valid JWTs with arbitrary payloads (no real signature needed;
// jwt-decode does NOT verify signatures, it only base64-decodes the payload).
// ---------------------------------------------------------------------------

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
// Requirement: a claim that is PRESENT but empty carries no authorization, so it must
// be refused like an absent one (fail-closed).
//
// Checking only undefined/null let an empty org_id or an empty project_ids array
// through to status 'authed' with an empty tenant scope: the user gets in and sees
// nothing, because RLS keeps them out of every row. That is a WORSE symptom than the
// login loop — the app looks empty instead of broken.
// ---------------------------------------------------------------------------

describe("setSession — empty claims are refused like missing ones", () => {
  it("refuses an empty-string org_id", () => {
    const jwt = makeJwt({ ...VALID_PAYLOAD, org_id: "" });

    expect(store.getState().setSession(jwt)).toEqual({
      ok: false,
      reason: "missing_claims",
      missing: ["org_id"],
    });
    expect(store.getState().status).toBe("anon");
  });

  it("refuses a whitespace-only org_id", () => {
    const jwt = makeJwt({ ...VALID_PAYLOAD, org_id: "   " });

    expect(store.getState().setSession(jwt)).toEqual({
      ok: false,
      reason: "missing_claims",
      missing: ["org_id"],
    });
  });

  it("refuses an empty project_ids array", () => {
    // What an empty custom:project_ids CSV produces upstream.
    const jwt = makeJwt({ ...VALID_PAYLOAD, project_ids: [] });

    expect(store.getState().setSession(jwt)).toEqual({
      ok: false,
      reason: "missing_claims",
      missing: ["project_ids"],
    });
    expect(store.getState().status).toBe("anon");
  });

  it("names every empty claim, not just the first", () => {
    const jwt = makeJwt({ ...VALID_PAYLOAD, org_id: "", project_ids: [] });

    expect(store.getState().setSession(jwt)).toEqual({
      ok: false,
      reason: "missing_claims",
      missing: ["org_id", "project_ids"],
    });
  });

  it("still accepts a token whose claims are all non-empty", () => {
    // Guard against over-tightening: exp is a NUMBER and must not be caught by an
    // emptiness check meant for strings and arrays.
    expect(store.getState().setSession(VALID_JWT)).toEqual({ ok: true });
    expect(store.getState().status).toBe("authed");
  });
});

// ---------------------------------------------------------------------------
// Requirement: the eager rehydration at module load must not fail mute either.
//
// It runs on every hard reload. When the stored token is stale or tampered it wipes
// the session and AuthGuard bounces to a bare /login — same blank screen, different
// entry point. It cannot redirect (no router at module scope), but it MUST say why.
// ---------------------------------------------------------------------------

describe("rehydrateFromSessionStorage", () => {
  it("authenticates from a valid stored token", async () => {
    const { rehydrateFromSessionStorage, SESSION_STORAGE_KEY } = await import(
      "@/stores/authStore"
    );
    sessionStorage.setItem(SESSION_STORAGE_KEY, VALID_JWT);

    expect(rehydrateFromSessionStorage(store)).toEqual({ ok: true });
    expect(store.getState().status).toBe("authed");
  });

  it("logs the reason when the stored token is refused", async () => {
    const { rehydrateFromSessionStorage, SESSION_STORAGE_KEY } = await import(
      "@/stores/authStore"
    );
    sessionStorage.setItem(SESSION_STORAGE_KEY, makeJwt({ ...VALID_PAYLOAD, exp: 1 }));
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    const result = rehydrateFromSessionStorage(store);

    expect(result).toEqual({ ok: false, reason: "expired" });
    expect(errorSpy).toHaveBeenCalled();
    expect(errorSpy.mock.calls.flat().join(" ")).toContain("expired");
  });

  it("does nothing and stays silent when there is no stored token", async () => {
    const { rehydrateFromSessionStorage } = await import("@/stores/authStore");
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    expect(rehydrateFromSessionStorage(store)).toBeNull();
    expect(errorSpy).not.toHaveBeenCalled();
    expect(store.getState().status).toBe("anon");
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

// ---------------------------------------------------------------------------
// 4R correction transaction, finding C3: `roles_json` is NOT in `requiredFields`, and
// the try/catch around its parse used to fail COMPLETELY silently (a bare comment, no
// console.*). That silence is part of what turned a roleless/misprovisioned session
// into an operator-invisible dead end. `setSession` must still succeed and fail closed
// (roles={}) — denying is correct — but the operator must now be able to see it
// happened, consistent with the existing logged path this same file already covers
// (`rehydrateFromSessionStorage` -> `console.error`, "setSession — explicit result").
// ---------------------------------------------------------------------------

describe("setSession — malformed roles_json is not silently swallowed (4R correction, finding C3)", () => {
  it("test_malformed_roles_json_warns_and_fails_closed: invalid JSON in roles_json logs a console.warn and still authenticates with roles={}", () => {
    const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
    const jwt = makeJwt({
      sub: "u-1",
      org_id: "org-1",
      project_ids: ["p-1"],
      roles_json: "{not valid json",
      jti: "jti-bad",
      exp: 9999999999,
    });

    const result = store.getState().setSession(jwt);

    expect(result).toEqual({ ok: true });
    expect(store.getState().claims?.roles).toEqual({});
    expect(warnSpy).toHaveBeenCalledWith(expect.stringContaining("roles_json"));
  });

  it("test_non_object_roles_json_warns_and_fails_closed: roles_json parsing to a non-object logs a console.warn and still authenticates with roles={}", () => {
    const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
    const jwt = makeJwt({
      sub: "u-1",
      org_id: "org-1",
      project_ids: ["p-1"],
      roles_json: JSON.stringify(42),
      jti: "jti-bad-2",
      exp: 9999999999,
    });

    const result = store.getState().setSession(jwt);

    expect(result).toEqual({ ok: true });
    expect(store.getState().claims?.roles).toEqual({});
    expect(warnSpy).toHaveBeenCalledWith(expect.stringContaining("roles_json"));
  });

  it("test_valid_roles_json_does_not_warn: a well-formed roles_json object never triggers the warning", () => {
    const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});

    store.getState().setSession(VALID_JWT);

    expect(warnSpy).not.toHaveBeenCalled();
  });
});

// ---------------------------------------------------------------------------
// Requirement: jwt-decodificado-a-claims (MODIFIED) — project_ids MUST be validated by
// SHAPE at this boundary, not only by presence. A cast (`decoded.project_ids as
// string[]`) is compile-time only and lets any runtime shape through unchecked.
// ---------------------------------------------------------------------------

describe("setSession — project_ids shape guard", () => {
  it("test_project_ids_single_string_normalized_to_array", () => {
    const jwt = makeJwt({
      ...VALID_PAYLOAD,
      project_ids: "proj-1" as unknown as string[],
    });

    const result = store.getState().setSession(jwt);

    expect(result).toEqual({ ok: true });
    expect(store.getState().claims?.project_ids).toEqual(["proj-1"]);
    expect(store.getState().status).toBe("authed");
  });

  it("test_project_ids_invalid_shape_rejects_token", () => {
    const clearSpy = vi.spyOn(store.getState(), "clear");
    const jwt = makeJwt({
      ...VALID_PAYLOAD,
      project_ids: 42 as unknown as string[],
    });

    const result = store.getState().setSession(jwt);

    // RELI-002: assert the RETURNED reason, not just that clear() ran.
    // `oidc.ts` routes malformed_token -> invalid_token ("retrying may work")
    // but missing_claims -> no_access ("an operator must fix your attributes").
    // A regression that reclassified a shape violation would keep clear() being
    // called and still show every affected user the wrong, actionable-sounding
    // message -- so the spy alone cannot detect it.
    expect(result).toEqual({ ok: false, reason: "malformed_token" });
    expect(clearSpy).toHaveBeenCalled();
    expect(store.getState().status).not.toBe("authed");
  });

  it("test_project_ids_array_with_non_string_elements_rejects_token", () => {
    const clearSpy = vi.spyOn(store.getState(), "clear");
    const jwt = makeJwt({
      ...VALID_PAYLOAD,
      project_ids: [1, 2] as unknown as string[],
    });

    const result = store.getState().setSession(jwt);

    // RELI-002: assert the RETURNED reason, not just that clear() ran.
    // `oidc.ts` routes malformed_token -> invalid_token ("retrying may work")
    // but missing_claims -> no_access ("an operator must fix your attributes").
    // A regression that reclassified a shape violation would keep clear() being
    // called and still show every affected user the wrong, actionable-sounding
    // message -- so the spy alone cannot detect it.
    expect(result).toEqual({ ok: false, reason: "malformed_token" });
    expect(clearSpy).toHaveBeenCalled();
    expect(store.getState().status).not.toBe("authed");
  });

  it("test_project_ids_array_with_blank_string_element_rejects_token", () => {
    // RISK-101: the two branches of normalizeProjectIds disagreed on strictness --
    // the scalar branch required a non-blank string, the array branch only checked
    // the type -- so `[""]` and `["", "real-id"]` slipped through. `isClaimAbsent`
    // does not catch it either: for arrays it only tests `length === 0`.
    //
    // A blank element is not cosmetic. `chat/page.tsx` auto-selects `projectIds[0]`,
    // so a LEADING blank becomes the active project id, is persisted, and every
    // later query is refused 403 by the backend -- a self-locking session built
    // from a token the backend itself would have rejected outright. The blank is
    // second here on purpose: it proves the guard rejects the whole claim rather
    // than tolerating a bad element that happens to sit behind a good one.
    const clearSpy = vi.spyOn(store.getState(), "clear");
    const jwt = makeJwt({
      ...VALID_PAYLOAD,
      project_ids: ["proj-1", "   "] as unknown as string[],
    });

    const result = store.getState().setSession(jwt);

    expect(result).toEqual({ ok: false, reason: "malformed_token" });
    expect(clearSpy).toHaveBeenCalled();
    expect(store.getState().claims).toBeNull();
    expect(store.getState().status).not.toBe("authed");
  });

  it("test_project_ids_blank_scalar_is_owned_by_the_presence_guard", () => {
    // Pins the BOUNDARY between the two guards, which is not where it looks.
    //
    // A blank single-value claim never reaches the shape guard: `isClaimAbsent`
    // runs first and, for a string, tests `trim() === ""` -- so `"   "` is an
    // ABSENT claim and comes back as `missing_claims`, not `malformed_token`.
    // That is the better of the two answers: `oidc.ts` routes missing_claims to
    // `no_access` ("an operator must fix your attributes"), which is exactly what
    // a whitespace-valued IdP attribute needs to say.
    //
    // Discovered by mutation: dropping `trim()` from the shared `isUsable`
    // predicate broke this input too, yet ONLY the array test went red -- the
    // scalar branch's blank check is unreachable, while the same check is
    // load-bearing for array ELEMENTS (isClaimAbsent only tests `length === 0`
    // for arrays). The predicate stays shared and written once regardless;
    // splitting it to be strict for elements and loose for scalars would
    // recreate the RISK-101 asymmetry this change exists to remove.
    //
    // This test earns its keep by failing if the blank check ever leaves
    // `isClaimAbsent`: the reason would silently become `malformed_token` and
    // every affected user would be told to retry instead of to contact an
    // operator.
    const clearSpy = vi.spyOn(store.getState(), "clear");
    const jwt = makeJwt({
      ...VALID_PAYLOAD,
      project_ids: "   " as unknown as string[],
    });

    const result = store.getState().setSession(jwt);

    expect(result).toEqual({
      ok: false,
      reason: "missing_claims",
      missing: ["project_ids"],
    });
    expect(clearSpy).toHaveBeenCalled();
    expect(store.getState().status).not.toBe("authed");
  });
});
