/**
 * oidc.test.ts — tests for lib/auth/oidc.ts
 *
 * Spec requirements:
 * - oidc-login-redirecta-a-keycloak
 * - auth-callback-intercambia-code-por-token
 * - silent-renew-antes-del-vencimiento
 * - logout-limpia-token-y-revoca-sesion
 *
 * All tests mock oidc-client-ts UserManager. No real Keycloak calls.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { authStore } from "@/stores/authStore";
import { makeJwt } from "@/tests/unit/helpers/jwt";
import type { MeResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// GET /me — authStore.setSession calls this via raw `fetch` (not mocked by the
// oidc-client-ts mock below). Every test in this file that calls setSession
// (directly or through handleCallback/silentRenew/devAutoLogin) needs it stubbed,
// so it defaults to an "active, has projects" response in beforeEach and can be
// overridden per test.
// ---------------------------------------------------------------------------

const ME_ACTIVE: MeResponse = {
  org_id: "org-1",
  status: "active",
  project_ids: ["p-1"],
  roles: { "p-1": "analyst" },
};

let fetchMock: ReturnType<typeof vi.fn>;

/** Stubs global fetch to answer GET /me. Any OTHER fetch call in a test (e.g. the
 * revocation POST /auth/logout, or the dev token-request POST) is handled by that
 * test's own `vi.stubGlobal("fetch", ...)`, which replaces this stub entirely. */
function stubMe(body: MeResponse = ME_ACTIVE, ok = true, status = 200): void {
  fetchMock = vi.fn().mockResolvedValue({ ok, status, json: async () => body });
  vi.stubGlobal("fetch", fetchMock);
}

// ---------------------------------------------------------------------------
// Mock oidc-client-ts
// ---------------------------------------------------------------------------

const mockSigninRedirect = vi.fn().mockResolvedValue(undefined);
const mockSigninRedirectCallback = vi.fn();
const mockSigninSilent = vi.fn();
const mockSignoutRedirect = vi.fn().mockResolvedValue(undefined);
const mockGetUser = vi.fn().mockResolvedValue(null);

vi.mock("oidc-client-ts", () => {
  class MockUserManager {
    signinRedirect = mockSigninRedirect;
    signinRedirectCallback = mockSigninRedirectCallback;
    signinSilent = mockSigninSilent;
    signoutRedirect = mockSignoutRedirect;
    getUser = mockGetUser;
  }

  class MockWebStorageStateStore {
    constructor(_opts?: unknown) {}
  }

  return {
    UserManager: MockUserManager,
    WebStorageStateStore: MockWebStorageStateStore,
  };
});

// Identity-only — org_id/project_ids/roles_json are no longer read from the token
// by setSession (see authStore.ts), so they are deliberately absent here.
const VALID_JWT = makeJwt({ sub: "u-1", jti: "jti-xyz", exp: 9999999999 });
const NEW_JWT = makeJwt({ sub: "u-1", jti: "jti-new", exp: 9999999998 });

