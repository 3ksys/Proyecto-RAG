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
 *   Rol    (flex-1)     PLAIN TEXT — no chip wrapper (verified: the row's
 *                        role cell is a bare `<p>`, unlike Sincronización's
 *                        two `Badge`-wrapped chips on the sources table)
 *   Estado (w-300)      UserStatusPill (ledger D.2)
 *   (blank, w-64)       Icon button — arrow_forward
 *
 * "Rol" — uses the 5-role IMPLEMENTED vocabulary (`ROLE_LABELS`,
 * `lib/auth/roleLabel.ts`, additive-exported for this exact reuse), NOT the
 * design's 7 role names — see `types/users.ts`'s module docstring for why:
 * rendering a role the authorization layer cannot represent would be a UI
 * promise the system cannot keep.
 *
 * arrow_forward action — ALWAYS disabled. No user-detail screen exists in
 * this section's Figma frames (verified: only "usuarios - page" and the two
 * "nuevo usuario"/"editar usuario"/"desactivar usuario" modals, ledger
 * D.3-D.6, none of which is a detail route) and this sub-batch (D-i) does not
 * invent one. Disabled rather than a documented no-op — mirrors
 * `SourceTableRow.tsx`'s `SyncToggle` rationale exactly: a control with
 * nothing real to do must also LOOK and BEHAVE disabled (native `disabled`
 * blocks every activation path), not fire silently on click.
 *
 * PURE: no hooks, no store reads, no HTTP calls — mirrors `SourceTableRow.tsx`'s
 * own documented contract.
 */

import { ArrowRight } from "lucide-react";
import { ROLE_LABELS } from "@/lib/auth/roleLabel";
import { UserStatusPill } from "@/components/molecules/UserStatusPill";
import type { UserRecord } from "@/types/users";

export interface UserTableRowProps {
  user: UserRecord;
}

/**
 * UserTableRow — pure molecule. Renders one Figma-table row for the
 * "Usuarios" page (ledger D.1). See module docstring for the verified column
 * mapping and the arrow_forward action's always-disabled contract.
 */
export function UserTableRow({ user }: UserTableRowProps) {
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

      {/* Rol — plain text, no chip (see module docstring's column mapping). */}
      <td
        className="border-b border-muted p-4 align-top text-sm text-foreground"
        data-testid="user-table-row-role"
      >
        {ROLE_LABELS[user.role]}
      </td>

      {/* Estado — UserStatusPill (ledger D.2). */}
      <td className="w-[300px] border-b border-muted px-4 py-[18px] align-middle">
        <UserStatusPill status={user.status} />
      </td>

      {/* Acciones — arrow_forward, always disabled (see module docstring). */}
      <td className="w-[64px] border-b border-muted px-4 py-[18px] align-middle">
        <div className="flex items-center justify-center">
          <button
            type="button"
            aria-label={`Ver detalle de ${user.display_name} (no disponible)`}
            title="No disponible: esta sección todavía no tiene una pantalla de detalle."
            disabled
            className="flex size-8 items-center justify-center rounded-full text-foreground disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ArrowRight className="size-5" aria-hidden="true" />
          </button>
        </div>
      </td>
    </tr>
  );
}
