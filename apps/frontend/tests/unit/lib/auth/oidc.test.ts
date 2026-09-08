/**
 * oidc.test.ts — tests for lib/auth/oidc.ts
 *
 * Spec requirements:
 * - oidc-login-redirecta-a-keycloak
 * - auth-callback-intercambia-code-por-token
 * - (silent-renew-antes-del-vencimiento RETIRED: design D8 — Google answers its
 *   authorize endpoint with X-Frame-Options: DENY, so the hidden-iframe transport
 *   signinSilent needs does not exist)
 * - logout-limpia-token-y-revoca-sesion
 *
 * login/handleCallback no longer go through oidc-client-ts at all — we own the PKCE
 * start and the backend owns the exchange. The UserManager mock remains for the
 * Keycloak-only paths (devAutoLogin, logout SLO).
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { authStore } from "@/stores/authStore";
import { makeJwt } from "@/tests/unit/helpers/jwt";
import type { MeResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// GET /me — authStore.setSession calls this via raw `fetch` (not mocked by the
// oidc-client-ts mock below). Every test in this file that calls setSession
// (directly or through handleCallback/devAutoLogin) needs it stubbed,
// so it defaults to an "active, has projects" response in beforeEach and can be
// overridden per test.
// ---------------------------------------------------------------------------

const ME_ACTIVE: MeResponse = {
  org_id: "org-1",
  status: "active",
  // PR2b: el gate de sesion perdio el disyunto `project_ids`, asi que un
  // `/me` sin `area_access` y sin `is_admin` ahora es NO-ACCESO. Estas
  // fixtures miden otra cosa (el flujo OIDC, el guard de ruta), asi que
  // declaran acceso para no fallar por una razon que no es la suya.
  area_access: [{ area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"] , is_own_area: false }],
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

const mockSignoutRedirect = vi.fn().mockResolvedValue(undefined);
const mockGetUser = vi.fn().mockResolvedValue(null);

vi.mock("oidc-client-ts", () => {
  class MockUserManager {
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
// login() — we own the PKCE start now (design D9)
//
// It no longer calls signinRedirect(): the BACKEND performs the code exchange
// (Google refuses it without client_secret), so the code_verifier has to be ours to
// hand over, and oidc-client-ts keeps its own inside library-internal stateStore keys.
// ---------------------------------------------------------------------------

describe("login", () => {
  beforeEach(() => {
    process.env.NEXT_PUBLIC_OIDC_ISSUER = "https://accounts.google.com";
    process.env.NEXT_PUBLIC_OIDC_CLIENT_ID = "client-123";
    process.env.NEXT_PUBLIC_OIDC_REDIRECT_URI = "https://app.test/auth/callback";
  });

  it("test_login_redirects_to_the_idp_authorization_endpoint", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign, search: "" });

    const { login } = await import("@/lib/auth/oidc");
    await login();

    expect(assign).toHaveBeenCalledOnce();
    const url = new URL(assign.mock.calls[0][0] as string);
    expect(url.origin + url.pathname).toBe("https://accounts.google.com/o/oauth2/v2/auth");
    expect(url.searchParams.get("client_id")).toBe("client-123");
    expect(url.searchParams.get("redirect_uri")).toBe("https://app.test/auth/callback");
  });

  it("test_user_manager_configured_with_pkce_s256", async () => {
    // Same requirement as before the rewrite, now satisfied by our own code: the
    // authorization request MUST carry an S256 challenge. `plain` would offer no
    // protection over sending the bare code.
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign, search: "" });

    const { login } = await import("@/lib/auth/oidc");
    await login();

    const url = new URL(assign.mock.calls[0][0] as string);
    expect(url.searchParams.get("code_challenge_method")).toBe("S256");
    expect(url.searchParams.get("code_challenge")).toBeTruthy();
  });

  it("stores the flow secret in sessionStorage and NOTHING in localStorage", async () => {
    // Risk R6. The verifier is a flow secret; localStorage outlives the tab and is
    // readable by any script that reaches the origin.
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign, search: "" });

    const { login } = await import("@/lib/auth/oidc");
    await login();

    expect(sessionStorage.getItem("mobeats_kb.pkce_verifier")).toBeTruthy();
    expect(localStorage.length).toBe(0);
  });

  it("does not ask the IdP for offline access", async () => {
    // Design D7: no provider refresh token is wanted, and not asking is what
    // guarantees there is none to leak.
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign, search: "" });

    const { login } = await import("@/lib/auth/oidc");
    await login();

    const url = new URL(assign.mock.calls[0][0] as string);
    expect(url.searchParams.get("access_type")).toBeNull();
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
// handleCallback() — posts the code to OUR backend (design D1)
//
// It no longer calls signinRedirectCallback(). The exchange happens server-side, so
// this reads the code and state off the URL, checks the state against the flow this
// browser started, and trades the code for OUR session token at POST /auth/session.
// ---------------------------------------------------------------------------

/** Puts a callback URL in place and seeds a matching stored flow. */
async function seedCallback(params: string, matchState = true): Promise<string> {
  const { beginFlow } = await import("@/lib/auth/pkce");
  const flow = await beginFlow();
  const search = matchState ? `${params}&state=${flow.state}` : params;
  vi.stubGlobal("location", { ...window.location, search, assign: vi.fn() });
  return flow.verifier;
}

