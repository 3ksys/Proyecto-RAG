/**
 * oidc.ts — OIDC PKCE auth via oidc-client-ts.
 *
 * Design §2 (AD-B6-2): Authorization Code + PKCE, public client mobeats-frontend.
 * UserManager configured with WebStorageStateStore(sessionStorage) — NEVER localStorage.
 * Env vars: NEXT_PUBLIC_OIDC_ISSUER, NEXT_PUBLIC_OIDC_CLIENT_ID, NEXT_PUBLIC_OIDC_REDIRECT_URI.
 *
 * Methods exported: login, handleCallback, silentRenew, logout.
 *
 * NOTE: router.push/replace must be injected or called here via window.location
 * for non-React contexts (logout/renew failure redirects). In tests these are mocked.
 */

import { UserManager, WebStorageStateStore } from "oidc-client-ts";
import { authStore } from "@/stores/authStore";

// ---------------------------------------------------------------------------
// UserManager singleton
// ---------------------------------------------------------------------------

function createUserManager(): UserManager {
  return new UserManager({
    authority: process.env.NEXT_PUBLIC_OIDC_ISSUER ?? "",
    client_id: process.env.NEXT_PUBLIC_OIDC_CLIENT_ID ?? "",
    redirect_uri: process.env.NEXT_PUBLIC_OIDC_REDIRECT_URI ?? "",
    scope: "openid profile email",
    response_type: "code",
    // PKCE + S256 is ON by default in oidc-client-ts v3 for response_type:'code'
    // (disablePKCE defaults to false). There is NO `pkce_method` setting in v3 — setting it
    // was a silently-dropped no-op (fronted by a false @ts-expect-error), so it is removed.
    // BOTH stores MUST be sessionStorage — NEVER localStorage (XSS / Riesgo R6):
    //   userStore  holds the access token / user;
    //   stateStore holds the PKCE code_verifier + signin state DURING the flow. Its v3
    //   default is localStorage, so WITHOUT this override the flow secret leaks to
    //   localStorage — the exact XSS hole AD-B6-2/R6 forbids.
    userStore: new WebStorageStateStore({ store: window.sessionStorage }),
    stateStore: new WebStorageStateStore({ store: window.sessionStorage }),
  });
}

// Lazy singleton — avoids SSR issues (window is not available server-side)
let _userManager: UserManager | null = null;

export function getUserManager(): UserManager {
  if (!_userManager) {
    _userManager = createUserManager();
  }
  return _userManager;
}

// ---------------------------------------------------------------------------
// login — redirects to Keycloak authorization endpoint
// ---------------------------------------------------------------------------

/**
 * Initiates OIDC PKCE login flow.
 * Redirects browser to Keycloak authorization endpoint.
 * The PKCE code_verifier is written to the stateStore — configured above to
 * sessionStorage (NOT localStorage), so the flow secret never lands in localStorage.
 */
export async function login(): Promise<void> {
  await getUserManager().signinRedirect();
}

// ---------------------------------------------------------------------------
// devAutoLogin — TEMPORARY demo bypass (gated by NEXT_PUBLIC_DEV_AUTOLOGIN)
// ---------------------------------------------------------------------------

/**
 * DEV/DEMO ONLY — skips the interactive Keycloak login by obtaining a REAL token
 * via the OAuth2 Resource Owner Password grant (Direct Access Grants) for the seeded
 * local user, then seeding authStore directly. Returns true if a session was set.
 *
 * Gated by NEXT_PUBLIC_DEV_AUTOLOGIN === "true" — when off, the normal PKCE login is
 * untouched. NEVER enable outside local/demo: it bakes throwaway dev credentials into
 * the client bundle and bypasses the interactive flow. The token IS real (Keycloak
 * still validates it on the backend), so this is purely a UX shortcut, not an auth hole.
 */
export async function devAutoLogin(): Promise<boolean> {
  if (process.env.NEXT_PUBLIC_DEV_AUTOLOGIN !== "true") return false;

  const issuer = process.env.NEXT_PUBLIC_OIDC_ISSUER ?? "";
  const clientId = process.env.NEXT_PUBLIC_OIDC_CLIENT_ID ?? "";
  const username = process.env.NEXT_PUBLIC_DEV_USERNAME ?? "analyst-local";
  const password = process.env.NEXT_PUBLIC_DEV_PASSWORD ?? "analyst-local-dev";

  try {
    const resp = await fetch(`${issuer}/protocol/openid-connect/token`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        client_id: clientId,
        grant_type: "password",
        username,
        password,
        scope: "openid profile email",
      }),
    });
    if (!resp.ok) return false;
    const data: { access_token?: string } = await resp.json();
    if (!data.access_token) return false;
    authStore.getState().setSession(data.access_token);
    return authStore.getState().status === "authed";
  } catch {
    return false;
  }
}

// ---------------------------------------------------------------------------
// handleCallback — exchanges authorization code for tokens
// ---------------------------------------------------------------------------

/**
 * Handles the OIDC redirect callback (app/auth/callback page).
 * Exchanges the authorization code for an access token (PKCE).
 * On success: calls authStore.setSession(token) and navigates to /chat.
 * On error: calls authStore.clear() and navigates to /login?error=callback_failed.
 */
export async function handleCallback(
  push: (path: string) => void = (path) => {
    window.location.href = path;
  }
): Promise<void> {
  try {
    const user = await getUserManager().signinRedirectCallback();
    authStore.getState().setSession(user.access_token);
    push("/chat");
  } catch {
    authStore.getState().clear();
    push("/login?error=callback_failed");
  }
}

// ---------------------------------------------------------------------------
// silentRenew — refreshes token without user interaction
// ---------------------------------------------------------------------------

/**
 * Attempts silent token renewal (prompt=none).
 * On success: calls authStore.setSession(newToken).
 * On failure: calls authStore.clear() and navigates to /login.
 */
export async function silentRenew(
  redirect: (path: string) => void = (path) => {
    window.location.href = path;
  }
): Promise<void> {
  try {
    const user = await getUserManager().signinSilent({ prompt: "none" });
    if (user) {
      authStore.getState().setSession(user.access_token);
    }
  } catch {
    authStore.getState().clear();
    redirect("/login");
  }
}

// ---------------------------------------------------------------------------
// logout — clears local state and redirects to Keycloak SLO
// ---------------------------------------------------------------------------

/**
 * Logs out: clears authStore (memory + sessionStorage), then redirects to Keycloak
 * Single Logout (SLO) via signoutRedirect.
 */
export async function logout(): Promise<void> {
  authStore.getState().clear();

  const manager = getUserManager();
  // Get id_token_hint from current user object if available
  const user = await manager.getUser().catch(() => null);
  await manager.signoutRedirect(
    user?.id_token ? { id_token_hint: user.id_token } : undefined
  );
}
