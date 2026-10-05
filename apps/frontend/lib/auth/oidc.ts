/**
 * oidc.ts — OIDC PKCE auth via oidc-client-ts.
 *
 * Design §2 (AD-B6-2): Authorization Code + PKCE, public client mobeats-frontend.
 * UserManager configured with WebStorageStateStore(sessionStorage) — NEVER localStorage.
 * Env vars: NEXT_PUBLIC_OIDC_ISSUER, NEXT_PUBLIC_OIDC_CLIENT_ID, NEXT_PUBLIC_OIDC_REDIRECT_URI.
 *
 * Methods exported: login, handleCallback, logout.
 *
 * silentRenew is GONE (design D8). It used signinSilent({prompt:'none'}), which
 * oidc-client-ts implements with a hidden iframe, and Google answers its authorize
 * endpoint with `X-Frame-Options: DENY` (measured with curl). The transport does not
 * exist, so removing it deletes code that would be dead rather than dropping a feature.
 * A 401 now means expired or revoked, and neither is recoverable without a fresh login.
 *
 * NOTE: router.push/replace must be injected or called here via window.location
 * for non-React contexts (logout/renew failure redirects). In tests these are mocked.
 */

import { UserManager, WebStorageStateStore } from "oidc-client-ts";
import { authStore, type SetSessionResult } from "@/stores/authStore";
import { authorizationUrl, beginFlow, consumeFlow } from "@/lib/auth/pkce";
import { broadcastLogout } from "@/lib/auth/sessionHandoff";

// ---------------------------------------------------------------------------
// Failure reporting — why the login bounced
// ---------------------------------------------------------------------------

/**
 * Codes carried to /login?error=<code>. The login page maps each one to a message,
 * so adding a code here without a message is a TYPE ERROR, not a blank screen.
 *
 * D6 has THREE ways to deny access (no `users` row for the email, `inactive`, no
 * grant on any axis), but the frontend can only tell TWO of them apart:
 * - `inactive_account`   : GET /me succeeded and says `status !== 'active'`. Operator
 *                          action: reactivate the user.
 * - `no_project_access`  : GET /me succeeded, `status === 'active'`, and the identity
 *                          holds NO grant on either axis — `area_access` empty,
 *                          `project_ids` empty, and not an Admin. Operator action:
 *                          assign the user an Area and a Level.
 *                          (The code name still says "project"; it predates the
 *                          Area/Level model and renaming it would churn the message
 *                          keys and both locales for no behavioural gain. What was
 *                          actually WRONG was the remedy it named — `role_grants`,
 *                          the axis the new model never populates — and that is
 *                          fixed here and in the copy.)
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
 * - unauthorized_domain  : `POST /auth/session` rejected the token's own `hd` claim
 *                          against the configured Google Workspace domain(s)
 *                          (identity-provisioning, ADDED requirement
 *                          `el-retorno-de-google-distingue-dominio-no-autorizado-de-
 *                          otras-fallas`). Distinguishable from `callback_failed`
 *                          because it is the ONE cause a legitimate user can fix
 *                          themselves (pick the right account) — the message MUST
 *                          NOT enumerate which domains ARE authorized (that would
 *                          leak the org's access surface to an unauthenticated
 *                          caller).
 */
export const LOGIN_ERROR_CODES = [
  "inactive_account",
  "no_project_access",
  "access_check_failed",
  "invalid_token",
  "callback_failed",
  "unauthorized_domain",
] as const;

export type LoginErrorCode = (typeof LOGIN_ERROR_CODES)[number];

/**
 * Whether a string the BACKEND sent is one of the codes the login page can render.
 *
 * The list is derived from the same `as const` array the type comes from, so adding a
 * code cannot leave the runtime check behind. That matters because this guard sits on
 * data crossing a trust boundary: `POST /auth/session` returns a Problem Detail `code`,
 * and forwarding an unrecognised value into `/login?error=` would put whatever the
 * response said into the URL and render a raw key at the user.
 */
