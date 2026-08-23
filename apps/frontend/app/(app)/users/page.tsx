"use client";

import { useState } from "react";
import { useMockUsers } from "@/lib/users/useMockUsers";
import { MOCK_RESPONSIBLE_OPTIONS } from "@/lib/users/mockUsers";
import { UsersFilterBar } from "@/components/molecules/UsersFilterBar";
import { NewUserModal } from "@/components/organisms/NewUserModal";
import { UsersTableSection } from "@/components/molecules/UsersTableSection";
import type { UserRole } from "@/types/users";

/**
 * Users management page — Figma migration ledger D.1 ("usuarios - page",
 * frame 943:23503, openspec/metrics/figma-migration-ledger.json batch D).
 * NEW route — there is no pre-Figma page to replace and no backend at all
 * (verified: no `users.py` router anywhere in
 * `apps/backend/src/mobeats_kb/api/routers/`). Containers are MOCKS by
 * explicit product decision: styles and navigation now, integration later
 * (`useMockUsers`, `lib/users/useMockUsers.ts`).
 *
 * Elements this page owns beyond the table: the title + subtitle, verbatim
 * from the design ("Usuarios" / "Visualiza y administra a los usuarios del
 * backoffice") — rendered here, NOT pushed into `AppTopBarClient`'s
 * `leftSlot`, exactly like `app/(app)/sources/page.tsx` already does for its
 * own static heading (that mechanism exists for genuinely DYNAMIC per-route
 * titles). The Figma frame's own "navbar" node (title + subtitle + a "User
 * Info Container" showing a mock "[user]"/"Rol: Soporte técnico") is Figma's
 * flat per-mockup chrome duplicate of `AppTopBarClient` — as with every other
 * migrated page, only the page-specific title/subtitle is taken from it.
 *
 * Pagination: client-side over the mock list (`lib/pagination.ts`, reused
 * UNCHANGED from ledger batch C) — the design's own literal "1 - 1 de 7"
 * readout is internally inconsistent with its own "Rows por página: 10"
 * default (10 covers all 7 rows on one page), so the real computed label
 * ("1 - 7 de 7") is used instead, exactly as batch C's own note prescribes:
 * "paginate CLIENT-SIDE so the readout shows real numbers rather than the
 * design's literal string." Default page size is 10 (the design's own
 * "Rows por página" value for THIS frame) — a page-local choice, not
 * `lib/pagination.ts`'s shared `DEFAULT_PAGE_SIZE` (4, batch C's own
 * page-specific default for a DIFFERENT frame).
 *
 * Filters ("Rol"/"Responsable"): verified 2-dropdown shape (see
 * `UsersFilterBar.tsx`), both real client-side filters over the mock list —
 * "Rol" uses the 5 IMPLEMENTED roles (see `types/users.ts`), "Responsable" a
 * mock-only field (see `lib/users/mockUsers.ts`).
 *
 * "Nuevo usuario" / arrow_forward: both rendered disabled — no create-user
 * modal (ledger D.3/D.4) and no user-detail route exist yet in this section's
 * frames. See `UsersFilterBar.tsx` / `UserTableRow.tsx` for the rationale.
 *
 * Nav wiring OUT of scope for this sub-batch (D-i): the pinned
 * `UserMenuClient.test.tsx` defers the "Usuarios" menu entry to "batch #5
 * (routes do not exist yet)" — that pinned surface is not touched here;
 * wiring `/users` into the menu/sidebar now that the route exists is a
 * follow-up decision left to the maintainer.
 *
 * Spec requirement: none yet — ad hoc apply order (ledger batch D, roadmap
 * batch 5), no spec/design/tasks artifact exists for this change name.
 */
export default function UsersPage() {
  const { users } = useMockUsers();

  const [roleFilter, setRoleFilter] = useState<UserRole | "all">("all");
  const [responsibleFilter, setResponsibleFilter] = useState<string | "all">("all");
  const [page, setPage] = useState(1);
  const [newUserOpen, setNewUserOpen] = useState(false);
  const [pageSize, setPageSize] = useState(10);

  function handleRoleFilterChange(value: UserRole | "all") {
    setRoleFilter(value);
    setPage(1);
  }

  function handleResponsibleFilterChange(value: string | "all") {
    setResponsibleFilter(value);
    setPage(1);
  }

  function handlePageSizeChange(size: number) {
    setPageSize(size);
    setPage(1);
  }

  // `min-h-full`, not `min-h-screen` — same fix and same reason as `sources/page.tsx`:
  // no inner scroll container here, so the page grows and the shell's `<main>` stays
  // the single scroller. `min-h-screen` exceeded `main`'s `100vh - 70px` height
  // unconditionally and forced a second scrollbar. Guarded by
  // `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.
  return (
    <main className="flex min-h-full flex-col gap-6 p-8">
      <div>
        <h1 className="text-2xl font-medium text-foreground">Usuarios</h1>
        <p className="text-base text-foreground">
          Visualiza y administra a los usuarios del backoffice
        </p>
      </div>

      <UsersFilterBar
        roleFilter={roleFilter}
        onRoleFilterChange={handleRoleFilterChange}
        responsibleFilter={responsibleFilter}
        onResponsibleFilterChange={handleResponsibleFilterChange}
        responsibleOptions={MOCK_RESPONSIBLE_OPTIONS}
        onNewUser={() => setNewUserOpen(true)}
      />

      <UsersTableSection
        users={users}
        roleFilter={roleFilter}
        responsibleFilter={responsibleFilter}
        page={page}
        pageSize={pageSize}
        onPageChange={setPage}
        onPageSizeChange={handlePageSizeChange}
      />

      {/* NewUserModal (ledger D.3) mounted here so the "Nuevo usuario" button has a
          real destination. Its onCreateUser is left to the component's own mock
          default: no users backend exists (no `users.py` router), and supplying a
          fake handler from the page would only move the mock one layer up without
          making anything more real. */}
      <NewUserModal open={newUserOpen} onOpenChange={setNewUserOpen} />
    </main>
  );
}
