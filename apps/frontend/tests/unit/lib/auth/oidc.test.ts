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

  it("redirects with error=no_access when GET /me resolves an inactive user", async () => {
    stubMe({ org_id: "org-1", status: "inactive", project_ids: ["p-1"], roles: {} });
    mockSigninRedirectCallback.mockResolvedValueOnce({ id_token: IDENTITY_ONLY_JWT });
    const pushMock = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(pushMock);

    expect(pushMock).toHaveBeenCalledWith("/login?error=no_access");
  });

  it("redirects with error=no_access when GET /me resolves zero project_ids", async () => {
    stubMe({ org_id: "org-1", status: "active", project_ids: [], roles: {} });
    mockSigninRedirectCallback.mockResolvedValueOnce({ id_token: IDENTITY_ONLY_JWT });
    const pushMock = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(pushMock);

    expect(pushMock).toHaveBeenCalledWith("/login?error=no_access");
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
// Scenario: logout llama clear y signoutRedirect
// ---------------------------------------------------------------------------

describe("logout — revocación server-side del JTI", () => {
  // El logout era 100% client-side: se borraba la sesión del navegador pero el access
  // token seguía VÁLIDO hasta expirar. Ahora se avisa al backend (POST /auth/logout)
  // para que revoque el jti y la invalidación sea inmediata.

  it("llama a POST /auth/logout con el token, ANTES de limpiarlo", async () => {
    // El orden importa: la llamada necesita el token, así que revocar tiene que pasar
    // antes de clear(). Si se invierte, se manda un request sin Authorization.
    await authStore.getState().setSession(VALID_JWT);
    mockGetUser.mockResolvedValueOnce(null);
    const fetchSpy = vi.fn().mockResolvedValue({ ok: true, status: 204 });
    vi.stubGlobal("fetch", fetchSpy);

    const { logout } = await import("@/lib/auth/oidc");
    await logout();

    expect(fetchSpy).toHaveBeenCalledOnce();
    const [url, init] = fetchSpy.mock.calls[0];
    expect(String(url)).toContain("/auth/logout");
    expect(init.method).toBe("POST");
    expect(init.headers.Authorization).toBe(`Bearer ${VALID_JWT}`);
  });

  it("cierra la sesión local IGUAL si el backend falla", async () => {
    // LA invariante: la revocación es best-effort. Si un fallo del backend abortara el
    // logout, un hipo del servidor dejaría al usuario atrapado con la sesión abierta —
    // peor que el comportamiento anterior.
    await authStore.getState().setSession(VALID_JWT);
    mockGetUser.mockResolvedValueOnce(null);
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("backend caído")));

    const { logout } = await import("@/lib/auth/oidc");
    await logout();

    expect(authStore.getState().accessToken).toBeNull();
    expect(mockSignoutRedirect).toHaveBeenCalledOnce();
  });

  it("cierra la sesión local IGUAL si el backend responde error", async () => {
    // Un 500 (o un 401 porque el token ya estaba revocado) tampoco debe frenar nada.
    await authStore.getState().setSession(VALID_JWT);
    mockGetUser.mockResolvedValueOnce(null);
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 500 }));

    const { logout } = await import("@/lib/auth/oidc");
    await logout();

    expect(authStore.getState().accessToken).toBeNull();
    expect(mockSignoutRedirect).toHaveBeenCalledOnce();
  });

  it("no llama al backend si no hay token", async () => {
    // Sin token no hay jti que revocar, y el request saldría sin Authorization → 401.
    authStore.getState().clear();
    mockGetUser.mockResolvedValueOnce(null);
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);

    const { logout } = await import("@/lib/auth/oidc");
    await logout();

    expect(fetchSpy).not.toHaveBeenCalled();
    expect(mockSignoutRedirect).toHaveBeenCalledOnce();
  });
});

describe("logout", () => {
  it("test_logout_calls_clear_then_signout_redirect", async () => {
    // Set up active session first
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

  // Scenario: logout no deja token en sessionStorage
  it("test_logout_removes_token_from_session_storage", async () => {
    await authStore.getState().setSession(VALID_JWT);
    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBe(VALID_JWT);

    mockGetUser.mockResolvedValueOnce(null);

    const { logout } = await import("@/lib/auth/oidc");
    await logout();

    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBeNull();
  });

  it("passes id_token_hint when user has id_token", async () => {
    await authStore.getState().setSession(VALID_JWT);
    mockGetUser.mockResolvedValueOnce({ id_token: "id-tok-xyz" });

    const { logout } = await import("@/lib/auth/oidc");
    await logout();

    expect(mockSignoutRedirect).toHaveBeenCalledWith({ id_token_hint: "id-tok-xyz" });
  });

  // Scenario: con NEXT_PUBLIC_COGNITO_DOMAIN (perfil AWS) el logout NO usa signoutRedirect
  // (Cognito no expone end_session_endpoint) sino su /logout propio del hosted UI.
  it("test_logout_uses_cognito_logout_endpoint_when_domain_set", async () => {
    await authStore.getState().setSession(VALID_JWT);
    const assignSpy = vi.fn();
    const originalLocation = window.location;
    Object.defineProperty(window, "location", {
      configurable: true,
      value: { ...originalLocation, origin: "https://rag-kb-dev.tekiio.mobeats.io", assign: assignSpy },
    });
    const prevDomain = process.env.NEXT_PUBLIC_COGNITO_DOMAIN;
    process.env.NEXT_PUBLIC_COGNITO_DOMAIN = "mobeats-kb-dev.auth.us-east-1.amazoncognito.com";
    const clearSpy = vi.spyOn(authStore.getState(), "clear");

    try {
      const { logout } = await import("@/lib/auth/oidc");
      await logout();

      expect(clearSpy).toHaveBeenCalled();
      expect(mockSignoutRedirect).not.toHaveBeenCalled();
      expect(assignSpy).toHaveBeenCalledOnce();
      const url = assignSpy.mock.calls[0][0] as string;
      expect(url).toContain("https://mobeats-kb-dev.auth.us-east-1.amazoncognito.com/logout");
      expect(url).toContain("client_id=");
      expect(url).toContain("logout_uri=https%3A%2F%2Frag-kb-dev.tekiio.mobeats.io");
    } finally {
      Object.defineProperty(window, "location", { configurable: true, value: originalLocation });
      if (prevDomain === undefined) delete process.env.NEXT_PUBLIC_COGNITO_DOMAIN;
      else process.env.NEXT_PUBLIC_COGNITO_DOMAIN = prevDomain;
    }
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

    expect(redirectMock).toHaveBeenCalledWith("/login?error=no_access");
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