export function isLoginErrorCode(value: string): value is LoginErrorCode {
  return (LOGIN_ERROR_CODES as readonly string[]).includes(value);
}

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
    case "superseded":
      // The session was ended (a logout from another tab) or replaced while GET /me
      // was in flight: this login did not complete, and nothing more specific is true.
      return "callback_failed";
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
      "An admin must reactivate the account, or assign the user an Area and a Level.";
  } else if (failure.reason === "me_request_failed") {
    detail =
      "GET /me failed (network/HTTP error, or no `users` row exists for this " +
      "identity at all — indistinguishable from here) — session cleared, fail-closed.";
  } else if (failure.reason === "superseded") {
    detail =
      "the session was ended or replaced while GET /me was in flight " +
      "(a logout from another tab, or a newer login) — its late answer was discarded.";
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
 * Starts the Authorization Code + PKCE login by redirecting to the IdP.
 *
 * OWNS THE PKCE START (design D9) instead of calling `signinRedirect()`, and the reason
 * is mechanical: after the flip the code exchange happens in the BACKEND — measured,
 * Google refuses it without `client_secret`, so it cannot happen in the browser without
 * publishing the secret in the bundle — so the backend needs the `code_verifier`.
 * oidc-client-ts keeps its verifier in library-internal `stateStore` keys, so reading it
 * back out would tie our login to a private layout a minor version may change.
 *
 * The verifier and `state` go to `sessionStorage`, never `localStorage` (risk R6), and
 * are written BEFORE the redirect because the browser leaves this document behind.
 */
export async function login(): Promise<void> {
  const flow = await beginFlow();
  window.location.assign(
    authorizationUrl({
      issuer: process.env.NEXT_PUBLIC_OIDC_ISSUER ?? "",
      clientId: process.env.NEXT_PUBLIC_OIDC_CLIENT_ID ?? "",
      redirectUri: process.env.NEXT_PUBLIC_OIDC_REDIRECT_URI ?? "",
      challenge: flow.challenge,
      state: flow.state,
    }),
  );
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
  const requested = process.env.NEXT_PUBLIC_DEV_AUTOLOGIN === "true";
  const keycloak = _isLocalKeycloakProfile();

  // RESIL-004, from the 4R, and it CONTRADICTED what the runbook claimed. The runbook and
  // tasks.md both said a stray NEXT_PUBLIC_DEV_AUTOLOGIN=true against Google "fails
  // loudly — an immediate 401". It does not: this gate returns false before any network
  // call, so there is no request, no 401, no backend log line and no client-side error.
  // The misconfiguration produced ZERO observable signal anywhere.
  //
  // One line of warning is the whole fix. The gate itself is correct and stays — running
  // a password grant against Google would be worse than doing nothing.
  if (requested && !keycloak) {
    console.warn(
      "[auth] NEXT_PUBLIC_DEV_AUTOLOGIN is enabled but the issuer is not a local Keycloak " +
        "realm, so the dev auto-login is SKIPPED. It uses a password grant, which only " +
        "Keycloak's Direct Access Grants route offers — and the backend would reject the " +
        "resulting token anyway, because it did not come through POST /auth/session. " +
        "Turn the flag off, or point the issuer at a local realm.",
    );
  }

  return requested && keycloak;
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
  const params = new URLSearchParams(window.location.search);

  // An `error` from the IdP means the person never got as far as a code (consent
  // refused, Workspace policy blocking the app). Reported as the generic failure rather
  // than invented into a more specific cause we cannot actually distinguish here.
  if (params.get("error")) {
    console.error("[auth] callback: the IdP returned an error.", params.get("error"));
    authStore.getState().clear();
    push("/login?error=callback_failed");
    return;
  }

  const code = params.get("code");
  // State check and single-use consumption in ONE step: consumeFlow clears the stored
  // verifier whatever the outcome, so a failed callback cannot leave one behind to be
  // replayed against a second code.
  const verifier = consumeFlow(params.get("state"));

  if (!code || !verifier) {
    // Either the IdP sent no code, or this browser did not start this login — no stored
    // flow, or a state that does not match, which is the CSRF case. Neither may reach
    // the backend.
    console.error(
      "[auth] callback: no code, or the state did not match a flow this browser started.",
    );
    authStore.getState().clear();
    push("/login?error=callback_failed");
    return;
  }

  let sessionToken: string;
  try {
    sessionToken = (await exchangeCodeForSession(code, verifier)).session_token;
  } catch (err) {
    // The backend refused the login. It discloses the causes that are safe to disclose
    // (design D11) as a Problem Detail `code`; anything else is the generic failure.
    const cause = err instanceof SessionExchangeError ? err.code : null;
    console.error("[auth] callback: the session exchange failed.", err);
    // CLEAR before redirecting. A previous session may still be in the store — someone
    // whose token expired and who logged in again lands here with the old one still
    // seeded — and leaving it would send them to /login while AuthGuard still believes
    // they are authenticated. Omitted in the first draft; the test caught it.
    authStore.getState().clear();
    const target = cause && isLoginErrorCode(cause) ? cause : "callback_failed";
    push("/login?error=" + target);
    return;
  }

  const result = await authStore.getState().setSession(sessionToken);
  if (!result.ok) {
    // The token is ours and valid, so this is GET /me refusing the person (an
    // access-level denial, not an authentication one; setSession already cleared)
    // or a newer session superseding this one (`superseded`: setSession wrote
    // nothing, and the store is already anon or owned by that newer session).
    push("/login?error=" + reportRejectedToken(result, "callback"));
    return;
  }

  push("/");
}

/** Raised when POST /auth/session refuses the login. `code` is the disclosable cause. */
export class SessionExchangeError extends Error {
  readonly code: string | null;

  constructor(message: string, code: string | null) {
    super(message);
    this.name = "SessionExchangeError";
    this.code = code;
  }
}

/**
 * Trade the authorization code for OUR session token, at OUR backend.
 *
 * Uses `fetch` directly rather than the shared API client, deliberately: that client
 * attaches `Authorization` from `authStore` and, on a 401, clears the session. Both are
 * wrong here — this call has no session yet, and a 401 from it is a failed LOGIN whose
 * cause the caller has to read, not a session to tear down.
 */
async function exchangeCodeForSession(
  code: string,
  codeVerifier: string,
): Promise<{ session_token: string; expires_at: number }> {
  const response = await fetch((process.env.NEXT_PUBLIC_API_URL ?? "") + "/auth/session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      code,
      code_verifier: codeVerifier,
      redirect_uri: process.env.NEXT_PUBLIC_OIDC_REDIRECT_URI ?? "",
    }),
  });

  if (!response.ok) {
    let problemCode: string | null = null;
    try {
      problemCode = ((await response.json()) as { code?: string }).code ?? null;
    } catch {
      // A non-JSON error body (a proxy or gateway page) is still a failed login. Losing
      // the cause is acceptable; throwing a parse error instead of a login failure is not.
    }
    throw new SessionExchangeError(
      "session exchange failed with " + String(response.status),
      problemCode,
    );
  }

  return (await response.json()) as { session_token: string; expires_at: number };
}

