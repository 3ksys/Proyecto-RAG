/**
 * authStore.ts — Zustand store for auth state.
 *
 * Token lives in:
 *   1. Zustand memory (accessToken field)
 *   2. sessionStorage under key 'mobeats_kb.access_token' (reload survival)
 *   NEVER localStorage (XSS risk — AD-B6-2, spec token-en-memoria-nunca-localStorage)
 *
 * setSession(token): decodes JWT via jwt-decode -> identity (sub/jti/exp only), then
 * asynchronously calls GET /me to resolve org_id/project_ids/roles from the database
 * (identity-authz-and-areas, frontend-auth delta, requirement jwt-decodificado-a-claims).
 * The JWT's custom claims (org_id, project_ids, roles_json) are no longer read as a
 * permission source — the backend already ignores them.
 *
 * setSession is therefore async and goes through an explicit intermediate status,
 * 'resolving': the token is valid (proves identity) but permissions are still in
 * flight. Without this state a caller reading `status !== 'authed'` right after
 * setSession would see a token-shaped-but-not-yet-'authed' store and could
 * misclassify it as "no access" before the network round trip even returned —
 * flashing a wrong error where the OLD synchronous, JWT-only design never had a gap
 * to flash into. `AuthGuard` MUST treat 'resolving' like 'authenticating' (spinner,
 * no redirect, no "no access" message).
 *
 * clear(): wipes both memory and sessionStorage.
 */

