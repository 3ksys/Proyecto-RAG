/**
 * UserTableRow.tsx — Pure presentation molecule.
 *
 * Figma migration ledger D.1 ("usuarios - page", frame 943:23503,
 * openspec/metrics/figma-migration-ledger.json batch D). Renders ONE row of
 * the "Usuarios" table.
 *
 * COLUMN MAPPING — verified against the actual Figma-generated markup: the
 * header row ("Question header", node 943:23521..943:23526) and each
 * "usuario - backoffice - row" (e.g. node 943:23527) align by POSITION like
 * this:
 *
 *   Header cell        Row cell content
 *   ------------------  -------------------------------------------
 *   Nombre (flex-1)     user name
 *   Email  (flex-1)     user email
 *   Acceso (flex-1)     PLAIN TEXT — no chip wrapper (verified: the row's
 *                        third cell is a bare `<p>`, unlike Sincronización's
 *                        two `Badge`-wrapped chips on the sources table)
 *   Estado (w-300)      UserStatusPill (ledger D.2)
 *   (blank, w-64)       Icon button — arrow_forward
 *
 * PR3b — LA COLUMNA "ROL" MUERE Y LA REEMPLAZA EL SUJETO
 * -------------------------------------------------------
 * Renderizaba `ROLE_LABELS[user.role]`, y `role` es un campo que
 * `UserManagementItem` dejó de emitir en PR2b: la expresión era
 * `ROLE_LABELS[undefined]` → `undefined`, que React dibuja como **celda
 * vacía**. Degradaba en silencio, y el silencio ES el defecto: un usuario sin
 * sujeto es el estado normal de un alta self-service, así que la celda en
 * blanco era exactamente el caso que había que ver.
 *
 * Tres señales para ese estado y ninguna redundante: el TEXTO ("Sin asignar",
 * nunca una cadena vacía), el ESTADO estructural (`data-subject-state`, que no
 * depende de la copia y es lo que un test puede aseverar sin acoplarse al
 * texto) y el MOTIVO (`title`, qué le falta y para qué).
 *
 * El encabezado dice "Acceso" y no "Sujeto": "sujeto" es vocabulario del
 * modelo, y lo que la columna responde para las tres formas —Administrador,
 * Área+Nivel, o nada todavía— es a qué tiene acceso esta persona.
 *
 * arrow_forward action — CORRECTED, PR3b unidad 5. The module docstring used
 * to say this action was ALWAYS disabled because "no user-detail screen
 * exists in this section's Figma frames" and Figma names no other row-level
 * control. That premise assumed "detail" meant a separate PAGE route, and
 * none was ever designed — but the two "editar usuario" frames (ledger D.4/
 * D.5, `EditUserModal.tsx`) already ARE this row's detail/edit surface, and
 * `PATCH /users/{id}` (commit `a44e764`) now backs them. Re-purposing the
 * SAME action slot Figma drew — not adding a second one next to it — opens
 * "Asignar acceso" for this row: enabled exactly when a caller wires
 * `onEditUser`, disabled otherwise. That "disabled tracks the absence of a
 * handler, not a hardcoded state" idiom mirrors D.3's own fix for the
 * "Nuevo usuario" button (see `figma-migration-ledger.json`, ref D.3,
 * "wiring").
 *
 * LA LÍNEA DE INVITACIÓN (usuarios-invitacion-y-borrado, D9): bajo el
 * `UserStatusPill` de un `pending`, "Invitación no enviada" o "Invitación
 * enviada el {dd/mm}" (`invitationLineText`). Informativa: no entra al buscador
 * ni al orden de la columna Estado.
 *
 * PURE: no hooks, no store reads, no HTTP calls — `onEditUser` is a prop, the
 * caller (`UsersPage`) owns the `PATCH` call via `useAssignUserSubject`.
 */

import { ArrowRight } from "lucide-react";
import {
  UNASSIGNED_SUBJECT_HINT,
  subjectLabel,
  subjectState,
} from "@/lib/users/userSubject";
import { UserStatusPill } from "@/components/molecules/UserStatusPill";
import { invitationLineText } from "@/lib/users/invitationLine";
import type { UserRecord } from "@/types/users";

export interface UserTableRowProps {
  user: UserRecord;
  /** Opens "Asignar acceso" (`EditUserModal`) for this row. Undefined keeps
   * the action disabled — see module docstring. */
  onEditUser?: (user: UserRecord) => void;
}

/**
 * UserTableRow — pure molecule. Renders one Figma-table row for the
 * "Usuarios" page (ledger D.1). See module docstring for the verified column
 * mapping and the arrow_forward action's always-disabled contract.
 */
export function UserTableRow({ user, onEditUser }: UserTableRowProps) {
  const state = subjectState(user.subject);
  const unassigned = state === "unassigned";
  const invitationLine = invitationLineText(user);

  return (
    <tr data-testid="user-table-row" data-user-id={user.id}>
      {/* Nombre */}
      <td className="border-b border-muted p-4 align-top text-sm text-foreground [word-break:break-word]">
        {user.display_name}
      </td>

      {/* Email */}
      <td className="border-b border-muted p-4 align-top text-sm text-foreground [word-break:break-word]">
        {user.email}
      </td>

      {/* Acceso — el SUJETO, texto plano sin chip (ver el mapeo de columnas). */}
      <td
        className={
          unassigned
            ? "border-b border-muted p-4 align-top text-sm italic text-muted-foreground"
            : "border-b border-muted p-4 align-top text-sm text-foreground"
        }
        data-testid="user-table-row-subject"
        data-subject-state={state}
        title={unassigned ? UNASSIGNED_SUBJECT_HINT : undefined}
      >
        {subjectLabel(user.subject)}
      </td>

      {/* Estado — UserStatusPill (ledger D.2) + la línea de invitación de un `pending`. */}
      <td className="w-[300px] border-b border-muted px-4 py-[18px] align-middle">
        <div className="flex flex-col items-start gap-1">
          <UserStatusPill status={user.status} />
          {invitationLine !== null && (
            <span
              className="text-xs text-muted-foreground"
              data-testid="user-table-row-invitation"
            >
              {invitationLine}
            </span>
          )}
        </div>
      </td>

      {/* Acciones — arrow_forward, abre "Asignar acceso" (ver docstring del módulo). */}
      <td className="w-[64px] border-b border-muted px-4 py-[18px] align-middle">
        <div className="flex items-center justify-center">
          <button
            type="button"
            aria-label={
              onEditUser
                ? `Asignar acceso a ${user.display_name}`
                : `Asignar acceso a ${user.display_name} (no disponible)`
            }
            title={
              onEditUser
                ? "Asignar Área, Sub-área y Nivel"
                : "No disponible: no hay ninguna acción cableada para esta fila."
            }
            disabled={!onEditUser}
            onClick={() => onEditUser?.(user)}
            className="flex size-8 items-center justify-center rounded-full text-foreground disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ArrowRight className="size-5" aria-hidden="true" />
          </button>
        </div>
      </td>
    </tr>
  );
}