// ---------------------------------------------------------------------------
// logout — revokes server-side, clears locally, tells the other tabs
// ---------------------------------------------------------------------------

/**
 * Ceiling on the `DELETE /auth/session` round trip. It exists so a hung backend turns
 * into a `console.warn` instead of a request that never ends; outside Keycloak nothing
 * waits for it anyway.
 */
export const REVOKE_REQUEST_TIMEOUT_MS = 5_000;

const REVOCATION_FAILED_WARNING = "[auth] server-side revocation failed; local session cleared";

/**
 * `DELETE /auth/session` with the caller's token: the backend raises that user's own
 * `users.tokens_valid_from`, so every token issued up to this second stops working.
 *
 * Raw `fetch`, deliberately NOT `apiClient` (`lib/api/client.ts`): in dev a 401 there
 * runs `devRenew()` and logs the person straight back in — the opposite of a logout.
 * `keepalive` helps the request outlive a navigation; correctness does not depend on it.
 *
 * NEVER rejects. A 401 is silent (the session was already dead); a network error, a
 * timeout or any other non-2xx leaves one `console.warn` and nothing in the UI — the
 * local session is cleared regardless, by `logout()`.
 */
async function revokeServerSession(token: string): Promise<void> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REVOKE_REQUEST_TIMEOUT_MS);
  try {
    const response = await fetch((process.env.NEXT_PUBLIC_API_URL ?? "") + "/auth/session", {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
      keepalive: true,
      signal: controller.signal,
    });
    if (!response.ok && response.status !== 401) {
      console.warn(REVOCATION_FAILED_WARNING, `status ${response.status}`);
    }
  } catch (error) {
    console.warn(REVOCATION_FAILED_WARNING, error);
  } finally {
    clearTimeout(timeout);
  }
}