/** Stubs POST /auth/session, then GET /me for the setSession that follows. */
function stubSessionExchange(
  body: unknown,
  { ok = true, status = 200 }: { ok?: boolean; status?: number } = {},
): ReturnType<typeof vi.fn> {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce({ ok, status, json: async () => body })
    .mockResolvedValue({ ok: true, status: 200, json: async () => ME_ACTIVE });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("handleCallback", () => {
  it("test_handle_callback_calls_set_session_with_the_backend_session_token", async () => {
    const verifier = await seedCallback("?code=abc");
    const fetchMock = stubSessionExchange({ session_token: VALID_JWT, expires_at: 1 });
    const setSessionSpy = vi.spyOn(authStore.getState(), "setSession");

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(vi.fn());

    // The token stored is OURS, not the IdP's.
    expect(setSessionSpy).toHaveBeenCalledWith(VALID_JWT);
    // And the verifier reached the backend — without it the exchange cannot work.
    const posted = JSON.parse(String(fetchMock.mock.calls[0][1].body));
    expect(posted).toMatchObject({ code: "abc", code_verifier: verifier });
  });

  it("test_handle_callback_redirects_to_home_on_success", async () => {
    await seedCallback("?code=abc");
    stubSessionExchange({ session_token: VALID_JWT, expires_at: 1 });
    const push = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(push);

    expect(push).toHaveBeenCalledWith("/");
  });

  it("refuses a callback whose state does not match — the CSRF case", async () => {
    // And it must NOT reach the backend: a code from a flow this browser did not start
    // has no business being exchanged.
    await seedCallback("?code=abc&state=forged", false);
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const push = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(push);

    expect(fetchMock).not.toHaveBeenCalled();
    expect(push).toHaveBeenCalledWith("/login?error=callback_failed");
  });

  it("clears the stored verifier even when the callback fails — single use", async () => {
    // A verifier left behind could be replayed against a second code, which is the
    // reuse PKCE exists to prevent.
    await seedCallback("?code=abc&state=forged", false);
    vi.stubGlobal("fetch", vi.fn());

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(vi.fn());

    expect(sessionStorage.getItem("mobeats_kb.pkce_verifier")).toBeNull();
  });

  it("reports an IdP-side error without inventing a more specific cause", async () => {
    await seedCallback("?error=access_denied");
    vi.stubGlobal("fetch", vi.fn());
    const push = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(push);

    expect(push).toHaveBeenCalledWith("/login?error=callback_failed");
  });

  it("test_handle_callback_clears_store_and_redirects_on_error", async () => {
    await seedCallback("?code=abc");
    stubSessionExchange({ title: "Unauthorized" }, { ok: false, status: 401 });
    const clearSpy = vi.spyOn(authStore.getState(), "clear");
    const push = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(push);

    expect(clearSpy).toHaveBeenCalled();
    expect(push).toHaveBeenCalledWith("/login?error=callback_failed");
  });
});

describe("handleCallback — tells the failure reasons apart", () => {
  it.each([
    ["inactive_account"],
    ["access_check_failed"],
    ["invalid_token"],
  ])("forwards the backend's %s code to the login page", async (code) => {
    // Design D11: the backend discloses the causes that are safe to disclose as a
    // Problem Detail `code`, and they map onto messages the login page already has.
    await seedCallback("?code=abc");
    stubSessionExchange({ title: "Unauthorized", code }, { ok: false, status: 401 });
    const push = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(push);

    expect(push).toHaveBeenCalledWith(`/login?error=${code}`);
  });

  it("test_handle_callback_redirects_with_unauthorized_domain_error_code", async () => {
    // identity-provisioning (frontend-auth ADDED requirement
    // el-callback-oidc-muestra-un-mensaje-distinto-para-dominio-no-autorizado):
    // POST /auth/session's `code: "unauthorized_domain"` MUST redirect to a
    // DISTINCT ?error=, not the generic callback_failed the array above already
    // covers for the other three known codes.
    await seedCallback("?code=abc");
    stubSessionExchange(
      { title: "Unauthorized", code: "unauthorized_domain" },
      { ok: false, status: 401 },
    );
    const push = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(push);

    expect(push).toHaveBeenCalledWith("/login?error=unauthorized_domain");
    expect(push).not.toHaveBeenCalledWith("/login?error=callback_failed");
  });

  it("falls back to the generic code when the backend sends one it does not know", async () => {
    // The `code` crosses a trust boundary. Forwarding an unrecognised value would put
    // whatever the response said into the URL and render a raw key at the user.
    await seedCallback("?code=abc");
    stubSessionExchange(
      { title: "Unauthorized", code: "something_invented" },
      { ok: false, status: 401 },
    );
    const push = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(push);

    expect(push).toHaveBeenCalledWith("/login?error=callback_failed");
  });

  it("survives a non-JSON error body instead of throwing a parse error", async () => {
    await seedCallback("?code=abc");
    const fetchMock = vi.fn().mockResolvedValueOnce({
      ok: false,
      status: 502,
      json: async () => {
        throw new SyntaxError("Unexpected token <");
      },
    });
    vi.stubGlobal("fetch", fetchMock);
    const push = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(push);

    expect(push).toHaveBeenCalledWith("/login?error=callback_failed");
  });

  it("redirects with no_project_access when GET /me resolves no grant on any axis", async () => {
    // The token is OURS and valid here, so this is an access-level denial that only
    // GET /me can see — the backend cannot, because zero grants is not a login failure.
    await seedCallback("?code=abc");
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ session_token: VALID_JWT, expires_at: 1 }),
      })
      .mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({ ...ME_ACTIVE, is_admin: false, area_access: [] }),
        // PR2b: el caso "cero acceso en cualquier eje" se escribe con
        // `area_access: []` y sin `is_admin`. `project_ids` era el tercer
        // disyunto del gate y murio con `role_grants`; nombrarlo aca ya no
        // construiria el caso, porque nadie lo lee.
      });
    vi.stubGlobal("fetch", fetchMock);
    const push = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(push);

    expect(push).toHaveBeenCalledWith("/login?error=no_project_access");
  });

  it("does NOT land on / when the store refused the token", async () => {
    await seedCallback("?code=abc");
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ session_token: VALID_JWT, expires_at: 1 }),
      })
      .mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({ ...ME_ACTIVE, status: "inactive" }),
      });
    vi.stubGlobal("fetch", fetchMock);
    const push = vi.fn();

    const { handleCallback } = await import("@/lib/auth/oidc");
    await handleCallback(push);

    expect(push).not.toHaveBeenCalledWith("/");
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
