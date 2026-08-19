/**
 * lib/auth/roleLabel.ts — Spanish display label for the user's RBAC role.
 *
 * Maps EXACTLY the five roles the backend issues (mirrors `enums.py` /
 * `application/services/rbac.py`, PRD §3.1) to a display string. Figma's
 * "Rol: Soporte técnico" is mock copy, not a sixth role — the real role from claims
 * renders through this map; an unrecognized role never falls through to that string
 * (design.md Decision 4, open question "Rol: Soporte técnico").
 *
 * Consumed by `UserIdentityBlock` (Fase 6) with `claims` + `activeProjectId`.
 */

import type { Claims } from "@/types/api";

const ROLE_LABELS: Record<string, string> = {
  org_admin: "Administrador",
  project_manager: "Gerente de proyecto",
  analyst: "Analista",
  qa: "QA",
  viewer: "Lector",
};

/**
 * Resolve the Spanish display label for the user's role.
 *
 * Priority: the role in `activeProjectId` -> the user's single membership (when they
 * belong to exactly one project) -> omitted (`null`) when ambiguous or unrecognized.
 * Never invents a role the backend didn't issue.
 */
export function roleLabel(claims: Claims | null, activeProjectId: string | null): string | null {
  if (!claims) return null;

  const roleInActiveProject = activeProjectId ? claims.roles[activeProjectId] : undefined;
  if (roleInActiveProject) {
    return ROLE_LABELS[roleInActiveProject] ?? null;
  }

  const memberships = Object.values(claims.roles);
  if (memberships.length === 1) {
    return ROLE_LABELS[memberships[0]] ?? null;
  }

  return null;
}