/**
 * Logs out, in this order (frontend-auth `logout-limpia-token-y-revoca-sesion`, design
 * D3.b of sesion-multipestana-y-proyectos-admin):
 *
 * 1. Captures the access token BEFORE clearing — afterwards there is nothing to send.
 * 2. STARTS `revokeServerSession` with it, without waiting. Waiting before clearing would
 *    leave the person logged in for as long as a hung network takes to time out.
 * 3. `authStore.clear()` — memory and sessionStorage. ALWAYS, whatever the revoke does.
 * 4. `broadcastLogout()` so the other tabs of this origin clear too. ALWAYS: when the
 *    handoff is not running yet (a full-page load of /logout) it posts on a one-shot
 *    channel; only a runtime with no `BroadcastChannel` makes it a no-op. The tabs that
 *    receive it never re-broadcast.
 * 5. Only for local Keycloak: waits for the (bounded) revoke, then `signoutRedirect()`.
 *
 * Why there IS a backend call now: with the cross-tab handoff, a frozen tab that misses
 * the broadcast keeps a valid token (8 h TTL) and could hand it out again. The new route
 * is `DELETE /auth/session`; `POST /auth/logout` and its `jti` blacklist stay RETIRED
 * (ADR-038) and are never called. Accepted loss: logging out also ends the person's
 * sessions on other devices and browsers.
 *
 * Why no IdP redirect for Google: Google publishes no `end_session_endpoint`
 * (verified against `https://accounts.google.com/.well-known/openid-configuration`),
 * and `UserManager.signoutRedirect()` resolves that endpoint from OIDC discovery —
 * it cannot work without one. Cognito had the exact same gap (its hosted-UI-specific
 * `/logout` branch this replaced existed only because of it) and is retired anyway.
 * Outside Keycloak `logout()` therefore returns without waiting for the revoke, so
 * `LogoutPage`'s `router.replace("/login")` runs as fast as before.
 *
 * Local Keycloak is the ONE exception: it DOES publish `end_session_endpoint`, so
 * `signoutRedirect()` (SLO — Single Logout) still runs there, gated by
 * `_isLocalKeycloakProfile()` (see its docstring) rather than attempted
 * unconditionally, which would throw against every other configured issuer. It runs
 * whether the revoke succeeded or failed.
 */
export async function logout(): Promise<void> {
  const token = authStore.getState().accessToken;
  const revocation = token ? revokeServerSession(token) : Promise.resolve();
  authStore.getState().clear();
  broadcastLogout();

  if (!_isLocalKeycloakProfile()) {
    return;
  }

  await revocation;
  const manager = getUserManager();
  const user = await manager.getUser().catch(() => null);
  await manager.signoutRedirect(
    user?.id_token ? { id_token_hint: user.id_token } : undefined
  );
}