import { createStore } from "zustand/vanilla";
import type { StoreApi } from "zustand";
import { jwtDecode } from "jwt-decode";
import type { Claims, MeResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

export const SESSION_STORAGE_KEY = "mobeats_kb.access_token";

/**
 * Ceiling on the GET /me round trip (RESI-003).
 *
 * `fetchMe` had no bound at all. A backend that accepts the connection and then
 * never answers left the promise pending forever, the store stuck in 'resolving',
 * and `AuthGuard` — which treats 'resolving' like 'authenticating' — showing a
 * spinner with no bound and no retry. Neither `fetch` nor the browser imposes a
 * ceiling of its own, so 'resolving' was only as bounded as the backend chose to
 * be.
 *
 * 10s is deliberately generous for one small authenticated GET: it exists to
 * convert "hangs forever" into "fails and says why", not to police latency. When
 * it fires, the request is treated as the /me failure it is (fail-closed, see
 * `setSession`) — never as an optimistic 'authed'.
 */
export const ME_REQUEST_TIMEOUT_MS = 10_000;

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

/**
 * 'resolving': token decoded and structurally valid (sub/jti/exp present, not
 * expired), but GET /me is still in flight — org_id/project_ids/roles are not
 * known yet. Neither "authed" (permissions unknown) nor "anon"/"no_access" (the
 * token IS valid) — a genuine third state, not a transient flicker to paper over.
 */
export type AuthStatus = "anon" | "authenticating" | "resolving" | "authed";

/**
 * Why setSession refused a token/session. Returned instead of failing mute: a
 * caller that cannot tell "the token is unreadable" from "this user has no access"
 * has nothing to show the user and nothing to log — which is how a mis-provisioned
 * account turned into an endless /login -> /auth/callback -> /login loop with a blank
 * screen and an empty console.
 *
 * - malformed_token / expired: the JWT itself is unusable — retrying (re-login,
 *   silent renew) may fix it.
 * - missing_claims: the JWT is missing `sub`, `jti`, or `exp` — the identity half
 *   the token is responsible for (permissions are no longer read from the token,
 *   see the file header).
 * - no_access: GET /me resolved successfully but the backend says this identity
 *   has no usable access — TWO distinct causes are carried in `cause` rather than
 *   collapsed into one, because they call for different operator action: an
 *   inactive user needs reactivating; an active user with no grant on EITHER axis
 *   (`area_access` empty, `project_ids` empty, and not an Admin) needs an Admin to
 *   assign them an Area and a Level. The old wording named `role_grants` — the
 *   axis the new model does not populate, so it described a remedy that could not
 *   work (RISK-001).
 * - me_request_failed: GET /me itself failed (network, 401, 403, 5xx, timeout).
 *   Deliberately fail-CLOSED — see setSession for the reasoning — rather than
 *   leaving the user 'authed' with empty permissions (fail-open, silently).
 * - superseded: while GET /me was in flight the store stopped holding this token —
 *   it was cleared (a logout from another tab, a 401) or replaced by a newer
 *   `setSession`. The late answer is discarded and the store is left exactly as that
 *   other path left it: this call neither authenticates nor clears.
 */
export type SetSessionResult =
  | { ok: true }
  | { ok: false; reason: "malformed_token" }
  | { ok: false; reason: "missing_claims"; missing: string[] }
  | { ok: false; reason: "expired" }
  | { ok: false; reason: "no_access"; cause: "inactive_status" | "no_access_grants" }
  | { ok: false; reason: "me_request_failed" }
  | { ok: false; reason: "superseded" };

export interface AuthStore {
  accessToken: string | null;
  claims: Claims | null;
  status: AuthStatus;

  /**
   * Decodes the JWT's identity fields (sub/jti/exp), stores the token in memory +
   * sessionStorage, sets status 'resolving', then calls GET /me to resolve
   * org_id/project_ids/roles and settles to 'authed' or clears the session — unless
   * the store stopped holding this token meanwhile (`superseded`), in which case it
   * touches nothing.
   * Returns the FINAL settled outcome — callers MUST NOT assume success, and MUST
   * await the promise before reading `status`/`claims`.
   */
  setSession: (token: string) => Promise<SetSessionResult>;
  /** Clears token from memory and sessionStorage. Status -> 'anon'. */
  clear: () => void;
  /**
   * Replaces ONLY `claims.name` of an `authed` session (edit-user-display-name).
   *
   * The caller renamed themselves: `useRenameUser` passes the `display_name` of
   * the `PUT` response, so the topbar and the greeting show the new name without
   * a second request (re-reading `GET /me` would add a failure mode for a
   * cosmetic value). It never touches `status`, the token or the rest of
   * `claims` — unlike `setSession`, it does not go through `resolving`, which
   * would unmount the shell. Without an `authed` session it does nothing.
   */
  setSessionName: (name: string) => void;
}

// ---------------------------------------------------------------------------
// Claim presence — fail closed
// ---------------------------------------------------------------------------

/**
 * A claim counts as absent when it is missing OR carries no value: an empty/blank
 * string, or an empty array.
 *
 * Checking only undefined/null was fail-OPEN. An empty `org_id` or an empty
 * `project_ids` array reached status 'authed' with an empty tenant scope, and since
 * RLS is FORCE-d and deny-by-default the user got in and saw nothing — a worse symptom
 * than being locked out, because the app looks empty instead of broken.
 *
 * Numbers (exp) are deliberately untouched: emptiness applies to strings and arrays.
 */
function isClaimAbsent(value: unknown): boolean {
  if (value === undefined || value === null) return true;
  if (typeof value === "string") return value.trim() === "";
  if (Array.isArray(value)) return value.length === 0;
  return false;
}

// ---------------------------------------------------------------------------
// fetchMe — raw `fetch`, deliberately NOT `apiClient` (lib/api/client.ts)
// ---------------------------------------------------------------------------

/**
 * `lib/api/client.ts` imports `authStore` (reads the token off it for the
 * Authorization header, and clears it on 401). Importing `apiClient` back INTO
 * `authStore.ts` would be a circular import between the two modules. Using `fetch`
 * directly here, with the token already in hand as a local variable, avoids the cycle
 * entirely instead of relying on it happening to work at call time. (`oidc.ts`'s
 * `revokeServerSession` also uses raw `fetch`, for a different reason: `apiClient`'s
 * dev 401 handling would log the person back in.)
 */
async function fetchMe(token: string): Promise<MeResponse> {
  const baseUrl = process.env.NEXT_PUBLIC_API_URL ?? "";
  // AbortController + a timer, not `AbortSignal.timeout` — the latter is not
  // available in every runtime this bundle targets, and an explicit controller is
  // what lets the timer be cleared on the happy path. Clearing matters: a stale
  // timer that fired after a successful resolve would abort nothing but keep the
  // event loop busy, and any future use of the same controller would tear down a
  // healthy session with no cause.
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), ME_REQUEST_TIMEOUT_MS);
  try {
    const response = await fetch(`${baseUrl}/me`, {
      headers: { Authorization: `Bearer ${token}` },
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error(`GET /me failed with status ${response.status}`);
    }
    return (await response.json()) as MeResponse;
  } finally {
    clearTimeout(timeout);
  }
}

