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
 * What REMAINS mock-only here, and why: `EditableUserFields`/`EditUserChanges`
 * (the "Editar usuario" modal) and `DeactivateUserTarget` (the "Desactivar
 * usuario" modal) — verified by re-reading `api/routers/users.py`: it declares
 * exactly THREE routes (GET /users, POST /users, GET /users/directory), no
 * PATCH/PUT for editing a user's role/status and no deactivate endpoint at all.
 * `EditUserModal`/`DeactivateUserModal` therefore stay UNWIRED (same mock
 * `onSaveUser`/`onDeactivateUser` no-op defaults they always had) — wiring them
 * would mean fabricating a backend endpoint that does not exist, which is out
 * of scope for a frontend task and exactly the "mock next to real, indistinguishable"
 * failure mode this file's own history already warns about.
 *
 * `UserRole`/`ALL_USER_ROLES`/`UserStatus` stay here (not `types/api.ts`): they
 * are UI vocabulary — the 5 grantable roles `RoleSelectField` renders as options,
 * and the display-only status literal — not a response body shape.
 *
 * PR3b, unidad 3b.2 (LECTURA): `UserRecord.role` se retiró y lo reemplazó
 * `UserRecord.subject`. `UserRole`/`ALL_USER_ROLES` **siguen acá por una unidad
 * más**, consumidos únicamente por los dos modales (`RoleSelectField`,
 * `NewUserModal`, `EditUserModal`), que se rehacen en 3b.3 y 3b.4. Retirarlos en
 * esta unidad rompería la compilación de esos tres archivos sin arreglar
 * ninguno — que es exactamente el argumento con el que `lib/auth/roleLabel.ts`
 * conservó `ROLE_LABELS` demasiado tiempo, así que acá va con fecha: mueren con
 * 3b.3/3b.4, no "cuando se pueda".
 */

import type { MemberSubjectDraft } from "@/lib/users/memberSubjectDraft";
import type { UserSubject } from "@/types/api";

/**
 * Mirrors ONLY the 5 keys `ROLE_LABELS` (`lib/auth/roleLabel.ts`) actually declares
 * — the same 5 roles RBAC / the RLS migration's `_ROLE_CHECK` constrain the DB to.
 *
 * The Figma frame for this screen (943:23503) shows 7 DIFFERENT role names (Admin,
 * Líder de área Loc, Líder de área Producto, Asesor comercial, Consultor, Líder
 * proyecto, PM) that have no counterpart in the implemented model at all — two of
 * them ("Líder de área Loc"/"Líder de área Producto") name a concept the system does
 * not have. Rendering one of those would be a UI promise the authorization layer
 * cannot keep, so the mock data below uses the IMPLEMENTED vocabulary instead. This
 * is a product decision (reconciling the two vocabularies belongs with the unbuilt
 * users backend), not a copy/rename of the design's labels.
 */
export type UserRole = "org_admin" | "project_manager" | "analyst" | "qa" | "viewer";

/**
 * All five implemented roles, in the same fixed order `ROLE_LABELS` declares them.
 * Exported (ledger D-ii, D.3/D.4/D.5) so both the "Nuevo usuario" and "Editar usuario"
 * modals' `RoleSelectField` share ONE declaration of the option list, instead of each
 * re-typing the same five-element array. `UsersFilterBar.tsx` (ledger D.1) keeps its
 * own pre-existing local `ALL_ROLES` — left untouched rather than refactored onto this
 * constant, since touching a working D-i file for a cosmetic dedupe was not part of
 * this sub-batch's assigned scope (D.3/D.4/D.5 only).
 */
export const ALL_USER_ROLES: UserRole[] = [
  "org_admin",
  "project_manager",
  "analyst",
  "qa",
  "viewer",
];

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
 * Editable fields for the "Editar usuario" modal (ledger D.4 pristine / D.5 dirty,
 * frames 943:23559 / 943:23575). `active` is modeled as a PLAIN BOOLEAN — the same
 * shape the "Nuevo usuario" switch already uses (ledger D.3) — deliberately DECOUPLED
 * from `UserRecord.status`'s three-way model ("active"|"inactive"|"pending"). Neither
 * the two Figma frames nor this sub-batch's brief specifies how a "pending" user's
 * status should map onto this boolean switch, and inventing that mapping here would be
 * a guess, not a verified decision (the same reasoning ledger D.1 already applied to
 * the role vocabulary). The caller supplies `active` explicitly; reconciling it with
 * `UserRecord.status` is deferred to whoever wires this modal to a real table row.
 */
export interface EditableUserFields {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  active: boolean;
}

/**
 * Fields the "Editar usuario" modal may actually change — excludes `id` (identifies,
 * never changes) and `email` (rendered disabled in edit mode, see `EditUserModal.tsx`'s
 * module docstring: an existing user's email cannot be changed, a deliberate design
 * decision, not a rendering accident).
 */
export type EditUserChanges = Pick<EditableUserFields, "name" | "role" | "active">;

/**
 * Target user for the "Desactivar usuario" modal (ledger D.6, frame 943:23591). Only
 * `id` (the mock deactivate call's argument) and `email` (interpolated into the
 * confirmation copy, "Al desactivar al usuario {email} ...") are needed — unlike
 * `EditableUserFields`, this modal shows or changes nothing else about the user.
 */
export type DeactivateUserTarget = Pick<UserRecord, "id" | "email">;
