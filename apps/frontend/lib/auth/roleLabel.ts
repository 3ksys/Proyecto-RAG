/**
 * lib/auth/roleLabel.ts — etiqueta en español de lo que ES el usuario.
 *
 * PR2b: DEJO DE SER "TU ROL EN ESTE PROYECTO"
 * --------------------------------------------
 * Devolvía el rol del enum `Role` para la colección que se estaba viendo, con
 * un chequeo de membresía que espejaba a `canDo`. Los dos ejes de esa frase se
 * retiraron: no hay rol, y el sujeto no es por colección — un Nivel es del
 * ÁREA. La etiqueta ahora es el SUJETO: "Administrador", o
 * "<Área> — <alias o Nivel N>".
 *
 * `ROLE_LABELS` — PR3b, unidad 3b.2: QUEDA UN CONSUMIDOR, Y TIENE FECHA
 * ----------------------------------------------------------------------
 * Su docstring anterior decía que sobrevivía porque borrarlo "rompería la
 * compilación de seis archivos sin arreglar ninguno". De esos seis, `UsersFilterBar`,
 * `UserTableRow` y `lib/users/usersFilter.ts` ya pasaron al SUJETO en esta unidad;
 * quedan `RoleSelectField` y `EditUserModal`, que mueren con 3b.3/3b.4. Se conserva
 * una unidad más, no "hasta que se pueda": un argumento de conveniencia sin fecha es
 * cómo este mapa sobrevivió a dos cambios de contrato.
 *
 * --- documentación anterior, conservada por su razonamiento sobre el display ---
 * Spanish display label for the user's RBAC role.
 *
 * Maps EXACTLY the five roles the backend issues (mirrors `enums.py` /
 * `application/services/rbac.py`, PRD §3.1) to a display string. Figma's
 * "Rol: Soporte técnico" is mock copy, not a sixth role — the real role from claims
 * renders through this map; an unrecognized role never falls through to that string
 * (design.md Decision 4, open question "Rol: Soporte técnico").
 *
 * PROJECT-SCOPED SEMANTICS (product decision, 4R follow-up correction — finding F1):
 * "Rol: X" is the user's role IN THE PROJECT THEY ARE CURRENTLY VIEWING, not a global
 * identity attribute. Concretely:
 *   - `activeProjectId` set -> the role for THAT project only, after a membership
 *     check identical to `canDo`'s (`useCan.ts`, AD-B6-4 defense in depth — a JWT can
 *     carry `roles[pid]` for a project the user is not a member of; the backend denies
 *     it with 403). NEVER falls back to another project's role: if the user has no
 *     verified role in the project being viewed, the label is omitted.
 *   - `activeProjectId` null (the `inicio` screen has no active project by design) ->
 *     falls back to the user's single VERIFIED membership (same membership check).
 *     Zero or more than one verified membership omits the label.
 *
 * Consumed by `AppTopBarClient` (Fase 6) with `claims` + `activeProjectId`; the result
 * (a plain `string | null`) is then passed down to the pure `UserIdentityBlock` as a
 * PROP named `roleLabel` — that molecule never imports or calls this function itself
 * (it stays free of hooks/store reads, the purity boundary `AppSidebar`/
 * `AppSidebarClient` also follow).
 *
 * `"none"` (identity-authz-and-areas, task 5.9): the "Usuarios" admin listing's
 * `GET /users` returns this value for a user with no org-scoped grant at all
 * (`_role_for_grants`, `api/routers/users.py`) — a real, reachable value this map
 * needs a label for now that `UserTableRow.tsx` renders REAL rows instead of mock
 * ones (every mock fixture always had a real 5-role value, so this case never came
 * up before).
 */

import { ADMIN_SUBJECT_LABEL, levelDisplayName } from "@/lib/users/userSubject";
import type { Claims } from "@/types/api";

/**
 * Exported (additive — was module-private) so the "Usuarios" mock module
 * (ledger batch D, `lib/users/mockUsers.ts`) can reuse the EXACT SAME role-key
 * -> Spanish-label mapping instead of re-declaring a second copy that could
 * drift — the same additive-export idiom `SourceList.tsx` already established
 * for `getStatusConfig`. Zero behavior change for `roleLabel()` below, which
 * reads the same const it always did.
 */
export const ROLE_LABELS: Record<string, string> = {
  org_admin: "Administrador",
  project_manager: "Gerente de proyecto",
  analyst: "Analista",
  qa: "QA",
  viewer: "Lector",
  none: "Sin rol",
};

/**
 * Resolve the Spanish display label for the user's role in the project they are
 * CURRENTLY VIEWING.
 *
 * `activeProjectId` set: a membership-checked role lookup for that project only — never
 * a cross-project fallback. `activeProjectId` null (e.g. `inicio`): the user's single
 * verified membership, membership-checked the same way. Anything else (an active
 * project with no verified role, or zero/multiple verified memberships when none is
 * selected, or an unrecognized role) resolves to `null`. Never invents a role the
 * backend didn't issue.
 */
export function roleLabel(claims: Claims | null, activeProjectId: string | null): string | null {
  // `activeProjectId` se conserva en la firma y se IGNORA. No es descuido:
  // el sujeto del modelo nuevo NO depende de la colección que se esté viendo.
  // Un Nivel es del ÁREA, no del proyecto, así que "tu rol en este proyecto"
  // dejó de existir como concepto. Se conserva el parámetro para no editar los
  // call sites en el mismo diff que cambia la semántica; su retiro va con la
  // unidad que rehaga la pantalla de Usuarios.
  void activeProjectId;
  if (!claims) return null;

  // El sujeto ADMIN primero: no tiene Área ni Nivel por definición
  // (`users_subject_shape`), así que preguntar por su Nivel daría `null` y la
  // etiqueta desaparecería justo para la persona que más necesita saber qué es.
  if (claims.is_admin === true) return ADMIN_SUBJECT_LABEL;

  const level = claims.level;
  if (!level) return null;

  // El ALIAS gana sobre el número cuando existe: es el nombre que la
  // organización le puso al Nivel, y `areas-folders-levels` lo declara sin
  // efecto funcional pero visible. Sin alias, el número — nunca ninguno de los
  // dos inventado.
  //
  // PR3b: la composición se DELEGA a `levelDisplayName` en vez de repetirse.
  // La celda de la tabla y esta etiqueta describen a la misma persona, y dos
  // composiciones a mano divergen — la forma de la divergencia sería que la
  // barra superior y la fila digan cosas distintas del mismo Nivel.
  return `${level.area_name} — ${levelDisplayName(level.level_number, level.alias)}`;
}