// ---------------------------------------------------------------------------
// Store factory (vanilla — framework-agnostic; can be used in tests + hooks)
// ---------------------------------------------------------------------------

export function createAuthStore() {
  return createStore<AuthStore>((set, get) => ({
    accessToken: null,
    claims: null,
    status: "anon",

    async setSession(token: string): Promise<SetSessionResult> {
      let decoded: Record<string, unknown>;

      try {
        decoded = jwtDecode<Record<string, unknown>>(token);
      } catch {
        get().clear();
        return { ok: false, reason: "malformed_token" };
      }

      // Validate required IDENTITY fields only. `org_id`/`project_ids`/`roles` are
      // NO LONGER read from the token (frontend-auth delta, requirement
      // jwt-decodificado-a-claims) — they come from GET /me below. `jti` stays
      // required in S1 (its retirement is S2 scope, not touched here).
      const requiredFields = ["sub", "jti", "exp"] as const;

      // Collect ALL missing claims, not just the first, for the same diagnosability
      // reason as before: which identity field is absent matters to whoever debugs it.
      const missing = requiredFields.filter((field) => isClaimAbsent(decoded[field]));

      if (missing.length > 0) {
        get().clear();
        return { ok: false, reason: "missing_claims", missing };
      }

      // Reject an already-expired token — do NOT proceed to GET /me. The spec
      // (token-en-memoria-nunca-localStorage) mandates validating exp HERE, not only on
      // rehydration: handleCallback() and the eager rehydration both call setSession,
      // so a
      // clock-skewed / replayed / just-expired token must not leave the UI authed.
      if ((decoded.exp as number) * 1000 <= Date.now()) {
        get().clear();
        return { ok: false, reason: "expired" };
      }

      // Token proves identity. Permissions are still unknown — enter 'resolving',
      // NOT 'authed', while GET /me is in flight. `accessToken`/sessionStorage are
      // written now (not after /me resolves) for two reasons: (1) subscribers
      // (AuthGuard, useAuth) must see 'resolving' immediately, synchronously, not
      // after a network round trip; (2) `lib/api/client.ts`'s `apiClient` reads
      // `accessToken` straight off this store for EVERY OTHER request the app makes
      // — a component that fires a query while /me is still in flight must send the
      // real bearer token, not none.
      sessionStorage.setItem(SESSION_STORAGE_KEY, token);
      set({ accessToken: token, claims: null, status: "resolving" });

      // While GET /me is in flight, anything may happen to this store: a logout from
      // another tab (`sessionHandoff.ts` calls `clear()`), a 401 elsewhere, or a newer
      // `setSession` with another token. After the await, THAT wins: if the store no
      // longer holds this token, the late answer writes nothing — no `authed`, no
      // claims, and no `clear()` that would wipe a newer session — and the call
      // resolves `superseded`. Without this, a tab cleared mid-flight came back
      // `authed` with `accessToken: null` (4R RESILIENCE-001 / RELIABILITY-003).
      const superseded = (): boolean => get().accessToken !== token;

      let me: MeResponse;
      try {
        me = await fetchMe(token);
      } catch {
        if (superseded()) return { ok: false, reason: "superseded" };
        // GET /me failing (network, 401, 403, 5xx, timeout) MUST NOT leave the user
        // 'authed' with empty/stale permissions — that would be a SILENT fail-open:
        // every `useCan` check would read `claims: null` as "not authenticated" and
        // hide controls, but a caller checking only `status === 'authed'` (none exist
        // today, but the invariant is what matters) would wrongly assume access was
        // resolved and denied, not "unknown". Fail-closed instead: clear the whole
        // session so the caller re-authenticates from scratch. A transient network
        // blip is retried the same way an expired token is — reason distinguishes it
        // from a real "no access" so oidc.ts can decide whether retrying makes sense.
        get().clear();
        return { ok: false, reason: "me_request_failed" };
      }

      if (superseded()) return { ok: false, reason: "superseded" };

      const isActive = me.status === "active";

      // QUE SIGNIFICA "TIENE ACCESO", POR TIPO DE SUJETO (RISK-001)
      // -----------------------------------------------------------
      // Este gate miraba SOLO `project_ids`, y el PR que vacio el grant por
      // default del aprovisionamiento self-service lo convirtio en un cierre
      // total: todo usuario auto-aprovisionado nace con `project_ids: []`, asi
      // que la sesion se borraba y rebotaba a `/login` para siempre. Peor: el
      // unico remedio que el modelo nuevo ofrece —un Admin le asigna Area y
      // Nivel— NO desbloqueaba nada, porque el gate no miraba ese eje.
      //
      // Hay TRES sujetos y cada uno tiene acceso por una razon distinta:
      //
      // 1. Admin (`is_admin`). Tiene acceso SIEMPRE (mientras la cuenta este
      //    activa). No tiene Area ni Nivel por definicion, y en el arranque en
      //    frio existe ANTES que cualquier configuracion de accesos: exigirle
      //    `area_access` no vacio dejaria afuera a la unica persona que puede
      //    otorgarselo a los demas.
      // 2. Sujeto Area+Nivel. Tiene acceso cuando `area_access` no esta vacio
      //    — el eje NUEVO, que es lo que la asignacion de un Admin puebla.
      // EL TERCER DISYUNTO SE RETIRO EN PR2b (unidad 2b.5), Y TENIA FECHA
      // --------------------------------------------------------------------
      // Habia un tercero: "sujeto del eje VIEJO, tiene acceso cuando
      // `project_ids` no esta vacio". Sobrevivio a proposito mientras
      // `role_grants` era la autoridad de los 13 endpoints, para que ningun
      // usuario que ya entraba perdiera el login al mergearse PR2a.
      //
      // Esa fecha es esta unidad. Con `role_grants` dropeada (2b.4),
      // `project_ids` dejo de poblarse y `/me` dejo de devolverlo: el disyunto
      // se habria vuelto un EJE MUERTO decidiendo el login. Y su modo de falla
      // no es un error — es un `[]` que el gate lee como "sin acceso", o sea la
      // misma expulsion total que el disyunto se agrego para evitar, esta vez
      // sin que nada lo diga.
      //
      // La union de los dos que quedan no es un agujero: este gate no es una
      // decision de autorizacion —el backend sigue siendo la autoridad final
      // por endpoint— sino la respuesta a "esta persona puede usar la
      // aplicacion".
      const isAdminSubject = me.is_admin === true;
      const hasAreaAccess = Array.isArray(me.area_access) && me.area_access.length > 0;
      const hasAnyAccess = isAdminSubject || hasAreaAccess;

      if (!isActive || !hasAnyAccess) {
        get().clear();
        return {
          ok: false,
          reason: "no_access",
          // Two distinct causes on purpose (design note in the apply brief): an
          // inactive user needs reactivating; an active user with NO grant on
          // either axis needs an Admin to assign them an Area and a Level.
          // Collapsing them into one reason would hide which operator action
          // actually fixes it.
          cause: !isActive ? "inactive_status" : "no_access_grants",
        };
      }

      // `email` is DISPLAY-ONLY (greeting, user menu), never a permission source.
      //
      // GET /me wins over the token, and that precedence is the fix for a measured
      // regression: the session token the backend signs carries no `email` at all
      // (design D4) and its `sub` is `users.id`, so once the IdP flipped to Google
      // this claim was always absent and `getDisplayName(name, email, sub)` fell
      // through to `sub` — the UI greeted the person with an internal UUID
      // ("¡Hola, 0c99af28-…!", dev, 2026-08-28).
      //
      // The token's own claim stays as the FALLBACK, for IdP-token mode (local
      // Keycloak, whose id_token does carry `email`) and for a new frontend against
      // an api that predates `MeResponse.email`.
      //
      // TRUTHINESS, not presence — same finding as `lib/auth/displayName.ts`'s Lote
      // 15: an empty string must fall through to the next source, otherwise the
      // greeting renders "¡Hola, !".
      const displayEmail =
        (typeof me.email === "string" && me.email) ||
        (typeof decoded.email === "string" && decoded.email) ||
        undefined;

      // `name` now HAS a database counterpart, and this is what makes piece 2 of
      // self-service-tekiio-provisioning actually change anything a person sees.
      //
      // `users.display_name` was already there but outside `mobeats_identity`'s
      // column GRANT; that cycle's migration added it and threaded it through
      // `ResolvedIdentity` into `GET /me`. Until this line, all of that work landed
      // with ZERO user-visible effect: `getDisplayName(name, email, sub)` only ever
      // saw `name` from the token, and the session token the backend signs does not
      // carry one — so the greeting kept rendering the email's local part.
      //
      // Same precedence and same truthiness rule as `displayEmail` above: the `users`
      // row is the authority on identity, the token claim is the fallback for
      // IdP-token mode (local Keycloak) and for a new frontend against an older api.
      const displayName =
        (typeof me.display_name === "string" && me.display_name) ||
        (typeof decoded.name === "string" && decoded.name) ||
        undefined;

      const claims: Claims = {
        sub: decoded.sub as string,
        org_id: me.org_id,
        jti: decoded.jti as string,
        exp: decoded.exp as number,
        // PR2b: el eje de autorizacion del frontend. `useCan` lee EXACTAMENTE
        // estos tres campos y ninguna tabla local — ver `lib/auth/useCan.ts`.
        is_admin: me.is_admin === true,
        platform_permissions: Array.isArray(me.platform_permissions)
          ? me.platform_permissions
          : [],
        admin_permissions: Array.isArray(me.admin_permissions) ? me.admin_permissions : [],
        // DISPLAY, no permiso: la etiqueta del menu de usuario. Sale del
        // MISMO `/me` que el resto del sujeto, asi que no puede quedar
        // desactualizada respecto de `is_admin`.
        level: me.level ?? null,
        // PR6-C (Home V2): hasta esta unidad `me.area_access` se leia arriba
        // SOLO para el gate de sesion (`hasAreaAccess`) y se descartaba —
        // nunca llegaba a `Claims`. `HomeClient` lo necesita para renderizar
        // "General + una tarjeta por area" con el badge "Tu area".
        area_access: Array.isArray(me.area_access) ? me.area_access : [],
        ...(displayEmail ? { email: displayEmail } : {}),
        ...(displayName ? { name: displayName } : {}),
      };

      set({ claims, status: "authed" });
      return { ok: true };
    },

    clear() {
      sessionStorage.removeItem(SESSION_STORAGE_KEY);
      set({ accessToken: null, claims: null, status: "anon" });
    },

    setSessionName(name) {
      const { status, claims } = get();
      if (status !== "authed" || claims === null) return;
      set({ claims: { ...claims, name } });
    },
  }));
}

