/**
 * canCreatePersonalProject.ts — the ACTION predicate behind "Nuevo proyecto".
 *
 * Spec: personal-projects §crear-proyecto-nace-personal-y-esta-gateado-por-permiso
 * (design D6 of sesion-multipestana-y-proyectos-admin). Backend twin:
 * `_can_create_personal_project` in `api/routers/personal_projects.py`.
 *
 * THIS IS AN EXCEPTION, AND IT DOES NOT GENERALIZE
 * --------------------------------------------------
 * Creating a personal project is allowed to a subject that holds `crear_proyectos`
 * OR is the Admin. That is NOT "the Admin holds `crear_proyectos`": `canDo` keeps
 * answering `false` for the Admin on every platform permission, and the rule "the
 * Admin holds no platform permission" does not change. The Admin half is a property
 * of THIS action, enumerated in `rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado`.
 *
 * It lives in its own file, and not in `useCan.ts`, for two reasons: the AST audit
 * `test_frontend_has_no_local_permission_table` reads `useCan.ts`, and the exception
 * has to be greppable as local — the same shape as the backend's `_can_view_usage`.
 *
 * Hiding the control is never the security boundary: the backend decides with the
 * same OR before opening its database session.
 */

import { useStore } from "zustand";
import { authStore } from "@/stores/authStore";
import { canDo, isAdminSubject } from "@/lib/auth/useCan";
import type { Claims } from "@/types/api";

/** `crear_proyectos` OR the Admin subject. `false` without claims. */
export function canCreatePersonalProject(claims: Claims | null): boolean {
  return canDo("crear_proyectos", claims) || isAdminSubject(claims);
}

/** Hook over `authStore.claims` — see `canCreatePersonalProject`. */
export function useCanCreatePersonalProject(): boolean {
  const claims = useStore(authStore, (s) => s.claims);
  return canCreatePersonalProject(claims);
}
