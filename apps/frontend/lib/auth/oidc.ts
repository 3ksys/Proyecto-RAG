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
import { authStore, type SetSessionResult } from "@/stores/authStore";

// ---------------------------------------------------------------------------
// Failure reporting — why the login bounced
// ---------------------------------------------------------------------------

/**
 * Codes carried to /login?error=<code>. The login page maps each one to a message,
 * so adding a code here without a message is a TYPE ERROR, not a blank screen.
 *
 * D6 has THREE ways to deny access (no `users` row for the email, `inactive`, zero
 * `project_ids`), but the frontend can only tell TWO of them apart:
 * - `inactive_account`   : GET /me succeeded and says `status !== 'active'`. Operator
 *                          action: reactivate the user.
 * - `no_project_access`  : GET /me succeeded, `status === 'active'`, `project_ids` is
 *                          empty. Operator action: grant a `role_grants` row.
 * - `access_check_failed`: GET /me itself FAILED (network, 5xx, timeout, OR a 401
 *                          because no `users` row exists for this email at all — the
 *                          third D6 cause). These are indistinguishable from here: a
 *                          401 with no body discriminator looks identical to a
 *                          transient outage. Rather than invent a specific message
 *                          for a cause we cannot actually confirm, this is an HONEST
 *                          GENERIC: "we could not confirm your access" — true in both
 *                          cases, and it does not claim retrying will fix a "no
 *                          account" situation it can't tell apart from a blip.
 * - invalid_token        : the JWT itself is unreadable/expired — retrying/re-login
 *                          may work (the token, not the identity, is the problem).
 * - callback_failed      : the authorization-code exchange itself failed
 *                          (invalid_grant, redirect_uri mismatch, lost PKCE state).
 */
export type LoginErrorCode =
  | "inactive_account"
  | "no_project_access"
  | "access_check_failed"
  | "invalid_token"
  | "callback_failed";

type SetSessionFailure = Extract<SetSessionResult, { ok: false }>;

/**
 * Derives the /login?error=<code> from WHY setSession refused the token/session.
 *
 * `no_access` needs its `cause` field to pick between the two distinguishable
 * messages, which a flat `Record<reason, code>` map cannot express — hence a
 * function instead of the lookup table this replaced.
 */
function errorCodeForFailure(failure: SetSessionFailure): LoginErrorCode {
  switch (failure.reason) {
    case "missing_claims":
    case "malformed_token":
    case "expired":
      // The JWT itself is unusable — an identity-shape problem, not an access
      // decision (org_id/project_ids/roles no longer live on the token at all,
      // see authStore.ts).
      return "invalid_token";
    case "no_access":
      return failure.cause === "inactive_status" ? "inactive_account" : "no_project_access";
    case "me_request_failed":
      return "access_check_failed";
  }
}

/**
 * Logs WHY the token/session was refused and returns the code for the /login redirect.
 *
 * The console line is the whole point: before it, diagnosing this meant reading the
 * redirect chain in the Network tab and decoding the ID token by hand to find out
 * which claim was absent. Now the reason (and, for no_access, the specific cause) is
 * right there.
 */
function reportRejectedToken(failure: SetSessionFailure, origin: string): LoginErrorCode {
  let detail: string;
  if (failure.reason === "missing_claims") {
    detail =
      `ID token is missing required claims: ${failure.missing.join(", ")}. ` +
      "The token itself is malformed/incomplete (identity, not permissions).";
  } else if (failure.reason === "no_access") {
    detail =
      `GET /me resolved no usable access for this identity (cause: ${failure.cause}). ` +
      "An admin must create/activate the user row and grant a role.";
  } else if (failure.reason === "me_request_failed") {
    detail =
      "GET /me failed (network/HTTP error, or no `users` row exists for this " +
      "identity at all — indistinguishable from here) — session cleared, fail-closed.";
  } else {
    detail = `ID token rejected: ${failure.reason}.`;
  }

  console.error(`[auth] ${origin}: ${detail}`);

  return errorCodeForFailure(failure);
}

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
// Module-level dev session state. Kept in memory (NOT localStorage): the refresh
// token + renewal timer survive SPA navigation but are re-bootstrapped on reload
// (devAutoLogin runs again, or the sessionStorage access token rehydrates).
let _devRefreshToken: string | null = null;
let _devRenewTimer: ReturnType<typeof setTimeout> | null = null;

