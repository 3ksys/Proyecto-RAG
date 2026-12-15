"use client";

import { useState } from "react";
import { useInvitationsEnabled, useUsers } from "@/lib/api/useUsers";
import { useCreateUser } from "@/lib/api/useCreateUser";
import { useAreas } from "@/lib/api/useAreas";
import { useAssignUserSubject } from "@/lib/api/useAssignUserSubject";
import { useSetAdminRole } from "@/lib/api/useSetAdminRole";
import { useDeleteUser } from "@/lib/api/useDeleteUser";
import { useSetUserDeactivation } from "@/lib/api/useSetUserDeactivation";
import { useResendInvitation } from "@/lib/api/useResendInvitation";
import { useRenameUser } from "@/lib/api/useRenameUser";
import { useAuth } from "@/lib/auth/useAuth";
import { Spinner } from "@/components/atoms/Spinner";
import { UsersFilterBar } from "@/components/molecules/UsersFilterBar";
import { NewUserModal } from "@/components/organisms/NewUserModal";
import { EditUserModal } from "@/components/organisms/EditUserModal";
import type { ResendOutcome } from "@/components/organisms/EditUserModal";
import { USER_LABELS, UsersTableSection } from "@/components/molecules/UsersTableSection";
import { AdminSubjectGate } from "@/components/organisms/AdminSubjectGate";
import { subjectFilterOptions } from "@/lib/users/userSubject";
import { userStatusFilterOptions } from "@/lib/users/usersFilter";
import type { UserStatusFilterValue } from "@/lib/users/usersFilter";
import { DEFAULT_USERS_VIEW } from "@/lib/users/usersSort";
import type { UsersViewState } from "@/lib/users/usersSort";
import { toSubjectPayload } from "@/lib/users/memberSubjectDraft";
import { userActionErrorCopy, userActionTimeoutCopy } from "@/lib/users/userActionErrors";
import type { SubjectFilterValue } from "@/lib/users/userSubject";
import type { SubjectPayload } from "@/lib/users/memberSubjectDraft";
import type { InvitationSendStatus } from "@/types/api";
import type { CreateUserFormInput, UserRecord, AssignSubjectTarget } from "@/types/users";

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
 * `EditUserModal` MOUNTED (PR3b unidad 5)
 * --------------------------------------
 * `PATCH /users/{user_id}` landed in commit `a44e764`, gated with
 * `asignar_area_subarea_nivel`, and it is exactly the endpoint
 * `EditUserModal`'s "Asignar acceso" needs (`useAssignUserSubject`).
 *
 * LIFECYCLE ACTIONS LIVE IN THE SAME MODAL (usuarios-invitacion-y-borrado, D9/D10)
 * --------------------------------------------------------------------------------
 * "Eliminar usuario" (`useDeleteUser`), "Desactivar"/"Reactivar"
 * (`useSetUserDeactivation`) and "Reenviar invitación" (`useResendInvitation`,
 * offered only when `useInvitationsEnabled()` is true) are wired here as
 * injected handlers of `EditUserModal`, confirmed inside its own view. The
 * separate deactivation modal (ledger D.6) never got an endpoint while it
 * existed and was retired instead of being mounted as a nested dialog.
 *
 * `UserTableRow`'s `arrow_forward` action is re-purposed rather than left
 * disabled or given a second, invented control next to it: it now opens
 * `EditUserModal` for that row (`handleEditUser` below), reusing the ONLY
 * per-row action slot Figma's frames draw. `onAssignSubject` is injected the
 * same way `NewUserModal.onCreateUser` already is, backed by
 * `useAssignUserSubject`.
 *
 * `onRenameUser` (edit-user-display-name, OpenProject #55744) is wired the same
 * way, backed by `useRenameUser` (`PUT /users/{id}/display-name`): the modal's
 * "Nombre" section saves on its own and stays open. When the renamed user is
 * the caller, the session name is updated from the `PUT` response by the hook's
 * `onSuccess` — not here — so it holds even if this page unmounted.
 *
 * `onSetAdminRole` (asignar-rol-administrador, D6) is wired the same way,
 * backed by `useSetAdminRole` (`PUT /users/{id}/admin`): the modal's "Tipo de
 * usuario" section promotes or removes the admin role, and `isSelf` comes from
 * `claims.sub` so the modal can warn that the actor's OWN session closes. The
 * self-demotion `authStore.clear()` lives in the hook's `onSuccess`, not here:
 * it must survive this page unmounting.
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
 *   - non-Admin subject: never reaches this body. `UsersPage` wraps it in
 *     `AdminSubjectGate` (admin-acceso-completo-y-shell, D10), keyed on
 *     `claims.is_admin` from `GET /me`, so a member sees the access-denied
 *     notice and `useUsers`/`useAreas` are never called. (This header used to
 *     say `/me` offered no client-side signal; `is_admin` is that signal.)
 *   - 403 (an Admin WITHOUT `crear_editar_desactivar_usuarios`): the gate
 *     decides who enters, the permission what they can do inside, so this
 *     is still relayed by `useUsers` and rendered here as an explicit
 *     "no tenés permisos" message instead of a broken/empty table.
 *   - any other fetch error (network, 500, timeout): a generic retry
 *     message — distinct copy from the 403 case, because "you don't have
 *     access" and "something went wrong, try again" are different states a
 *     user would act on differently.
 *   - `POST /users` and the resend timing out (`ApiTimeoutError`, read by its
 *     structural `timeout` marker through `userActionTimeoutCopy`): a
 *     non-committal copy that says where to look first, NEVER "Intentá de
 *     nuevo" — the server may have created the user or sent the mail anyway
 *     (review RESILIENCE-001). The hooks also refresh `["users"]` on it.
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
 * Spec requirement: design.md §7 S3/S3b (identity-authz-and-areas);
 * `frontend-app-shell §las-pantallas-de-administracion-son-solo-del-admin`.
 */
export default function UsersPage() {
  return (
    <AdminSubjectGate>
      <UsersPageContent />
    </AdminSubjectGate>
  );
}

function UsersPageContent() {
  const { data: users, isLoading, isError, error } = useUsers();
  const areasQuery = useAreas();
  const createUserMutation = useCreateUser();
  const assignSubjectMutation = useAssignUserSubject();
  const setAdminRoleMutation = useSetAdminRole();
  const deleteUserMutation = useDeleteUser();
  const deactivationMutation = useSetUserDeactivation();
  const resendInvitationMutation = useResendInvitation();
  const renameUserMutation = useRenameUser();
  const invitationsEnabled = useInvitationsEnabled();
  const { claims } = useAuth();

  const [subjectFilter, setSubjectFilter] = useState<SubjectFilterValue>("all");
  // Estado (RELIABILITY-002): el buscador matchea por subcadena y "activo" trae
  // también "Inactivo"; este filtro compara el valor exacto.
  const [statusFilter, setStatusFilter] = useState<UserStatusFilterValue>("all");
  // Búsqueda + orden (P-10) en UN objeto, como `/sources`: un solo
  // `handleViewChange` es lo que garantiza volver a la página 1 en TODO cambio.
  const [view, setView] = useState<UsersViewState>(DEFAULT_USERS_VIEW);
  const [page, setPage] = useState(1);
  const [newUserOpen, setNewUserOpen] = useState(false);
  const [pageSize, setPageSize] = useState(10);
  // `null` = cerrado. Guarda el usuario en vez de un boolean separado porque
  // `EditUserModal.user` es obligatorio (lee identidad + sujeto ACTUAL) — no
  // hay forma válida de "abierto sin usuario".
  const [editingUser, setEditingUser] = useState<AssignSubjectTarget | null>(null);

  // Las opciones se DERIVAN de las filas cargadas, y para filtrar es correcto:
  // solo se puede filtrar lo que se cargo. Las opciones ASIGNABLES del alta NO
  // pueden derivarse igual —salen de `GET /areas`—: derivadas de la lista, la
  // primera persona de un Area no seria creable nunca y un Area nueva seria
  // invisible. Las dos derivaciones se ven iguales y solo una es valida.
  const subjectOptions = subjectFilterOptions(users ?? []);
  // Conjunto cerrado, con las etiquetas del `UserStatusPill` (`USER_LABELS`).
  const statusOptions = userStatusFilterOptions(USER_LABELS);

  function handleSubjectFilterChange(value: SubjectFilterValue) {
    setSubjectFilter(value);
    setPage(1);
  }

  function handleStatusFilterChange(value: UserStatusFilterValue) {
    setStatusFilter(value);
    setPage(1);
  }

  function handleViewChange(next: UsersViewState) {
    setView(next);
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
   *
   * Resuelve con el `invitation.status` de la creación (el modal elige su texto
   * de éxito). Un rechazo con `code` conocido —el 422 `email_domain_not_allowed`
   * con sus `allowed_domains`— se relaya TAL CUAL: el modal lo explica por su
   * `code`, y aplanarlo acá a la copia por status perdería los dominios.
   */
  async function handleCreateUser(input: CreateUserFormInput): Promise<InvitationSendStatus | void> {
    try {
      const created = await createUserMutation.mutateAsync({
        first_name: input.first_name,
        last_name: input.last_name,
        email: input.email,
        is_admin: input.is_admin,
        // `toSubjectPayload` es el UNICO traductor del borrador al cable: las
        // cadenas vacias se vuelven `null` y nunca viajan como ids.
        ...toSubjectPayload(input.subject),
      });
      return created?.invitation?.status;
    } catch (err) {
      if (userActionErrorCopy(err, "create") !== null) throw err;
      // Un corte por tiempo no es un rechazo: el usuario pudo crearse igual, así
      // que NUNCA cae en "Intentá de nuevo" (review RESILIENCE-001).
      const timeoutCopy = userActionTimeoutCopy(err, "create");
      if (timeoutCopy !== null) throw new Error(timeoutCopy);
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

  /** `UserTableRow`'s `arrow_forward` handler — opens "Asignar acceso" for that row. */
  function handleEditUser(user: UserRecord) {
    setEditingUser({
      id: user.id,
      display_name: user.display_name,
      email: user.email,
      status: user.status,
      subject: user.subject,
    });
  }

  /**
   * Wraps `useAssignUserSubject`'s mutation so `EditUserModal` never has to
   * know about HTTP status codes — same idiom as `handleCreateUser` above.
   * `subject` (`SubjectPayload`) matches `AssignUserSubjectRequest` field for
   * field (see `useAssignUserSubject.ts`'s own docstring).
   */
  async function handleAssignSubject(userId: string, subject: SubjectPayload) {
    try {
      // No `setEditingUser(null)` here: `EditUserModal` itself calls
      // `onOpenChange(false)` right after this resolves, which the modal
      // below already wires to `setEditingUser(null)`. A single source of
      // truth for "closed" avoids a redundant double-close race.
      await assignSubjectMutation.mutateAsync({ userId, subject });
    } catch (err) {
      const status = (err as { status?: number } | null)?.status;
      if (status === 403) {
        throw new Error("No tenés permisos para asignar Área y Nivel.");
      }
      if (status === 404) {
        throw new Error("Este usuario ya no existe. Actualizá la lista.");
      }
      throw new Error("No se pudo asignar el acceso. Intentá de nuevo.");
    }
  }

  /**
   * Wraps `useSetAdminRole`'s mutation — same idiom as `handleAssignSubject`.
   * Maps by STATUS only: the backend sanitizes every problem `detail` to a
   * generic string (409 → "Conflict."), so its text never reaches the user.
   */
  async function handleSetAdminRole(userId: string, isAdmin: boolean) {
    try {
      await setAdminRoleMutation.mutateAsync({ userId, isAdmin });
    } catch (err) {
      const status = (err as { status?: number } | null)?.status;
      if (status === 409) {
        throw new Error(
          "No se puede quitar el rol: es el último administrador activo de la organización."
        );
      }
      if (status === 403) {
        throw new Error("No tenés permisos para cambiar el tipo de usuario.");
      }
      if (status === 404) {
        throw new Error("Este usuario ya no existe. Actualizá la lista.");
      }
      throw new Error("No se pudo cambiar el tipo de usuario. Intentá de nuevo.");
    }
  }

  /**
   * Las tres acciones de ciclo de vida (usuarios-invitacion-y-borrado, D9). Un
   * rechazo con `code` conocido se relaya TAL CUAL: `EditUserModal` elige la
   * copia por `problem.code`. Sin `code` conocido, el mismo criterio por status
   * que `handleAssignSubject`. Tras eliminar, el modal llama
   * `onOpenChange(false)` → `editingUser = null`: nada vuelve a pedir el id
   * borrado, y `useDeleteUser` refresca la LISTA.
   */
  function relayLifecycleError(err: unknown, fallback: string): never {
    if (userActionErrorCopy(err, "action") !== null) throw err;
    const status = (err as { status?: number } | null)?.status;
    if (status === 403) {
      throw new Error("No tenés permisos para gestionar usuarios.");
    }
    if (status === 404) {
      throw new Error("Este usuario ya no existe. Actualizá la lista.");
    }
    throw new Error(fallback);
  }

  async function handleDeleteUser(userId: string) {
    try {
      await deleteUserMutation.mutateAsync({ userId });
    } catch (err) {
      relayLifecycleError(err, "No se pudo eliminar el usuario. Intentá de nuevo.");
    }
  }

  async function handleSetDeactivation(userId: string, deactivated: boolean) {
    try {
      await deactivationMutation.mutateAsync({ userId, deactivated });
    } catch (err) {
      relayLifecycleError(
        err,
        deactivated
          ? "No se pudo desactivar al usuario. Intentá de nuevo."
          : "No se pudo reactivar al usuario. Intentá de nuevo."
      );
    }
  }

  /**
   * El renombre (edit-user-display-name). Ninguna respuesta de la ruta lleva
   * `code`, así que el mapeo es por status, con el mismo criterio que
   * `handleAssignSubject`. El modal muestra el mensaje dentro de su sección
   * "Nombre" y sigue abierto.
   */
  async function handleRenameUser(userId: string, displayName: string) {
    try {
      await renameUserMutation.mutateAsync({ userId, displayName });
    } catch (err) {
      const status = (err as { status?: number } | null)?.status;
      if (status === 403) {
        throw new Error("No tenés permisos para gestionar usuarios.");
      }
      if (status === 404) {
        throw new Error("Este usuario ya no existe. Actualizá la lista.");
      }
      if (status === 422) {
        throw new Error("El nombre no es válido: tiene que tener entre 1 y 200 caracteres.");
      }
      throw new Error("No se pudo guardar el nombre. Intentá de nuevo.");
    }
  }

  async function handleResendInvitation(userId: string): Promise<ResendOutcome> {
    try {
      const response = await resendInvitationMutation.mutateAsync({ userId });
      return response.status;
    } catch (err) {
      // El mail pudo salir aunque la respuesta no llegó (review RESILIENCE-001).
      const timeoutCopy = userActionTimeoutCopy(err, "resend");
      if (timeoutCopy !== null) throw new Error(timeoutCopy);
      relayLifecycleError(err, "No se pudo reenviar la invitación. Intentá de nuevo.");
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
    <main className="flex min-h-full flex-col gap-6 py-8">
      <div>
        <h1 className="text-2xl font-medium text-foreground">Usuarios</h1>
        <p className="text-base text-foreground">
          Visualiza y administra a los usuarios del backoffice
        </p>
      </div>

      <UsersFilterBar
        searchValue={view.search}
        onSearchChange={(search) => handleViewChange({ ...view, search })}
        subjectFilter={subjectFilter}
        subjectOptions={subjectOptions}
        onSubjectFilterChange={handleSubjectFilterChange}
        statusFilter={statusFilter}
        statusOptions={statusOptions}
        onStatusFilterChange={handleStatusFilterChange}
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
          statusFilter={statusFilter}
          view={view}
          onViewChange={handleViewChange}
          page={page}
          pageSize={pageSize}
          onPageChange={setPage}
          onPageSizeChange={handlePageSizeChange}
          onEditUser={handleEditUser}
        />
      )}

      <NewUserModal
        open={newUserOpen}
        onOpenChange={setNewUserOpen}
        areas={areasQuery.data ?? []}
        areasNotice={areasNotice}
        onCreateUser={handleCreateUser}
      />

      {editingUser && (
        <EditUserModal
          open
          onOpenChange={(open) => {
            if (!open) setEditingUser(null);
          }}
          user={editingUser}
          areas={areasQuery.data ?? []}
          areasNotice={areasNotice}
          onAssignSubject={handleAssignSubject}
          onSetAdminRole={handleSetAdminRole}
          onDeleteUser={handleDeleteUser}
          onSetDeactivation={handleSetDeactivation}
          onResendInvitation={handleResendInvitation}
          onRenameUser={handleRenameUser}
          invitationsEnabled={invitationsEnabled}
          isSelf={claims?.sub === editingUser.id}
        />
      )}
    </main>
  );
}
