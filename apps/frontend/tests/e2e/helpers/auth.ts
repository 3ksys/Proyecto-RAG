/**
 * auth.ts — E2E helper for programmatic login.
 *
 * Implements the `login-programatico-por-rol` requirement from the E2E spec.
 *
 * Strategy: build a syntactically valid JWT (header.payload.sig, base64url-encoded)
 * with the required Claims fields and an exp far enough in the future to outlast any
 * suite run. `jwtDecode` in authStore.ts does NOT verify the signature — it only decodes
 * the payload — so a fake sig is fine for the E2E mock. The token is injected into
 * sessionStorage BEFORE navigation via `page.addInitScript`, so the Providers component
 * picks it up on mount.
 *
 * MUST NOT write to localStorage (AD-B6-2 — token in memory/sessionStorage, NEVER localStorage).
 *
 * Spec: login-programatico-por-rol (Requirement: login-programatico-por-rol)
 */

import { Page } from "@playwright/test";

// The sessionStorage key used by authStore.ts (SESSION_STORAGE_KEY)
export const SESSION_STORAGE_KEY = "mobeats_kb.access_token";

export type Role = "org_admin" | "project_manager" | "analyst" | "qa" | "viewer";

export interface LoginAsOptions {
  role: Role;
  projectId?: string;
  sub?: string;
  orgId?: string;
  jti?: string;
}

/**
 * Build a mock JWT that authStore.setSession() will accept.
 *
 * jwtDecode reads the base64url-decoded payload — it does NOT verify the signature.
 * We build a minimal RS256-shaped token: header.payload.fakesig
 * Claims mirror the frozen `Claims` type in types/api.ts.
 *
 * Pre-existing bug fixed here (figma-shell-home-migration Fase 9): the realm + the
 * backend (`_parse_roles`) emit the claim as `roles_json` — a JSON STRING (e.g.
 * '{"proj-1":"analyst"}') — NOT an object `roles`. `authStore.setSession` ONLY reads
 * `decoded.roles_json` (see stores/authStore.ts) and never `decoded.roles`, so a mock
 * token built with a bare `roles` object always decoded to `claims.roles = {}`. This
 * was silently swallowing every RBAC-gated E2E assertion — surfaced when Fase 9's new
 * `shell-and-home.spec.ts` was the first suite to depend on role-scoped rendering
 * (module visibility, role label) end-to-end. Confirmed pre-existing and NOT caused by
 * this batch: `analyst_ve_control_alta_source` (analyst-flow.spec.ts) and
 * `login_programatico_configura_claims_por_rol` (token-storage.spec.ts) were ALREADY
 * red before this fix — same root cause Task A fixed for the unit-test fixtures in
 * `tests/unit/lib/auth/useCan.test.ts` (batch #3).
 */
export function buildMockJwt(options: LoginAsOptions): string {
  const {
    role,
    projectId = "proj-1",
    sub = `u-${role}`,
    orgId = "org-test",
    jti = `jti-${Date.now()}`,
  } = options;

  const header = { alg: "RS256", typ: "JWT" };
  const now = Math.floor(Date.now() / 1000);
  const payload = {
    sub,
    org_id: orgId,
    project_ids: [projectId],
    roles_json: JSON.stringify({ [projectId]: role }),
    jti,
    exp: now + 86400, // 24 hours — genuinely outlasts any suite run; silent-renew never arms mid-suite
    iat: now,
    iss: "http://localhost:8080/realms/mobeats",
    aud: "mobeats-backend",
  };

  function b64url(obj: object): string {
    return Buffer.from(JSON.stringify(obj))
      .toString("base64")
      .replace(/=/g, "")
      .replace(/\+/g, "-")
      .replace(/\//g, "_");
  }

  const headerPart = b64url(header);
  const payloadPart = b64url(payload);
  // Fake signature — jwtDecode does not verify; backend mocked via page.route
  const sigPart = "fakesig_e2e_mock";

  return `${headerPart}.${payloadPart}.${sigPart}`;
}

// The sessionStorage key used by projectStore.ts for the active project
export const PROJECT_STORAGE_KEY = "mobeats_kb.active_project";

/**
 * loginAs — programmatic login helper.
 *
 * Injects the mock JWT into sessionStorage BEFORE page load via `page.addInitScript`.
 * Also clears the projectStore sessionStorage to prevent state leak between tests.
 *
 * Usage:
 *   await loginAs(page, { role: 'analyst' });
 *   await page.goto('/chat');
 *
 * Spec: loginAs inyecta el token en sessionStorage sin tocar localStorage
 */
export async function loginAs(page: Page, options: LoginAsOptions): Promise<string> {
  const token = buildMockJwt(options);
  const authKey = SESSION_STORAGE_KEY;
  const projectKey = PROJECT_STORAGE_KEY;

  await page.addInitScript(
    ({ authStorageKey, jwt, projectStorageKey }: { authStorageKey: string; jwt: string; projectStorageKey: string }) => {
      sessionStorage.setItem(authStorageKey, jwt);
      // Clear projectStore to ensure a clean state (no stale activeProjectId from previous tests)
      sessionStorage.removeItem(projectStorageKey);
      // Ensure localStorage is NOT touched (AD-B6-2 — token in memory/sessionStorage, NEVER localStorage)
    },
    { authStorageKey: authKey, jwt: token, projectStorageKey: projectKey }
  );

  return token;
}

/**
 * injectAuthStore — directly set authStore state via window.__authStore.
 *
 * Call this AFTER page.goto() on a protected page when sessionStorage rehydration
 * alone is insufficient (e.g., production build SSR timing edge cases).
 * 1. Waits for window.__authStore to be available (exposed by Providers useEffect)
 * 2. Calls setSession(token) to set the store to 'authed' state
 */
export async function injectAuthStore(page: Page, token: string): Promise<void> {
  try {
    await page.waitForFunction(
      () => !!(window as any).__authStore,
      { timeout: 5000 }
    );
    await page.evaluate((jwt: string) => {
      const store = (window as any).__authStore;
      if (store) {
        store.getState().setSession(jwt);
      }
    }, token);
  } catch {
    // If __authStore is not available (unexpected), sessionStorage injection should handle it
  }
}
