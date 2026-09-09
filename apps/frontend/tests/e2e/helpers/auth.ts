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
import {
  mockCollectionsEndpoint,
  mockConversationEndpoints,
  mockMeEndpoint,
} from "../fixtures/mock-backend";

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
 * identity-authz-and-areas (frontend-auth delta, S1): `authStore.setSession` no
 * longer reads `org_id`/`project_ids`/`roles_json` from the token AT ALL — it only
 * validates `sub`/`jti`/`exp`, then resolves permissions from `GET /me`. The fields
 * below are kept in the mock payload for now (harmless, ignored by setSession) but
 * this helper's actual role-scoping depends on whatever `GET /me` returns for this
 * identity.
 *
 * STATUS UPDATE (fix/e2e-mock-me-endpoint): the risk this note used to flag — "this
 * file was NOT updated to mock/seed that response... the E2E surface needs its own
 * follow-up, tracked as a risk, not silently assumed to still work" — is CLOSED.
 * `loginAs` below now calls `mockMeEndpoint(page, role)`
 * (`fixtures/mock-backend.ts`) in the same call that injects the token, so every
 * spec that already calls `loginAs` in a `beforeEach` gets a `GET /me` stub for
 * free, with no per-spec changes required. The follow-up never happened until this
 * commit; the whole suite redirected every authenticated scenario to `/login`
 * because `GET /me` had no handler at all (12 failed / 2 skipped / 4 passed on
 * `dev`, measured 2026-09-09 — the 4 that passed asserted only on the redirect
 * itself, i.e. `unauthenticated.spec.ts`).
 *
 * This history is kept, not deleted, because the shape of the defect —a comment
 * that correctly named a risk and a follow-up that silently never landed— is worth
 * recognizing again the next time a permission model changes out from under an E2E
 * mock that authenticates by JWT alone.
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

// The sessionStorage key used by collectionStore.ts for the active collection
// (renamed from "mobeats_kb.active_project" by adr-040-rename-restante).
export const COLLECTION_STORAGE_KEY = "mobeats_kb.active_collection";

/**
 * loginAs — programmatic login helper.
 *
 * Injects the mock JWT into sessionStorage BEFORE page load via `page.addInitScript`.
 * Also clears the collectionStore sessionStorage to prevent state leak between tests.
 *
 * Also stubs `GET /me` for `options.role` (`mockMeEndpoint`,
 * `fixtures/mock-backend.ts`) — the identity half `setSession` now resolves over
 * the network, not from the token. See this file's header docblock. Also stubs
 * `GET /conversations*` (`mockConversationEndpoints`) with its defaults, since
 * ChatPanel/AppSidebarClient query it on mount for every authenticated flow —
 * a spec that needs a custom conversation fixture may still call
 * `mockConversationEndpoints(page, {...})` again with options; the later
 * registration wins for the same route pattern.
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
  const collectionKey = COLLECTION_STORAGE_KEY;

  await mockMeEndpoint(page, options.role);
  await mockCollectionsEndpoint(page);
  // Hoisted here (third instance of the same shape as /me and /collections) so no
  // spec can forget it: ChatPanel reads GET /conversations on mount for every
  // authenticated flow, analyst and viewer alike.
  await mockConversationEndpoints(page);

  await page.addInitScript(
    ({ authStorageKey, jwt, collectionStorageKey }: { authStorageKey: string; jwt: string; collectionStorageKey: string }) => {
      sessionStorage.setItem(authStorageKey, jwt);
      // Clear collectionStore to ensure a clean state (no stale activeCollectionId from previous tests)
      sessionStorage.removeItem(collectionStorageKey);
      // Ensure localStorage is NOT touched (AD-B6-2 — token in memory/sessionStorage, NEVER localStorage)
    },
    { authStorageKey: authKey, jwt: token, collectionStorageKey: collectionKey }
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