// ---------------------------------------------------------------------------
// Singleton store instance (used by client.ts, useAuth hook, etc.)
//
// Eagerly rehydrates from sessionStorage at module load time (browser only).
// This eliminates the AuthGuard redirect race that would occur if the first
// render sees status==="anon" before the Providers useEffect fires.
// E2E tests use page.addInitScript to populate sessionStorage before the
// page's JS runs, so this eager load picks up the injected test token.
// Never touches localStorage (AD-B6-2).
// ---------------------------------------------------------------------------

export const authStore = createAuthStore();

/**
 * Reads the stored token and seeds the session. Resolves to the setSession result,
 * or null when there was nothing stored (not a failure — a first visit).
 *
 * Async now: setSession itself calls GET /me. Extracted from the module body so it
 * is testable, and so a REFUSED stored token gets logged. It cannot redirect (there
 * is no router at module scope), but staying mute reproduced the original symptom
 * from a different entry point: on a hard reload with a stale/no-access token the
 * session is wiped, AuthGuard bounces to a bare /login, and the console says nothing.
 */
export async function rehydrateFromSessionStorage(
  store: StoreApi<AuthStore> = authStore,
): Promise<SetSessionResult | null> {
  const stored = window.sessionStorage.getItem(SESSION_STORAGE_KEY);
  if (!stored) return null;

  const result = await store.getState().setSession(stored);
  if (!result.ok) {
    console.error(
      `[auth] stored session discarded on load: ${result.reason}` +
        (result.reason === "missing_claims" ? ` (${result.missing.join(", ")})` : "") +
        (result.reason === "no_access" ? ` (${result.cause})` : ""),
    );
  }
  return result;
}

// Eager rehydration — browser only, runs at module import time. Deliberately NOT
// awaited here (there is nothing to await it FOR at module scope): `status` starts
// 'resolving' synchronously (inside setSession, before its first `await`), which is
// what lets AuthGuard's very first render already see 'resolving' instead of 'anon'
// — same race this eager call always existed to close, just one state further now.
if (typeof window !== "undefined") {
  void rehydrateFromSessionStorage();
}
