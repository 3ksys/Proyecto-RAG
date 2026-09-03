"use client";

import { useState } from "react";
import { useUsers } from "@/lib/api/useUsers";
import { useCreateUser } from "@/lib/api/useCreateUser";
import { useAreas } from "@/lib/api/useAreas";
import { Spinner } from "@/components/atoms/Spinner";
import { UsersFilterBar } from "@/components/molecules/UsersFilterBar";
import { NewUserModal } from "@/components/organisms/NewUserModal";
import { UsersTableSection } from "@/components/molecules/UsersTableSection";
import { subjectFilterOptions } from "@/lib/users/userSubject";
import { toSubjectPayload } from "@/lib/users/memberSubjectDraft";
import type { SubjectFilterValue } from "@/lib/users/userSubject";
import type { CreateUserFormInput } from "@/types/users";

/**
 * Users management page — Figma migration ledger D.1 ("usuarios - page",
 * frame 943:23503, openspec/metrics/figma-migration-ledger.json batch D).
 *
 * REAL WIRING (identity-authz-and-areas, task 5.9): `useUsers()` (`GET
 * /users`, `require_org(Action.ADMIN)`) replaces the mock container, and
 * `useCreateUser()` (`POST /users`) replaces `NewUserModal`'s mock
 * `onCreateUser` default. Verified against the shipped router
 * (`apps/backend/src/mobeats_kb/api/routers/users.py`): those are the ONLY
 * two of the three `/users` routes this screen can wire to — the third,
 * `GET /users/directory`, is the share flow's recipient picker
 * (`ShareConversationModal.tsx`), not this page.
 *
 * `EditUserModal`/`DeactivateUserModal` stay UNWIRED and unmounted: the
 * router declares no PATCH/PUT for editing a user's role/status and no
 * deactivate endpoint at all (verified by re-reading the router file — three
 * routes, no fourth). Wiring either would mean fabricating a backend
 * endpoint that does not exist; that is out of scope for a frontend task
 * and exactly the "invented control next to a real one" failure mode this
 * task's brief warns against. `UserTableRow`'s `arrow_forward` action stays
 * disabled for the same reason it always was (no detail route).
 *
 * `responsible`/"Responsable" (the mock-only field the ORIGINAL D-i page
 * rendered) is REMOVED, not kept fed by mock data next to the now-real
 * columns — see `types/users.ts`'s `UserRecord` docstring for the full
 * reasoning. There is no replacement filter for it: the real `GET /users`
 * response has no equivalent concept.
 *
 * Non-happy paths (task 5.9's brief — each is a distinct real state, not a
 * generic catch-all):
 *   - loading: `useUsers().isLoading` -> a `Spinner` (role="status"), no
 *     table, no empty-state row (avoids a false "no hay usuarios" flash
 *     before the real answer arrives).
 *   - 403 (a non-admin caller): `GET /me` (`types/api.ts`'s `MeResponse`)
 *     exposes only PROJECT-scoped roles today, never an org-scoped one, so
 *     this page has NO client-side signal to hide itself in advance — the
 *     403 is relayed by `useUsers` and rendered here as an explicit
 *     "no tenés permisos" message instead of a broken/empty table.
 *   - any other fetch error (network, 500, timeout): a generic retry
 *     message — distinct copy from the 403 case, because "you don't have
 *     access" and "something went wrong, try again" are different states a
 *     user would act on differently.
 *   - `POST /users` 409 (duplicate email) / 403 (a non-admin submitting
 *     anyway) are mapped to tailored copy in `handleCreateUser` below,
 *     read off the mutation's rejected error via a STRUCTURAL cast — never
 *     an `ApiError` import — mirroring `ConversationDeleteFlow.tsx`'s own
 *     `.status` read without importing `lib/api/client.ts` (architectural
 *     boundary: components/app MUST NOT import that module, including
 *     type-only imports).
 *
 * Elements this page owns beyond the table: the title + subtitle, verbatim
 * from the design ("Usuarios" / "Visualiza y administra a los usuarios del
 * backoffice") — rendered here, NOT pushed into `AppTopBarClient`'s
 * `leftSlot` (that mechanism exists for genuinely DYNAMIC per-route titles).
 *
 * Pagination stays CLIENT-SIDE (`lib/pagination.ts`, ledger batch C): `GET
 * /users` has no `limit`/`offset` params.
 *
 * Nav wiring OUT of scope for this task, same as the original D-i decision:
 * the pinned `UserMenuClient.test.tsx` defers the "Usuarios" menu entry to
 * "batch #5 (routes do not exist yet)" — wiring `/users` into the
 * menu/sidebar remains a follow-up decision left to the maintainer.
 *
 * Spec requirement: design.md §7 S3/S3b (identity-authz-and-areas).
 */
