/**
 * UsersTable.tsx — Pure presentation molecule.
 *
 * Figma migration ledger D.1 ("usuarios - page", frame 943:23503,
 * openspec/metrics/figma-migration-ledger.json batch D). Wraps the Figma
 * table's header row (Nombre/Email/Acceso/Estado — verified column mapping,
 * see `UserTableRow.tsx`) around one `UserTableRow` per user, reusing the
 * `components/ui/table` primitive unchanged from ledger batch C.
 *
 * The 5th header cell (the arrow_forward action column) is blank in the
 * Figma frame itself — kept visually blank here too, with an `sr-only`
 * accessible name ("Acciones") so the table stays well-formed for assistive
 * tech, mirroring the same visually-hidden-but-accessible idiom
 * `AppNav.tsx`'s `iconOnly` mode already uses.
 *
 * Empty state: renders the table SHELL (headers) with a single full-width
 * message row — the exact same idiom `SourcesTable.tsx` established for "the
 * list is non-empty but the current filter matches nothing".
 *
 * P-10 — ORDEN POR COLUMNA: Nombre, Email, Acceso y Estado llevan el
 * `SortHeaderButton` compartido dentro del `<th>`, con `aria-sort`; la columna
 * de acciones no lo lleva (no es dato). La transición de tres estados es
 * `toggleUsersSort` (`lib/users/usersSort.ts`); esta tabla sólo la dispara.
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 */

import { Table, TableHeader, TableBody, TableRow, TableHead } from "@/components/ui/table";
import { UserTableRow } from "@/components/molecules/UserTableRow";
import { SortHeaderButton, ariaSortFor } from "@/components/molecules/SortHeaderButton";
import { toggleUsersSort } from "@/lib/users/usersSort";
import type { UserSortKey, UsersViewState } from "@/lib/users/usersSort";
import type { UserRecord } from "@/types/users";

export interface UsersTableProps {
  /** Already filtered + sorted + paginated — this component renders exactly what it is given. */
  users: UserRecord[];
  /** Búsqueda + orden activos; la tabla lee sólo el orden (P-10). */
  view: UsersViewState;
  onViewChange: (next: UsersViewState) => void;
  /** Passed through to every `UserTableRow` — see its own docstring (PR3b unidad 5). */
  onEditUser?: (user: UserRecord) => void;
}

const COLUMN_COUNT = 5;

const HEAD_CLASS = "border-b border-border px-4 py-[18px] text-left text-sm";

/** Las cuatro columnas de datos, en orden de documento, con su clave de orden. */
const SORTABLE_HEADERS: { label: string; sortKey: UserSortKey; className?: string }[] = [
  { label: "Nombre", sortKey: "display_name" },
  { label: "Email", sortKey: "email" },
  { label: "Acceso", sortKey: "subject" },
  { label: "Estado", sortKey: "status", className: "w-[300px]" },
];

export function UsersTable({ users, view, onViewChange, onEditUser }: UsersTableProps) {
  return (
    <div className="w-full overflow-hidden rounded-lg shadow-m3-1">
      <Table>
        <TableHeader>
          <TableRow>
            {SORTABLE_HEADERS.map((column) => {
              const direction = view.sortKey === column.sortKey ? view.sortDirection : null;
              return (
                <TableHead
                  key={column.sortKey}
                  scope="col"
                  aria-sort={ariaSortFor(true, direction)}
                  className={column.className ? `${column.className} ${HEAD_CLASS}` : HEAD_CLASS}
                >
                  <SortHeaderButton
                    label={column.label}
                    direction={direction}
                    onToggle={() => onViewChange(toggleUsersSort(view, column.sortKey))}
                  />
                </TableHead>
              );
            })}
            <TableHead scope="col" className={`w-[64px] ${HEAD_CLASS}`}>
              <span className="sr-only">Acciones</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {users.length === 0 ? (
            <TableRow data-testid="users-table-empty-row">
              <td
                colSpan={COLUMN_COUNT}
                className="p-8 text-center text-sm text-muted-foreground"
              >
                No se encontraron usuarios con los filtros aplicados.
              </td>
            </TableRow>
          ) : (
            users.map((user) => (
              <UserTableRow key={user.id} user={user} onEditUser={onEditUser} />
            ))
          )}
        </TableBody>
      </Table>
    </div>
  );
}
