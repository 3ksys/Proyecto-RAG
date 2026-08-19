/**
 * useCan.ts — RBAC permission hook.
 *
 * Maps role -> permissions exactly mirroring application/services/rbac.py.
 * This is the "double defense" (AD-B6-4): frontend hides controls; backend is authority.
 *
 * Role table (mirrors rbac.py):
 *   org_admin:       READ + WRITE + DELETE + ADMIN
 *   project_manager: READ + WRITE + DELETE
 *   analyst:         READ + WRITE
 *   qa:              READ + WRITE
 *   viewer:          READ
 *   none/absent:     nothing
 */

import { useStore } from "zustand";
import { authStore } from "@/stores/authStore";
import type { Claims } from "@/types/api";

// ---------------------------------------------------------------------------
// Action type
// ---------------------------------------------------------------------------

export type Action = "READ" | "WRITE" | "DELETE" | "ADMIN";

// ---------------------------------------------------------------------------
// Permission table — mirrors rbac.py exactly
// ---------------------------------------------------------------------------

const ROLE_PERMISSIONS: Record<string, Set<Action>> = {
  org_admin: new Set<Action>(["READ", "WRITE", "DELETE", "ADMIN"]),
  project_manager: new Set<Action>(["READ", "WRITE", "DELETE"]),
  analyst: new Set<Action>(["READ", "WRITE"]),
  qa: new Set<Action>(["READ", "WRITE"]),
  viewer: new Set<Action>(["READ"]),
};

// ---------------------------------------------------------------------------
// Pure function — usable in tests without React rendering
// ---------------------------------------------------------------------------

/**
 * Pure logic function: given claims and a projectId, can the user perform action?
 * Exported separately so it can be tested without React hooks.
 */
export function canDo(
  action: Action,
  projectId: string,
  claims: Claims | null
): boolean {
  if (!claims) return false;

  // Mirror rbac.py step 1: project MEMBERSHIP is checked BEFORE the role. A JWT could
  // carry roles[pid] for a project the user is not a member of (project_ids); the backend
  // denies that with 403, so the UI must hide those controls too (defense-in-depth, AD-B6-4).
  if (!claims.project_ids.includes(projectId)) return false;

  const role = claims.roles[projectId];
  if (!role) return false;

  const permissions = ROLE_PERMISSIONS[role];
  if (!permissions) return false;

  return permissions.has(action);
}

// ---------------------------------------------------------------------------
// React hook
// ---------------------------------------------------------------------------

/**
 * useCan(action, projectId) -> boolean
 *
 * Reads authStore.claims.roles[projectId] to check if the current user
 * can perform the given action. Returns false if not authenticated.
 *
 * Design: pure logic, no side effects, no HTTP calls.
 */
export function useCan(action: Action, projectId: string): boolean {
  const claims = useStore(authStore, (s) => s.claims);
  return canDo(action, projectId, claims);
}

// ---------------------------------------------------------------------------
// canDoAnywhere — for surfaces with no active project (e.g. `inicio`)
// ---------------------------------------------------------------------------

/**
 * Pure logic: can the user perform `action` in AT LEAST ONE of their projects?
 *
 * Additive — reuses `canDo` (and therefore the single `ROLE_PERMISSIONS` table) over
 * every project in `claims.project_ids` instead of forking a parallel check. Needed by
 * `inicio` (design.md Decision 4): `useCan(action, activeProjectId)` would deny
 * everything there because no project is selected yet, which is the normal state on
 * that screen — that would make every module card disappear.
 */
export function canDoAnywhere(action: Action, claims: Claims | null): boolean {
  if (!claims) return false;
  return claims.project_ids.some((projectId) => canDo(action, projectId, claims));
}

/**
 * React hook wrapper for `canDoAnywhere`. Same shape as `useCan`, no active project
 * required.
 */
export function useCanAnywhere(action: Action): boolean {
  const claims = useStore(authStore, (s) => s.claims);
  return canDoAnywhere(action, claims);
}