export default function UsersPage() {
  const { data: users, isLoading, isError, error } = useUsers();
  const areasQuery = useAreas();
  const createUserMutation = useCreateUser();

  const [subjectFilter, setSubjectFilter] = useState<SubjectFilterValue>("all");
  const [page, setPage] = useState(1);
  const [newUserOpen, setNewUserOpen] = useState(false);
  const [pageSize, setPageSize] = useState(10);

  // Las opciones se DERIVAN de las filas cargadas, y para filtrar es correcto:
  // solo se puede filtrar lo que se cargo. Las opciones ASIGNABLES del alta NO
  // pueden derivarse igual —salen de `GET /areas`—: derivadas de la lista, la
  // primera persona de un Area no seria creable nunca y un Area nueva seria
  // invisible. Las dos derivaciones se ven iguales y solo una es valida.
  const subjectOptions = subjectFilterOptions(users ?? []);

  function handleSubjectFilterChange(value: SubjectFilterValue) {
    setSubjectFilter(value);
    setPage(1);
  }

  function handlePageSizeChange(size: number) {
    setPageSize(size);
    setPage(1);
  }

  /**
   * Wraps `useCreateUser`'s mutation so `NewUserModal` never has to know
   * about HTTP status codes. Reads `.status` via a structural cast on the
   * rejected error (never imports `ApiError`), same idiom
   * `ConversationDeleteFlow.tsx` already uses.
   */
  async function handleCreateUser(input: CreateUserFormInput) {
    try {
      await createUserMutation.mutateAsync({
        first_name: input.first_name,
        last_name: input.last_name,
        email: input.email,
        is_admin: input.is_admin,
        // `toSubjectPayload` es el UNICO traductor del borrador al cable: las
        // cadenas vacias se vuelven `null` y nunca viajan como ids.
        ...toSubjectPayload(input.subject),
      });
    } catch (err) {
      const status = (err as { status?: number } | null)?.status;
      if (status === 409) {
        throw new Error("Ya existe un usuario con ese email.");
      }
      if (status === 403) {
        throw new Error("No tenés permisos para crear usuarios.");
      }
      throw new Error("No se pudo crear el usuario. Intentá de nuevo.");
    }
  }

  const forbidden = isError && (error as { status?: number } | null)?.status === 403;

  // El catalogo de Areas se gatea con `asignar_area_subarea_nivel` y el alta con
  // `crear_editar_desactivar_usuarios`: son claves DISTINTAS, asi que un 403 de
  // `/areas` es un caso REAL —un administrador que puede crear usuarios y no
  // asignarles Area—. Se DICE explicitamente; tres selectores vacios se leerian
  // como "no hay Areas", que es una afirmacion falsa sobre la organizacion.
  const areasStatus = (areasQuery.error as { status?: number } | null)?.status;
  const areasNotice = !areasQuery.isError
    ? null
    : areasStatus === 403
      ? "No tenés permiso para asignar Área y Nivel, así que sólo podés crear administradores. Pedile a otro administrador que le asigne el acceso."
      : "No pudimos cargar las Áreas. Podés crear el usuario sin acceso y asignárselo después.";

  // `min-h-full`, not `min-h-screen` — same fix and same reason as `sources/page.tsx`:
  // no inner scroll container here, so the page grows and the shell's `<main>` stays
  // the single scroller. Guarded by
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
        subjectFilter={subjectFilter}
        subjectOptions={subjectOptions}
        onSubjectFilterChange={handleSubjectFilterChange}
        onNewUser={() => setNewUserOpen(true)}
      />

      {isLoading && (
        <div className="flex items-center gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
          <Spinner label="Cargando usuarios..." />
          <span className="text-xs text-muted-foreground">Cargando…</span>
        </div>
      )}

      {!isLoading && isError && (
        <p role="alert" className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive">
          {forbidden
            ? "No tenés permisos para ver esta sección. Pedile a un administrador que te otorgue acceso."
            : "No pudimos cargar los usuarios. Intentá de nuevo más tarde."}
        </p>
      )}

      {!isLoading && !isError && (
        <UsersTableSection
          users={users ?? []}
          subjectFilter={subjectFilter}
          page={page}
          pageSize={pageSize}
          onPageChange={setPage}
          onPageSizeChange={handlePageSizeChange}
        />
      )}

      <NewUserModal
        open={newUserOpen}
        onOpenChange={setNewUserOpen}
        areas={areasQuery.data ?? []}
        areasNotice={areasNotice}
        onCreateUser={handleCreateUser}
      />
    </main>
  );
}
