/**
 * authStore.ts — Zustand store for auth state.
 *
 * Token lives in:
 *   1. Zustand memory (accessToken field)
 *   2. sessionStorage under key 'mobeats_kb.access_token' (reload survival)
 *   NEVER localStorage (XSS risk — AD-B6-2, spec token-en-memoria-nunca-localStorage)
 *
 * setSession(token): decodes JWT via jwt-decode -> Claims; validates required fields.
 * clear(): wipes both memory and sessionStorage.
 */

import { createStore } from "zustand/vanilla";
import { jwtDecode } from "jwt-decode";
import type { Claims } from "@/types/api";

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

export const SESSION_STORAGE_KEY = "mobeats_kb.access_token";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export type AuthStatus = "anon" | "authenticating" | "authed";

/**
 * Why setSession refused a token. Returned instead of failing mute: a caller that
 * cannot tell "the token is unreadable" from "this user has no claims provisioned"
 * has nothing to show the user and nothing to log — which is how a mis-provisioned
 * account turned into an endless /login -> /auth/callback -> /login loop with a blank
 * screen and an empty console.
 */
export type SetSessionResult =
  | { ok: true }
  | { ok: false; reason: "malformed_token" }
  | { ok: false; reason: "missing_claims"; missing: string[] }
  | { ok: false; reason: "expired" };

export interface AuthStore {
  accessToken: string | null;
  claims: Claims | null;
  status: AuthStatus;

  /**
   * Decodes JWT, stores token in memory + sessionStorage, sets claims.
   * Returns why it refused the token — callers MUST NOT assume success.
   */
  setSession: (token: string) => SetSessionResult;
  /** Clears token from memory and sessionStorage. Status -> 'anon'. */
  clear: () => void;
}

// ---------------------------------------------------------------------------
// Store factory (vanilla — framework-agnostic; can be used in tests + hooks)
// ---------------------------------------------------------------------------

export function createAuthStore() {
  return createStore<AuthStore>((set, get) => ({
    accessToken: null,
    claims: null,
    status: "anon",

    setSession(token: string): SetSessionResult {
      let decoded: Record<string, unknown>;

      try {
        decoded = jwtDecode<Record<string, unknown>>(token);
      } catch {
        get().clear();
        return { ok: false, reason: "malformed_token" };
      }

      // Validate required claims fields
      const requiredFields: Array<keyof Claims> = [
        "sub",
        "org_id",
        "project_ids",
        "jti",
        "exp",
      ];

      // Collect ALL missing claims, not just the first: the caller reports them, and
      // "org_id, project_ids" points straight at an unprovisioned Cognito user while a
      // lone "org_id" is a different (partial) provisioning mistake.
      const missing = requiredFields.filter(
        (field) => decoded[field] === undefined || decoded[field] === null,
      );

      if (missing.length > 0) {
        get().clear();
        return { ok: false, reason: "missing_claims", missing };
      }

      // Reject an already-expired token — do NOT mark 'authed'. The spec
      // (token-en-memoria-nunca-localStorage) mandates validating exp HERE, not only on
      // rehydration: handleCallback() and silentRenew() both call setSession, so a
      // clock-skewed / replayed / just-expired token must not leave the UI authed.
      if ((decoded.exp as number) * 1000 <= Date.now()) {
        get().clear();
        return { ok: false, reason: "expired" };
      }

      // RBAC: el realm + el backend (_parse_roles) emiten el claim `roles_json` — un STRING
      // JSON (p.ej. '{"proj-1":"analyst"}'), NO un objeto `roles`. Hay que parsearlo; si se
      // lee decoded.roles queda SIEMPRE {} → useCan() niega todo → los controles de WRITE
      // quedan invisibles (analyst-local no puede escribir). Parseo defensivo (fail-closed).
      let roles: Record<string, string> = {};
      const rolesJson = decoded.roles_json;
      if (typeof rolesJson === "string") {
        try {
          const parsed = JSON.parse(rolesJson);
          if (parsed && typeof parsed === "object") {
            roles = Object.fromEntries(
              Object.entries(parsed).map(([k, v]) => [String(k), String(v)]),
            );
          }
        } catch {
          // claim malformado → sin roles (fail-closed)
        }
      }

      const claims: Claims = {
        sub: decoded.sub as string,
        org_id: decoded.org_id as string,
        project_ids: decoded.project_ids as string[],
        roles,
        jti: decoded.jti as string,
        exp: decoded.exp as number,
        // OIDC profile scope — optional, must not fail validation when absent
        ...(typeof decoded.email === "string" ? { email: decoded.email } : {}),
        ...(typeof decoded.name === "string" ? { name: decoded.name } : {}),
      };

      // Store in sessionStorage (NOT localStorage) for reload survival
      sessionStorage.setItem(SESSION_STORAGE_KEY, token);

      set({ accessToken: token, claims, status: "authed" });
      return { ok: true };
    },

    clear() {
      sessionStorage.removeItem(SESSION_STORAGE_KEY);
      set({ accessToken: null, claims: null, status: "anon" });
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

// Eager rehydration — browser only, runs synchronously at module import time
if (typeof window !== "undefined") {
  const stored = window.sessionStorage.getItem(SESSION_STORAGE_KEY);
  if (stored) {
    authStore.getState().setSession(stored);
  }
}
