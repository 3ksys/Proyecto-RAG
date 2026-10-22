/**
 * UsersTableSection.tsx — Pure presentation molecule.
 *
 * Figma migration ledger D.1 ("usuarios - page"). The glue between "every
 * fetched user" (what `useUsers()` supplies) and "the current page of
 * filtered rows" a real `<table>` renders: applies `filterUsersBySubject`
 * (`lib/users/usersFilter.ts`) then `paginate`/`getPageCount`/`clampPage`
 * (`lib/pagination.ts`, reused UNCHANGED from ledger batch C) to the RAW
 * `users` prop, and renders `UsersTable` + `TablePagination` for the result.
 *
 * `clampPage` matters here for the exact same reason `SourcesTableSection.tsx`
 * documents: narrowing a filter can shrink the total below the caller's
 * current `page` — this component clamps so the table never renders a page
 * number that no longer exists.
 *
 * CORRECTION (identity-authz-and-areas, task 5.9): the `responsibleFilter`
 * prop and its filtering are REMOVED (see `usersFilter.ts` for why), and the
 * `users` prop is now the real `useUsers()` (`GET /users`) result.
 *
 * P-10 — BUSCADOR Y ORDEN. El orden de operaciones es el de
 * `SourcesTableSection.tsx` y por la misma razón: filtrar (Acceso + Estado +
 * buscador, con AND) → ordenar → paginar. Ordenar después de paginar ordenaría sólo la
 * página visible bajo un encabezado que promete la lista entera.
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 */

import {
  filterUsersBySearch,
  filterUsersByStatus,
  filterUsersBySubject,
} from "@/lib/users/usersFilter";
import type { UserStatusFilterValue } from "@/lib/users/usersFilter";
import { sortUsers } from "@/lib/users/usersSort";
import type { UserLabelResolvers, UsersViewState } from "@/lib/users/usersSort";
import { getUserStatusConfig } from "@/components/molecules/UserStatusPill";
import { getPageCount, clampPage, paginate } from "@/lib/pagination";
import { UsersTable } from "@/components/molecules/UsersTable";
import { TablePagination } from "@/components/molecules/TablePagination";
import type { SubjectFilterValue } from "@/lib/users/userSubject";
import type { UserRecord } from "@/types/users";

/**
 * La etiqueta VISIBLE del estado, cableada acá desde su única fuente
 * (`UserStatusPill`): `lib/` no importa de `components/`. Exportada para que la
 * página arme las opciones del filtro "Estado" con las MISMAS etiquetas.
 */
export const USER_LABELS: UserLabelResolvers = {
  statusLabel: (status) => getUserStatusConfig(status).label,
};

export interface UsersTableSectionProps {
  /** RAW, unfiltered/unpaginated — the full list the real `useUsers()` hook supplies. */
  users: UserRecord[];
  subjectFilter: SubjectFilterValue;
  /** Filtro "Estado", valor exacto (RELIABILITY-002); ver `lib/users/usersFilter.ts`. */
  statusFilter: UserStatusFilterValue;
  /** Búsqueda + orden (P-10); ver `lib/users/usersSort.ts`. */
  view: UsersViewState;
  onViewChange: (next: UsersViewState) => void;
  page: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  onPageSizeChange: (pageSize: number) => void;
  /** Passed through to `UsersTable`/`UserTableRow` (PR3b unidad 5). */
  onEditUser?: (user: UserRecord) => void;
}

export function UsersTableSection({
  users,
  subjectFilter,
  statusFilter,
  view,
  onViewChange,
  page,
  pageSize,
  onPageChange,
  onPageSizeChange,
  onEditUser,
}: UsersTableSectionProps) {
  // 1. filtrar -> 2. ordenar -> 3. paginar. No reordenar; ver el docstring.
  const filtered = filterUsersBySearch(
    filterUsersByStatus(filterUsersBySubject(users, subjectFilter), statusFilter),
    view.search,
    USER_LABELS
  );
  const sorted = sortUsers(filtered, view.sortKey, view.sortDirection, USER_LABELS);
  const pageCount = getPageCount(sorted.length, pageSize);
  const currentPage = clampPage(page, pageCount);
  const pageItems = paginate(sorted, currentPage, pageSize);

  return (
    <div className="flex flex-col gap-4">
      <UsersTable
        users={pageItems}
        view={view}
        onViewChange={onViewChange}
        onEditUser={onEditUser}
      />
      <TablePagination
        page={currentPage}
        pageCount={pageCount}
        pageSize={pageSize}
        totalItems={sorted.length}
        onPageChange={onPageChange}
        onPageSizeChange={onPageSizeChange}
      />
    </div>
  );
}
