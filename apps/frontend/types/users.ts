/**
 * types/users.ts — UI-layer types for the "Usuarios" screen (Figma migration
 * ledger batch D, openspec/metrics/figma-migration-ledger.json — roadmap_batch 5;
 * real backend wiring landed in identity-authz-and-areas, task 5.9).
 *
 * CORRECTION (task 5.9): this file's original docstring said "there is no
 * `users.py` router anywhere" — that premise is now FALSE. `apps/backend/src/
 * mobeats_kb/api/routers/users.py` exists (`GET /users`, `POST /users`,
 * `GET /users/directory`), so the WIRE-LEVEL contract for those three routes
 * now lives in `types/api.ts` (`UserManagementRow`, `CreateUserRequest`,
 * `UserDirectoryEntry`, ...), per that file's own "do not fold these in until a
 * real backend contract exists" instruction.
 *
 * CORRECTED (PR3b unidad 5): this docstring used to say `api/routers/users.py`
 * declared exactly THREE routes and that neither "Editar usuario" nor
 * "Desactivar usuario" could be wired for the same reason. `PATCH
 * /users/{user_id}` (commit `a44e764`) makes that a FOURTH route, and it is
 * exactly what "Asignar acceso" (`EditUserModal`, `AssignSubjectTarget` below)
 * needs — `UsersPage` now mounts it, backed by `useAssignUserSubject`.
 *
 * `DeactivateUserTarget` (the "Desactivar usuario" modal) stays mock-only:
 * re-verified by re-reading `api/routers/users.py` — of its four routes (GET
 * /users, POST /users, PATCH /users/{user_id}, GET /users/directory), none
 * deactivates a user. `DeactivateUserModal` therefore stays UNWIRED (same
 * mock `onDeactivateUser` no-op default it always had) — wiring it would mean
 * fabricating a backend endpoint that does not exist, which is out of scope
 * for a frontend task and exactly the "mock next to real, indistinguishable"
 * failure mode this file's own history already warns about.
 *
 * `UserStatus` stays here (not `types/api.ts`): es vocabulario de UI —el literal
 * display-only—, no la forma de un body.
 *
 * PR3b, unidad 3b.4: `UserRole`/`ALL_USER_ROLES` SE RETIRAN. Su docstring
 * anterior avisaba que sobrevivían sólo porque borrarlos "rompería la
 * compilación de tres archivos sin arreglar ninguno" — con `RoleSelectField`
 * retirado (reemplazado por `MemberSubjectFields` en el alta, y por los mismos
 * tres selectores en `EditUserModal`), ya no queda ningún consumidor.
 */

import type { MemberSubjectDraft } from "@/lib/users/memberSubjectDraft";
import type { InvitationState, UserSubject } from "@/types/api";

/**
 * "status usuario backoffice" (ledger D.2, frame 943:23536) — three variants
 * verified directly against the design context dump:
 *   - "active"   -> Activo    (M3 role Success / On-Success)
 *   - "inactive" -> Inactivo  (M3 role Surface Variant bg; see UserStatusPill.tsx
 *                    for why the text role deviates from the frame's literal
 *                    "Outline" choice — that pairing measures ~2.96:1, below even
 *                    the non-text 3:1 floor)
 *   - "pending"  -> Pendiente (M3 role Secondary / On-Secondary)
 */
export type UserStatus = "active" | "inactive" | "pending";

/**
 * One row of the "Usuarios" table (ledger D.1, frame 943:23503) — the domain shape
 * the real `GET /users` listing is mapped into (task 5.9's `useUsers` hook), NOT a
 * verbatim copy of the wire response (`UserManagementRow`, `types/api.ts`): `grants`
 * is dropped because nothing in this UI renders it yet (no dead data carried for its
 * own sake).
 *
 * CORRECTION (task 5.9): `responsible` is REMOVED. It was a mock-only field with no
 * backend concept anywhere — verified again against the shipped `GET /users` response
 * (`UserManagementRow`: id/email/display_name/status/role/grants, nothing else) — and
 * mixing it into a table that is now REAL data would render an invented column next
 * to real ones, indistinguishable from each other. The "Responsable" filter/column
 * are removed with it (`UsersFilterBar.tsx`, `usersFilter.ts`).
 *
 * `name` -> `display_name`, matching the backend's own field name exactly, since this
 * type now maps a real response instead of standing in for one.
 *
 * PR3b: `role` MUERE Y LO REEMPLAZA `subject`, Y NO ES UN RENOMBRE
 * -----------------------------------------------------------------
 * `_role_for_grants` resumía los grants de un usuario en un valor del enum; ese
 * resumen no tiene traducción, porque el modelo nuevo no tiene un escalar que
 * responda "qué es esta persona": tiene un sujeto con FORMA —Administrador, o
 * Área (+ Sub-área) + Nivel, o todavía ninguno—.
 *
 * `subject` es el objeto del cable TAL CUAL (`UserSubject`, `types/api.ts`) y no
 * una etiqueta ya compuesta: la etiqueta la produce `subjectLabel`
 * (`lib/users/userSubject.ts`) en UN solo lugar, y guardarla acá obligaría a
 * cada consumidor a decidir si confía en la etiqueta o en los ids.
 */