beforeEach(async () => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
  vi.clearAllMocks();
  stubMe(); // default: GET /me resolves active with project_ids — override per test.
  // Reset the singleton so each test gets a fresh UserManager
  const oidcModule = await import("@/lib/auth/oidc");
  // Force re-creation of UserManager by resetting module state
  // (achieved via vi.resetModules in some setups; here we rely on mock reset)
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

// ---------------------------------------------------------------------------
// Requirement: oidc-login-redirecta-a-keycloak
// Scenario: login() invoca signinRedirect del UserManager
// ---------------------------------------------------------------------------

describe("login", () => {
  it("test_login_redirects_to_keycloak_authorization_endpoint", async () => {
    const { login } = await import("@/lib/auth/oidc");

    await login();

    expect(mockSigninRedirect).toHaveBeenCalledOnce();
  });
});

// ---------------------------------------------------------------------------
// devAutoLogin — gated to the local Keycloak profile (identity-authz-and-areas
// tasks.md 4.5), NOT a bare NODE_ENV/env-flag check: NEXT_PUBLIC_DEV_AUTOLOGIN=true
// alone must not be enough to run the password grant when the app is pointed at
// Google — the grant only exists on Keycloak's Direct Access Grants route anyway.
// ---------------------------------------------------------------------------

describe("devAutoLogin — gated to the local Keycloak profile", () => {
  afterEach(() => {
    delete process.env.NEXT_PUBLIC_DEV_AUTOLOGIN;
    delete process.env.NEXT_PUBLIC_OIDC_ISSUER;
  });

  it("does nothing when NEXT_PUBLIC_DEV_AUTOLOGIN is unset, even against Keycloak", async () => {
    process.env.NEXT_PUBLIC_OIDC_ISSUER = "http://localhost:8080/realms/mobeats";
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);

    const { devAutoLogin } = await import("@/lib/auth/oidc");
    const result = await devAutoLogin();

    expect(result).toBe(false);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("refuses to run — and never makes a network request — when pointed at Google", async () => {
    process.env.NEXT_PUBLIC_DEV_AUTOLOGIN = "true";
    process.env.NEXT_PUBLIC_OIDC_ISSUER = "https://accounts.google.com";
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);

    const { devAutoLogin } = await import("@/lib/auth/oidc");
    const result = await devAutoLogin();

    expect(result).toBe(false);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("attempts the password grant when enabled against a Keycloak-shaped issuer", async () => {
    process.env.NEXT_PUBLIC_DEV_AUTOLOGIN = "true";
    process.env.NEXT_PUBLIC_OIDC_ISSUER = "http://localhost:8080/realms/mobeats";
    // Two DIFFERENT endpoints go through this same stubbed fetch: the token request
    // itself, and the GET /me that authStore.setSession fires right after — each
    // needs its own shaped response, or setSession reads an empty MeResponse and
    // refuses the session (see ME_ACTIVE / stubMe at the top of this file).
    const fetchSpy = vi.fn((url: string) => {
      if (String(url).includes("/protocol/openid-connect/token")) {
        return Promise.resolve({
          ok: true,
          json: async () => ({ access_token: VALID_JWT, refresh_token: "r-1", expires_in: 300 }),
        });
      }
      return Promise.resolve({ ok: true, status: 200, json: async () => ME_ACTIVE });
    });
    vi.stubGlobal("fetch", fetchSpy);

    const { devAutoLogin } = await import("@/lib/auth/oidc");
    const result = await devAutoLogin();

    expect(result).toBe(true);
    const [url] = fetchSpy.mock.calls[0];
    expect(String(url)).toBe("http://localhost:8080/realms/mobeats/protocol/openid-connect/token");
  });
});

// ---------------------------------------------------------------------------
// Requirement: auth-callback-intercambia-code-por-token
// Scenario: handleCallback extrae el token y llama setSession
// ---------------------------------------------------------------------------

describe("handleCallback", () => {
  it("test_handle_callback_calls_set_session_with_id_token", async () => {
    // El backend valida aud + custom claims que SOLO trae el ID token de Cognito (no el access).
    mockSigninRedirectCallback.mockResolvedValueOnce({
      id_token: VALID_JWT,
      profile: { sub: "u-1" },
    });

    const setSessionSpy = vi.spyOn(authStore.getState(), "setSession");
    const pushMock = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(pushMock);

    expect(setSessionSpy).toHaveBeenCalledWith(VALID_JWT);
  });

  // Scenario: handleCallback redirige a / tras exito
  // frontend-auth (delta) MODIFIED requirement auth-callback-intercambia-code-por-token:
  // the post-login landing moved from /chat to / (figma-shell-home-migration Fase 8) — /
  // is now the inicio module launcher, not a bare redirect, so the main entry flow must
  // land there instead of mid-workflow in chat.
  it("test_handle_callback_redirects_to_home_on_success", async () => {
    mockSigninRedirectCallback.mockResolvedValueOnce({
      id_token: VALID_JWT,
      profile: { sub: "u-1" },
    });

    const pushMock = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(pushMock);

    expect(pushMock).toHaveBeenCalledWith("/");
  });

  // Scenario: handleCallback limpia el store y redirige a /login en error
  it("test_handle_callback_clears_store_and_redirects_on_error", async () => {
    mockSigninRedirectCallback.mockRejectedValueOnce(new Error("invalid_grant"));

    const clearSpy = vi.spyOn(authStore.getState(), "clear");
    const pushMock = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(pushMock);

    expect(clearSpy).toHaveBeenCalled();
    expect(pushMock).toHaveBeenCalledWith("/login?error=callback_failed");
  });
});

// ---------------------------------------------------------------------------
// Requirement: the callback MUST tell apart a failed code exchange from a token the
// store refused, and it MUST NOT land on /chat when the session was never established.
//
// Before this, handleCallback pushed '/chat' unconditionally: a token without the
// custom claims left the store 'anon', AuthGuard bounced back to /login, and the user
// looped forever with no error on screen and nothing in the console.
// ---------------------------------------------------------------------------

describe("handleCallback — tells the failure reasons apart", () => {
  // sub/jti/exp present -> a shape-VALID identity token. Whether it ends up
  // 'authed' or 'no_access' now depends entirely on GET /me, not the token itself.
  const IDENTITY_ONLY_JWT = makeJwt({ sub: "u-1", jti: "j-1", exp: 9999999999 });
  const EXPIRED_JWT = makeJwt({ sub: "u-1", jti: "j-2", exp: 1 });

  it("redirects with error=inactive_account when GET /me resolves an inactive user", async () => {
    stubMe({ org_id: "org-1", status: "inactive", project_ids: ["p-1"], roles: {} });
    mockSigninRedirectCallback.mockResolvedValueOnce({ id_token: IDENTITY_ONLY_JWT });
    const pushMock = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(pushMock);

    expect(pushMock).toHaveBeenCalledWith("/login?error=inactive_account");
  });

  it("redirects with error=no_project_access when GET /me resolves zero project_ids", async () => {
    stubMe({ org_id: "org-1", status: "active", project_ids: [], roles: {} });
    mockSigninRedirectCallback.mockResolvedValueOnce({ id_token: IDENTITY_ONLY_JWT });
    const pushMock = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(pushMock);

    expect(pushMock).toHaveBeenCalledWith("/login?error=no_project_access");
  });

  it("does NOT land on /chat when the store refused the token", async () => {
    // The loop's root cause: /chat with an 'anon' store means AuthGuard sends the
    // user straight back to /login, forever.
    stubMe({ org_id: "org-1", status: "inactive", project_ids: ["p-1"], roles: {} });
    mockSigninRedirectCallback.mockResolvedValueOnce({ id_token: IDENTITY_ONLY_JWT });
    const pushMock = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(pushMock);

    expect(pushMock).not.toHaveBeenCalledWith("/chat");
    expect(authStore.getState().status).toBe("anon");
  });

  it("logs the no_access cause, so diagnosing takes the console and not the AWS CLI", async () => {
    stubMe({ org_id: "org-1", status: "inactive", project_ids: ["p-1"], roles: {} });
    mockSigninRedirectCallback.mockResolvedValueOnce({ id_token: IDENTITY_ONLY_JWT });
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(vi.fn());

    expect(errorSpy).toHaveBeenCalled();
    const logged = errorSpy.mock.calls.flat().join(" ");
    expect(logged).toContain("inactive_status");
  });

  it("logs which identity claims were missing when the JWT itself is incomplete", async () => {
    mockSigninRedirectCallback.mockResolvedValueOnce({
      id_token: makeJwt({ sub: "u-1" }), // jti/exp absent
    });
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(vi.fn());

    expect(errorSpy).toHaveBeenCalled();
    const logged = errorSpy.mock.calls.flat().join(" ");
    expect(logged).toContain("jti");
    expect(logged).toContain("exp");
  });

  it("reports an expired token as invalid_token, not as no_access", async () => {
    mockSigninRedirectCallback.mockResolvedValueOnce({ id_token: EXPIRED_JWT });
    const pushMock = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(pushMock);

    expect(pushMock).toHaveBeenCalledWith("/login?error=invalid_token");
  });

  it("keeps error=callback_failed when the code exchange itself fails", async () => {
    // A broken exchange (invalid_grant, redirect_uri mismatch, lost state) is a
    // DIFFERENT problem from a valid token without claims — same screen would hide it.
    mockSigninRedirectCallback.mockRejectedValueOnce(new Error("invalid_grant"));
    const pushMock = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(pushMock);

    expect(pushMock).toHaveBeenCalledWith("/login?error=callback_failed");
  });
});

// ---------------------------------------------------------------------------
// Requirement: silent-renew-antes-del-vencimiento
// Scenario: silentRenew actualiza el token en el store
// ---------------------------------------------------------------------------

describe("silentRenew", () => {
  it("test_silent_renew_calls_set_session_with_new_token", async () => {
    mockSigninSilent.mockResolvedValueOnce({ id_token: NEW_JWT });

    const setSessionSpy = vi.spyOn(authStore.getState(), "setSession");

    const { silentRenew } = await import("@/lib/auth/oidc");
    await silentRenew(vi.fn());

    expect(setSessionSpy).toHaveBeenCalledWith(NEW_JWT);
  });

  // Scenario: silentRenew limpia el store y redirige a login si signinSilent falla
  it("test_silent_renew_clears_and_redirects_on_failure", async () => {
    mockSigninSilent.mockRejectedValueOnce(new Error("login_required"));

    const clearSpy = vi.spyOn(authStore.getState(), "clear");
    const redirectMock = vi.fn();

    const { silentRenew } = await import("@/lib/auth/oidc");
    await silentRenew(redirectMock);

    expect(clearSpy).toHaveBeenCalled();
    expect(redirectMock).toHaveBeenCalledWith("/login");
  });

  // The other half of silentRenew's failure surface. Redirecting without saying why
  // leaves the same "it just kicked me out" report with an empty console.
  it("logs why the renewal failed instead of redirecting mute", async () => {
    mockSigninSilent.mockRejectedValueOnce(new Error("login_required"));
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    const { silentRenew } = await import("@/lib/auth/oidc");
    await silentRenew(vi.fn());

    expect(errorSpy).toHaveBeenCalled();
    expect(errorSpy.mock.calls.flat().join(" ")).toContain("login_required");
  });
});

// ---------------------------------------------------------------------------
// Requirement: logout-limpia-token-y-revoca-sesion
// Scenario: logout is purely client-side (identity-authz-and-areas §5) — no backend
// call and no IdP redirect for any IdP EXCEPT local Keycloak, which still publishes
// `end_session_endpoint` and keeps its SLO. A test asserting a `fetch` that no longer
// happens is worse than no test: it would get "fixed" by re-adding a call to a route
// (`POST /auth/logout`) that was deleted along with the whole blacklist it fed.
// ---------------------------------------------------------------------------

describe("logout — no server-side revocation call exists anymore", () => {
  it("never calls fetch, regardless of outcome", async () => {
    delete process.env.NEXT_PUBLIC_OIDC_ISSUER;
    await authStore.getState().setSession(VALID_JWT);
    // No mockGetUser queueing here on purpose: with the issuer unset (not
    // Keycloak-shaped), logout() returns before ever calling manager.getUser() — a
    // queued mockResolvedValueOnce would go unconsumed and leak into whichever LATER
    // test is the next one to actually call getUser().
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);

    const { logout } = await import("@/lib/auth/oidc");
    await logout();

    expect(fetchSpy).not.toHaveBeenCalled();
  });
});

describe("logout — Google/production (no end_session_endpoint)", () => {
  // Google (and the retired Cognito) publish no `end_session_endpoint` in OIDC
  // discovery — `signoutRedirect()` resolves that endpoint and cannot work without
  // one. An unset/non-Keycloak-shaped NEXT_PUBLIC_OIDC_ISSUER reproduces that case —
  // the same shape check `_isLocalKeycloakProfile` uses.
  afterEach(() => {
    delete process.env.NEXT_PUBLIC_OIDC_ISSUER;
  });

  it("clears the session and does not attempt signoutRedirect", async () => {
    delete process.env.NEXT_PUBLIC_OIDC_ISSUER;
    await authStore.getState().setSession(VALID_JWT);
    const clearSpy = vi.spyOn(authStore.getState(), "clear");

    const { logout } = await import("@/lib/auth/oidc");
    await logout();

    expect(clearSpy).toHaveBeenCalled();
    expect(mockSignoutRedirect).not.toHaveBeenCalled();
    expect(mockGetUser).not.toHaveBeenCalled();
  });

  it("removes the token from sessionStorage", async () => {
    delete process.env.NEXT_PUBLIC_OIDC_ISSUER;
    await authStore.getState().setSession(VALID_JWT);
    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBe(VALID_JWT);

    const { logout } = await import("@/lib/auth/oidc");
    await logout();

    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBeNull();
  });
});

describe("logout — local Keycloak (SLO still applies)", () => {
  afterEach(() => {
    delete process.env.NEXT_PUBLIC_OIDC_ISSUER;
  });

  it("test_logout_calls_clear_then_signout_redirect", async () => {
    process.env.NEXT_PUBLIC_OIDC_ISSUER = "http://localhost:8080/realms/mobeats";
    await authStore.getState().setSession(VALID_JWT);
    mockGetUser.mockResolvedValueOnce(null);

    const clearSpy = vi.spyOn(authStore.getState(), "clear");

    const { logout } = await import("@/lib/auth/oidc");
    await logout();

    expect(clearSpy).toHaveBeenCalled();
    expect(mockSignoutRedirect).toHaveBeenCalledOnce();

    // Verify clear was called before signoutRedirect (order matters)
    const clearOrder = clearSpy.mock.invocationCallOrder[0];
    const signoutOrder = mockSignoutRedirect.mock.invocationCallOrder[0];
    expect(clearOrder).toBeLessThan(signoutOrder);
  });

  it("passes id_token_hint when user has id_token", async () => {
    process.env.NEXT_PUBLIC_OIDC_ISSUER = "http://localhost:8080/realms/mobeats";
    await authStore.getState().setSession(VALID_JWT);
    mockGetUser.mockResolvedValueOnce({ id_token: "id-tok-xyz" });

    const { logout } = await import("@/lib/auth/oidc");
    await logout();

    expect(mockSignoutRedirect).toHaveBeenCalledWith({ id_token_hint: "id-tok-xyz" });
  });
});

// ---------------------------------------------------------------------------
// silentRenew — null user response
// ---------------------------------------------------------------------------

describe("silentRenew — null response", () => {
  it("handles null returned by signinSilent gracefully", async () => {
    mockSigninSilent.mockResolvedValueOnce(null);

    const setSessionSpy = vi.spyOn(authStore.getState(), "setSession");

    const { silentRenew } = await import("@/lib/auth/oidc");
    await silentRenew(vi.fn());

    // No error, setSession not called when user is null
    expect(setSessionSpy).not.toHaveBeenCalled();
  });
});

// ---------------------------------------------------------------------------
// silentRenew has the SAME mute-failure hole as handleCallback: signinSilent can
// resolve fine and still hand back a token the store refuses. setSession then wipes
// the session and, without a redirect, the user is left on a protected page with an
// 'anon' store — the loop again, one step removed.
// ---------------------------------------------------------------------------

describe("silentRenew — token refused by the store", () => {
  it("redirects with the reason when GET /me resolves no_access for the renewed token", async () => {
    stubMe({ org_id: "org-1", status: "inactive", project_ids: ["p-1"], roles: {} });
    mockSigninSilent.mockResolvedValueOnce({
      id_token: makeJwt({ sub: "u-1", jti: "j-9", exp: 9999999999 }),
    });
    const redirectMock = vi.fn();
    vi.spyOn(console, "error").mockImplementation(() => {});

    const { silentRenew } = await import("@/lib/auth/oidc");
    await silentRenew(redirectMock);

    expect(redirectMock).toHaveBeenCalledWith("/login?error=inactive_account");
    expect(authStore.getState().status).toBe("anon");
  });

  it("does not redirect when the renewed token is accepted", async () => {
    mockSigninSilent.mockResolvedValueOnce({ id_token: NEW_JWT });
    const redirectMock = vi.fn();

    const { silentRenew } = await import("@/lib/auth/oidc");
    await silentRenew(redirectMock);

    expect(redirectMock).not.toHaveBeenCalled();
    expect(authStore.getState().status).toBe("authed");
  });
});