/**
 * True when the configured OIDC issuer is shaped like a Keycloak realm URL — local
 * dev's IdP, and the only one that still supports a password grant / RP-initiated
 * logout in this codebase. False for Google (`accounts.google.com`) and for the
 * retired Cognito user pool.
 *
 * Two things are gated on this rather than a bare `NODE_ENV`/env-flag check —
 * "gate on what the issuer actually is", not "gate on which build this happens to
 * be":
 * - `devAutoLogin`'s password grant only exists on Keycloak's Direct Access Grants
 *   route (`${issuer}/protocol/openid-connect/token`, see `_devTokenRequest` below).
 *   `NEXT_PUBLIC_DEV_AUTOLOGIN` alone is not enough: a build wrongly flipped to
 *   `true` while pointed at Google should still refuse to run the bypass, in ANY
 *   environment, not only ones NODE_ENV happens to call "production".
 * - `logout()`'s RP-initiated SLO (`signoutRedirect`) resolves `end_session_endpoint`
 *   from OIDC discovery metadata. Google publishes none (verified against
 *   `https://accounts.google.com/.well-known/openid-configuration` —
 *   identity-authz-and-areas), so calling it there would throw trying to build a
 *   URL for an endpoint that doesn't exist. Keycloak's realm-shaped issuer is the
 *   one case known to publish one.
 */
function _isLocalKeycloakProfile(): boolean {
  const issuer = process.env.NEXT_PUBLIC_OIDC_ISSUER ?? "";
  return issuer.includes("/realms/");
}

function _isDevAutoLogin(): boolean {
  return process.env.NEXT_PUBLIC_DEV_AUTOLOGIN === "true" && _isLocalKeycloakProfile();
}

/**
 * Schedule a proactive refresh ~60s BEFORE the access token expires, so it never
 * actually lapses (no 401 → no clear() → no redirect to /login → no flicker).
 */
function _scheduleDevRenew(expiresInSec: number): void {
  if (_devRenewTimer) clearTimeout(_devRenewTimer);
  const delayMs = Math.max(expiresInSec - 60, 5) * 1000;
  _devRenewTimer = setTimeout(() => {
    void devRenew();
  }, delayMs);
}

/**
 * Perform an OAuth2 token request (password or refresh_token grant), seed the
 * authStore, stash the refresh token, and schedule the next proactive renewal.
 * Returns true if a valid session was established.
 */
async function _devTokenRequest(body: Record<string, string>): Promise<boolean> {
  const issuer = process.env.NEXT_PUBLIC_OIDC_ISSUER ?? "";
  try {
    const resp = await fetch(`${issuer}/protocol/openid-connect/token`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams(body),
    });
    if (!resp.ok) return false;
    const data: { access_token?: string; refresh_token?: string; expires_in?: number } =
      await resp.json();
    if (!data.access_token) return false;
    const result = await authStore.getState().setSession(data.access_token);
    if (!result.ok) return false;
    _devRefreshToken = data.refresh_token ?? _devRefreshToken;
    _scheduleDevRenew(data.expires_in ?? 300);
    return true;
  } catch {
    return false;
  }
}

export async function devAutoLogin(): Promise<boolean> {
  if (!_isDevAutoLogin()) return false;
  const clientId = process.env.NEXT_PUBLIC_OIDC_CLIENT_ID ?? "";
  const username = process.env.NEXT_PUBLIC_DEV_USERNAME ?? "analyst-local";
  const password = process.env.NEXT_PUBLIC_DEV_PASSWORD ?? "analyst-local-dev";
  return _devTokenRequest({
    client_id: clientId,
    grant_type: "password",
    username,
    password,
    scope: "openid profile email",
  });
}

/**
 * Renew the dev session. Tries the refresh_token grant first (silent, keeps the
 * session alive); falls back to a fresh password-grant login if the refresh token
 * is missing/expired. Used by the proactive timer and by the 401 interceptor.
 */
export async function devRenew(): Promise<boolean> {
  if (!_isDevAutoLogin()) return false;
  const clientId = process.env.NEXT_PUBLIC_OIDC_CLIENT_ID ?? "";
  if (_devRefreshToken) {
    const refreshed = await _devTokenRequest({
      client_id: clientId,
      grant_type: "refresh_token",
      refresh_token: _devRefreshToken,
    });
    if (refreshed) return true;
  }
  // Refresh token expired / absent → re-login transparently with the password grant.
  return devAutoLogin();
}

// ---------------------------------------------------------------------------
// handleCallback — exchanges authorization code for tokens
// ---------------------------------------------------------------------------