export interface UserRecord {
  id: string;
  display_name: string;
  email: string;
  subject: UserSubject;
  status: UserStatus;
  /**
   * El estado de la invitación TAL CUAL viene del cable (`null` salvo para un
   * `pending`). La línea que lo resume bajo el `UserStatusPill` la compone
   * `invitationLineText` (`lib/users/invitationLine.ts`) en un solo lugar, y NO
   * entra al buscador ni al orden: es informativa.
   */
  invitation: InvitationState | null;
}

/**
 * Payload del submit del modal "Nuevo usuario" (`POST /users`).
 *
 * PR3b: NO ES `{email, role}` NI UN RENOMBRE DE ESO
 * --------------------------------------------------
 * El cuerpo del alta pasó a nombre + apellido + email + la disyunción
 * Administrador / Área+Nivel (+Sub-área opcional). Los cambios de esta forma y
 * su razón:
 *
 * - **`role` MUERE.** El enum se retiró; el sujeto no es un escalar.
 * - **`first_name`/`last_name` VUELVEN.** La versión anterior no tenía "Nombre"
 *   con un argumento correcto para su momento —el cuerpo aceptaba sólo
 *   `{email, role}` y `display_name` se derivaba del local-part del email, así
 *   que el input habría sido tipeado y descartado en silencio—. Ahora el cuerpo
 *   los pide y `display_name` se deriva de los dos.
 * - **`active` sigue afuera**: el usuario nace `pending` y se activa en su
 *   primer login.
 *
 * `subject` es el BORRADOR del formulario (`MemberSubjectDraft`, con cadenas
 * vacías para "no elegido") y no la forma del cable: la traducción a
 * `area_id`/`subarea_id`/`level_id` con sus `null` la hace `toSubjectPayload` en
 * un solo lugar. Mezclar las dos formas en un tipo obligaría a cada consumidor
 * a saber si `""` significa "no elegido" o "id vacío".
 *
 * Con `is_admin: true` el `subject` MUST estar vacío, y el modal lo garantiza
 * limpiándolo al tildar la marca: el servidor responde 422 si un administrador
 * trae Área o Nivel —los rechaza, no los ignora—.
 */
export interface CreateUserFormInput {
  first_name: string;
  last_name: string;
  email: string;
  is_admin: boolean;
  subject: MemberSubjectDraft;
}

/**
 * Target user for "Asignar acceso" — PR3b, unidad 3b.4. Reemplaza a
 * `EditableUserFields`: el modal ya no edita `name`/`role`/`active` (ninguno de
 * los tres tiene endpoint — `PATCH /users/{id}` acepta SÓLO Área, Sub-área y
 * Nivel), así que lo único que necesita del usuario es su identidad EN
 * LECTURA (`display_name`/`email`, deshabilitados) y el `subject` ACTUAL, del
 * que `draftFromSubject` (`lib/users/memberSubjectDraft.ts`) deriva los
 * valores originales del formulario.
 *
 * `status` viaja en lectura para el texto de la confirmación de cambio de tipo
 * (`adminRoleChangeText`): un `pending` nunca inició sesión, así que no hay
 * sesión que anunciar como cerrada (READABILITY-004 del 4R de
 * asignar-rol-administrador). No es editable.
 */
export interface AssignSubjectTarget {
  id: string;
  display_name: string;
  email: string;
  status: UserStatus;
  subject: UserSubject;
}

/**
 * Target user for the "Desactivar usuario" modal (ledger D.6, frame 943:23591). Only
 * `id` (the mock deactivate call's argument) and `email` (interpolated into the
 * confirmation copy, "Al desactivar al usuario {email} ...") are needed.
 */
export type DeactivateUserTarget = Pick<UserRecord, "id" | "email">;
