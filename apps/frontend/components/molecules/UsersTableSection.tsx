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
 * PURE: no hooks, no store reads, no HTTP calls.
 */

import { filterUsersBySubject } from "@/lib/users/usersFilter";
import { getPageCount, clampPage, paginate } from "@/lib/pagination";
import { UsersTable } from "@/components/molecules/UsersTable";
import { TablePagination } from "@/components/molecules/TablePagination";
import type { SubjectFilterValue } from "@/lib/users/userSubject";
import type { UserRecord } from "@/types/users";

export interface UsersTableSectionProps {
  /** RAW, unfiltered/unpaginated — the full list the real `useUsers()` hook supplies. */
  users: UserRecord[];
  subjectFilter: SubjectFilterValue;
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
  page,
  pageSize,
  onPageChange,
  onPageSizeChange,
  onEditUser,
}: UsersTableSectionProps) {
  const filtered = filterUsersBySubject(users, subjectFilter);
  const pageCount = getPageCount(filtered.length, pageSize);
  const currentPage = clampPage(page, pageCount);
  const pageItems = paginate(filtered, currentPage, pageSize);

  return (
    <div className="flex flex-col gap-4">
      <UsersTable users={pageItems} onEditUser={onEditUser} />
      <TablePagination
        page={currentPage}
        pageCount={pageCount}
        pageSize={pageSize}
        totalItems={filtered.length}
        onPageChange={onPageChange}
        onPageSizeChange={onPageSizeChange}
      />
    </div>
  );
}