/**
 * Handles the OIDC redirect callback (app/auth/callback page).
 * Exchanges the authorization code for an access token (PKCE).
 * On success: calls authStore.setSession(token) and navigates to / (inicio).
 * On failure: navigates to /login?error=<code> — see LoginErrorCode.
 *
 * It navigates to / ONLY when the store actually went 'authed'. Pushing the landing
 * route with an 'anon' store is what created the infinite login loop: AuthGuard
 * immediately replaced back to /login, the IdP session was still valid so the next
 * attempt came straight back here, and nothing ever said why.
 *
 * frontend-auth (delta) MODIFIED requirement auth-callback-intercambia-code-por-token
 * (figma-shell-home-migration Fase 8): the landing target moved from /chat to / —
 * `/` is now the inicio module launcher, not a bare redirect, so the main entry flow
 * lands there instead of mid-workflow in chat. Batches #2/#3 of the migration are
 * free to change this again if the entry point moves once more.
 */
export async function handleCallback(
  push: (path: string) => void = (path) => {
    window.location.href = path;
  }
): Promise<void> {
  try {
    const user = await getUserManager().signinRedirectCallback();
    // Mandamos el ID token al backend, NO el access token. El backend valida aud=client_id
    // (require_aud) y firma/expiración; en Cognito SOLO el ID token trae aud + jti. Los
    // permisos (org_id/project_ids/roles) ya NO vienen del token (ni del lado del backend
    // ni del store) — authStore.setSession los resuelve llamando GET /me.
    if (!user.id_token) throw new Error("OIDC callback returned no id_token");

    const result = await authStore.getState().setSession(user.id_token);
    if (!result.ok) {
      // setSession already cleared the store. Report the reason instead of pretending
      // the login worked — the user gets a message, the dev gets a console line.
      push(`/login?error=${reportRejectedToken(result, "callback")}`);
      return;
    }

    push("/");
  } catch (err) {
    // The code exchange itself failed — a DIFFERENT problem from a token without
    // claims, and it must not be collapsed into the same message.
    console.error("[auth] callback: authorization code exchange failed.", err);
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
 *
 * A renewal can SUCCEED at the IdP and still hand back a token the store refuses (a
 * user whose claims were revoked mid-session). setSession then wipes the session, so
 * staying put would leave the user on a protected page with an 'anon' store — the same
 * silent bounce as the callback. That case redirects with its reason too.
 */
export async function silentRenew(
  redirect: (path: string) => void = (path) => {
    window.location.href = path;
  }
): Promise<void> {
  try {
    const user = await getUserManager().signinSilent({ prompt: "none" });
    if (user?.id_token) {
      // Ver handleCallback: usamos el ID token (trae aud + jti), no el access token.
      const result = await authStore.getState().setSession(user.id_token);
      if (!result.ok) {
        redirect(`/login?error=${reportRejectedToken(result, "silent renew")}`);
      }
    }
  } catch (err) {
    // Logged for the same reason as everything else here: a redirect with no
    // explanation is the "it just kicked me out" report with an empty console.
    console.error("[auth] silent renew: token renewal failed.", err);
    authStore.getState().clear();
    redirect("/login");
  }
}

// ---------------------------------------------------------------------------
// logout — purely client-side (identity-authz-and-areas §5)
// ---------------------------------------------------------------------------

/**
 * Logs out: clears authStore (memory + sessionStorage). That is the WHOLE contract
 * for every IdP except local Keycloak — no backend call, no IdP redirect.
 *
 * Why no backend call: `POST /auth/logout` and the `jti` blacklist it revoked were
 * BOTH removed (identity-authz-and-areas §5) — Google ID tokens carry no stable
 * `jti`, so there is no blacklist key to insert. Revoking a session server-side is
 * still possible, but it is now exclusively an ADMIN action
 * (`users.status='inactive'`, `users.tokens_valid_from`), never something the
 * user's own logout button triggers. Calling the old route here would hit a 404.
 *
 * Why no IdP redirect for Google: Google publishes no `end_session_endpoint`
 * (verified against `https://accounts.google.com/.well-known/openid-configuration`),
 * and `UserManager.signoutRedirect()` resolves that endpoint from OIDC discovery —
 * it cannot work without one. Cognito had the exact same gap (its hosted-UI-specific
 * `/logout` branch this replaced existed only because of it) and is retired anyway.
 *
 * Local Keycloak is the ONE exception: it DOES publish `end_session_endpoint`, so
 * `signoutRedirect()` (SLO — Single Logout) still runs there, gated by
 * `_isLocalKeycloakProfile()` (see its docstring) rather than attempted
 * unconditionally, which would throw against every other configured issuer.
 */
export async function logout(): Promise<void> {
  authStore.getState().clear();

  if (!_isLocalKeycloakProfile()) {
    return;
  }

  const manager = getUserManager();
  const user = await manager.getUser().catch(() => null);
  await manager.signoutRedirect(
    user?.id_token ? { id_token_hint: user.id_token } : undefined
  );
}
