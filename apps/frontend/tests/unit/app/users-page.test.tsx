/**
 * users-page.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.1 ("usuarios - page", frame 943:23503,
 * openspec/metrics/figma-migration-ledger.json batch D). REAL wiring landed
 * in identity-authz-and-areas, task 5.9: `useUsers()` (GET /users) replaces
 * `useMockUsers()`, and `useCreateUser()` (POST /users) replaces the mock
 * `onCreateUser` default.
 *
 * Mirrors `sources-page.test.tsx`'s hook-mocking shape: this is a composition
 * test over real data-fetching hooks, not over fixed in-memory mock data —
 * each piece's own variant matrix stays covered by its own unit test
 * (UsersTable/UsersFilterBar/UsersTableSection/UserStatusPill/NewUserModal).
 *
 * Non-happy paths this page owns (task 5.9's brief): a non-admin caller gets
 * 403 from `GET /users` (no client-side pre-check exists — `GET /me` does not
 * expose an org-scoped role) and must see a message, not a broken table or a
 * silent empty list.
 *
 * admin-acceso-completo-y-shell (D10): the page is now wrapped in `AdminSubjectGate`,
 * so EVERY test here renders as the Admin subject — with member claims they would
 * measure the gate, not the page (`frontend-app-shell
 * §las-pantallas-de-administracion-son-solo-del-admin`). The 403 test keeps its
 * meaning: an Admin WITHOUT `crear_editar_desactivar_usuarios` still takes the
 * backend's 403 and sees the page's own notice.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";

vi.mock("@/lib/api/useUsers", () => ({ useUsers: vi.fn(), useInvitationsEnabled: vi.fn() }));
vi.mock("@/lib/api/useCreateUser", () => ({ useCreateUser: vi.fn() }));
vi.mock("@/lib/api/useAreas", () => ({ useAreas: vi.fn() }));
vi.mock("@/lib/api/useAssignUserSubject", () => ({ useAssignUserSubject: vi.fn() }));
vi.mock("@/lib/api/useSetAdminRole", () => ({ useSetAdminRole: vi.fn() }));
vi.mock("@/lib/api/useDeleteUser", () => ({ useDeleteUser: vi.fn() }));
vi.mock("@/lib/api/useSetUserDeactivation", () => ({ useSetUserDeactivation: vi.fn() }));
vi.mock("@/lib/api/useResendInvitation", () => ({ useResendInvitation: vi.fn() }));
vi.mock("@/lib/api/useRenameUser", () => ({ useRenameUser: vi.fn() }));
// Sólo `apiClient`: el test de eliminación corre el hook REAL contra él.
vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/client")>()),
  apiClient: vi.fn(),
}));

import UsersPage from "@/app/(app)/users/page";
import { useUsers, useInvitationsEnabled } from "@/lib/api/useUsers";
import { useCreateUser } from "@/lib/api/useCreateUser";
import { useAreas } from "@/lib/api/useAreas";
import { useAssignUserSubject } from "@/lib/api/useAssignUserSubject";
import { useSetAdminRole } from "@/lib/api/useSetAdminRole";
import { useDeleteUser } from "@/lib/api/useDeleteUser";
import { useSetUserDeactivation } from "@/lib/api/useSetUserDeactivation";
import { useResendInvitation } from "@/lib/api/useResendInvitation";
import { useRenameUser } from "@/lib/api/useRenameUser";
import { apiClient } from "@/lib/api/client";
import { authStore } from "@/stores/authStore";
import type { Area, Claims, UserSubject } from "@/types/api";
import type { UserRecord } from "@/types/users";

const EMPTY_SUBJECT: UserSubject = {
  is_admin: false,
  area_id: null,
  area_name: null,
  subarea_id: null,
  subarea_name: null,
  level_id: null,
  level_number: null,
  level_alias: null,
};

const ADMIN_SUBJECT: UserSubject = { ...EMPTY_SUBJECT, is_admin: true };

function memberSubject(areaId: string, areaName: string): UserSubject {
  return {
    ...EMPTY_SUBJECT,
    area_id: areaId,
    area_name: areaName,
    level_id: `${areaId}-level-2`,
    level_number: 2,
  };
}

const mockUseUsers = vi.mocked(useUsers);
const mockUseCreateUser = vi.mocked(useCreateUser);
const mockUseAreas = vi.mocked(useAreas);
const mockUseAssignUserSubject = vi.mocked(useAssignUserSubject);
const mockUseSetAdminRole = vi.mocked(useSetAdminRole);
const mockUseInvitationsEnabled = vi.mocked(useInvitationsEnabled);
const mockUseDeleteUser = vi.mocked(useDeleteUser);
const mockUseSetUserDeactivation = vi.mocked(useSetUserDeactivation);
const mockUseResendInvitation = vi.mocked(useResendInvitation);
const mockUseRenameUser = vi.mocked(useRenameUser);

/** El catalogo REAL de `GET /areas` — nunca derivado de la lista de usuarios. */
const AREAS: Area[] = [
  {
    id: "a-tech",
    name: "Tecnología",
    levels: [
      { id: "l-tech-1", level_number: 1, alias: null },
      { id: "l-tech-2", level_number: 2, alias: "Jefatura" },
    ],
    subareas: [],
    folders_linked_count: 0,
  },
];

function buildUsers(): UserRecord[] {
  return [
    {
      id: "user-1",
      display_name: "Sofía Ramírez",
      email: "sofia.ramirez@tekiio.com",
      subject: ADMIN_SUBJECT,
      status: "active",
      invitation: null,
    },
    {
      id: "user-2",
      display_name: "Martín Gómez",
      email: "martin.gomez@tekiio.com",
      subject: memberSubject("a-tech", "Tecnología"),
      status: "active",
      invitation: null,
    },
    {
      id: "user-3",
      display_name: "Lucía Fernández",
      email: "lucia.fernandez@tekiio.com",
      subject: memberSubject("a-mkt", "Marketing"),
      status: "inactive",
      invitation: null,
    },
    {
      // Sin sujeto: el estado NORMAL de un alta self-service, y el que la
      // pantalla dibujaba en blanco antes de PR3b.
      id: "user-4",
      display_name: "Camila Sosa",
      email: "camila.sosa@tekiio.com",
      subject: EMPTY_SUBJECT,
      status: "pending",
      invitation: { last_sent_at: null, sends_last_24h: 0, last_error: null },
    },
  ];
}

function setupMocks(overrides?: {
  users?: UserRecord[];
  isLoading?: boolean;
  isError?: boolean;
  errorStatus?: number;
  createUserMutate?: ReturnType<typeof vi.fn>;
  areas?: Area[];
  areasErrorStatus?: number;
  assignSubjectMutate?: ReturnType<typeof vi.fn>;
  setAdminRoleMutate?: ReturnType<typeof vi.fn>;
  invitationsEnabled?: boolean;
  deleteUserMutate?: ReturnType<typeof vi.fn>;
  deactivationMutate?: ReturnType<typeof vi.fn>;
  resendMutate?: ReturnType<typeof vi.fn>;
  renameMutate?: ReturnType<typeof vi.fn>;
}) {
  mockUseUsers.mockReturnValue({
    data: overrides?.isError ? undefined : overrides?.users ?? buildUsers(),
    isLoading: overrides?.isLoading ?? false,
    isError: overrides?.isError ?? false,
    error: overrides?.isError ? { status: overrides.errorStatus ?? 500 } : null,
  } as unknown as ReturnType<typeof useUsers>);

  mockUseCreateUser.mockReturnValue({
    mutateAsync: overrides?.createUserMutate ?? vi.fn().mockResolvedValue(undefined),
    isPending: false,
  } as unknown as ReturnType<typeof useCreateUser>);

  const areasFailed = overrides?.areasErrorStatus !== undefined;
  mockUseAreas.mockReturnValue({
    data: areasFailed ? undefined : overrides?.areas ?? AREAS,
    isLoading: false,
    isError: areasFailed,
    error: areasFailed ? { status: overrides?.areasErrorStatus } : null,
  } as unknown as ReturnType<typeof useAreas>);

  mockUseAssignUserSubject.mockReturnValue({
    mutateAsync: overrides?.assignSubjectMutate ?? vi.fn().mockResolvedValue(undefined),
    isPending: false,
  } as unknown as ReturnType<typeof useAssignUserSubject>);

  mockUseSetAdminRole.mockReturnValue({
    mutateAsync: overrides?.setAdminRoleMutate ?? vi.fn().mockResolvedValue(undefined),
    isPending: false,
  } as unknown as ReturnType<typeof useSetAdminRole>);

  mockUseInvitationsEnabled.mockReturnValue(overrides?.invitationsEnabled ?? false);

  mockUseDeleteUser.mockReturnValue({
    mutateAsync: overrides?.deleteUserMutate ?? vi.fn().mockResolvedValue(undefined),
    isPending: false,
  } as unknown as ReturnType<typeof useDeleteUser>);

  mockUseSetUserDeactivation.mockReturnValue({
    mutateAsync: overrides?.deactivationMutate ?? vi.fn().mockResolvedValue(undefined),
    isPending: false,
  } as unknown as ReturnType<typeof useSetUserDeactivation>);

  mockUseResendInvitation.mockReturnValue({
    mutateAsync: overrides?.resendMutate ?? vi.fn().mockResolvedValue({ status: "sent", error: null }),
    isPending: false,
  } as unknown as ReturnType<typeof useResendInvitation>);

  mockUseRenameUser.mockReturnValue({
    mutateAsync: overrides?.renameMutate ?? vi.fn().mockResolvedValue(undefined),
    isPending: false,
  } as unknown as ReturnType<typeof useRenameUser>);
}

const BASE_CLAIMS: Claims = { sub: "u-1", org_id: "org-1", jti: "jti-1", exp: 9999999999 };

function signInAs(claims: Claims) {
  authStore.setState({ accessToken: "tok", status: "authed", claims });
}

beforeEach(() => {
  vi.clearAllMocks();
  setupMocks();
  signInAs({
    ...BASE_CLAIMS,
    is_admin: true,
    admin_permissions: ["crear_editar_desactivar_usuarios", "asignar_area_subarea_nivel"],
  });
});

describe("UsersPage — only the Admin subject enters", () => {
  it("test_users_page_denies_a_member_without_requesting_users", () => {
    signInAs({
      ...BASE_CLAIMS,
      is_admin: false,
      platform_permissions: [
        "crear_proyectos",
        "compartir_conversaciones",
        "gestionar_fuentes_propias",
        "marcar_no_relevante",
        "ver_consumo",
      ],
    });
    render(<UsersPage />);

    expect(screen.getByRole("alert")).toHaveTextContent(/No tenés permisos para ver esta sección/);
    expect(screen.queryByRole("heading", { name: "Usuarios" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nuevo usuario" })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader")).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    // Today the page fired `useUsers` and `useAreas` and only THEN showed the notice.
    expect(mockUseUsers).not.toHaveBeenCalled();
    expect(mockUseAreas).not.toHaveBeenCalled();
    expect(mockUseCreateUser).not.toHaveBeenCalled();
    expect(mockUseAssignUserSubject).not.toHaveBeenCalled();
    expect(mockUseSetAdminRole).not.toHaveBeenCalled();
  });
});

describe("UsersPage — composition", () => {
  it("test_users_page_renders_the_title_and_subtitle", () => {
    render(<UsersPage />);
    expect(screen.getByRole("heading", { name: "Usuarios" })).toBeInTheDocument();
  });

  it("test_users_page_renders_the_filter_bar_and_an_enabled_nuevo_usuario_button", async () => {
    render(<UsersPage />);

    expect(screen.getByLabelText("Acceso")).toBeInTheDocument();
    // El enum se retiro: un filtro "Rol" sobre `UserRecord.role` devolvia cero
    // filas en cada una de sus cinco opciones.
    expect(screen.queryByLabelText("Rol")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Responsable")).not.toBeInTheDocument();

    const button = screen.getByRole("button", { name: "Nuevo usuario" });
    expect(button).toBeEnabled();

    await userEvent.click(button);

    expect(screen.getByRole("heading", { name: "Nuevo usuario" })).toBeInTheDocument();
  });

  it("test_users_page_renders_every_fetched_user_on_the_default_single_page", () => {
    const users = buildUsers();
    setupMocks({ users });
    render(<UsersPage />);

    expect(screen.getAllByTestId("user-table-row")).toHaveLength(users.length);
    for (const user of users) {
      expect(screen.getByText(user.display_name)).toBeInTheDocument();
    }
  });

  it("test_users_page_filtering_by_subject_narrows_the_table", async () => {
    const user = userEvent.setup();
    const users = buildUsers();
    setupMocks({ users });
    render(<UsersPage />);

    await user.selectOptions(screen.getByLabelText("Acceso"), "area:a-tech");

    const expectedCount = users.filter((u) => u.subject.area_id === "a-tech").length;
    expect(screen.getAllByTestId("user-table-row")).toHaveLength(expectedCount);
  });

  it("test_users_page_offers_only_the_options_the_loaded_rows_support", async () => {
    // Las opciones se DERIVAN de las filas cargadas. Ofrecer un Área que
    // ninguna fila tiene sería un filtro que no puede devolver nada, y se
    // leería como "no hay nadie ahí" en vez de "eso no cargó".
    setupMocks({ users: buildUsers() });
    render(<UsersPage />);

    const options = Array.from(
      screen.getByLabelText("Acceso").querySelectorAll("option")
    ).map((o) => o.textContent);
    expect(options).toEqual([
      "Todos",
      "Administrador",
      "Sin asignar",
      "Marketing",
      "Tecnología",
    ]);
  });

  it("test_users_page_filtering_by_sin_asignar_lists_the_users_without_access", async () => {
    const user = userEvent.setup();
    setupMocks({ users: buildUsers() });
    render(<UsersPage />);

    await user.selectOptions(screen.getByLabelText("Acceso"), "unassigned");

    const rows = screen.getAllByTestId("user-table-row");
    expect(rows).toHaveLength(1);
    expect(rows[0]).toHaveAttribute("data-user-id", "user-4");
  });

  it("test_users_page_never_renders_an_empty_access_cell: el defecto exacto de PR2b", () => {
    // La fila `user-4` no tiene sujeto. Antes de PR3b su celda de "Rol" era
    // `ROLE_LABELS[undefined]`, o sea vacía, y nadie podía saber que a esa
    // persona le faltaba acceso.
    setupMocks({ users: buildUsers() });
    render(<UsersPage />);

    const cells = screen.getAllByTestId("user-table-row-subject");
    expect(cells).toHaveLength(4);
    for (const cell of cells) {
      expect(cell.textContent?.trim()).not.toBe("");
      expect(cell.textContent).not.toContain("undefined");
    }
  });

  it("test_users_page_renders_every_status_variant_present_in_the_fetched_data", () => {
    render(<UsersPage />);
    expect(screen.getAllByTestId("user-status-pill-active").length).toBeGreaterThan(0);
    expect(screen.getAllByTestId("user-status-pill-inactive").length).toBeGreaterThan(0);
    expect(screen.getAllByTestId("user-status-pill-pending").length).toBeGreaterThan(0);
  });
});

describe("UsersPage — loading state", () => {
  it("test_users_page_renders_a_loading_indicator_and_not_the_table_while_fetching", () => {
    setupMocks({ isLoading: true });
    render(<UsersPage />);

    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.queryByTestId("user-table-row")).not.toBeInTheDocument();
  });
});

describe("UsersPage — 403 (non-admin) renders a permission message, not a broken table", () => {
  it("test_users_page_403_renders_a_forbidden_message_and_no_table", () => {
    // The Admin subject WITHOUT `crear_editar_desactivar_usuarios`: the gate lets it
    // in, and `GET /users` (`require_org`) answers 403. With member claims this test
    // would measure the gate instead of the 403 handling.
    signInAs({ ...BASE_CLAIMS, is_admin: true, admin_permissions: ["configurar_roles_y_permisos"] });
    setupMocks({ isError: true, errorStatus: 403 });
    render(<UsersPage />);

    expect(screen.getByText(/no tenés permisos/i)).toBeInTheDocument();
    expect(screen.queryByTestId("user-table-row")).not.toBeInTheDocument();
    expect(screen.queryByTestId("users-table-empty-row")).not.toBeInTheDocument();
  });
});

describe("UsersPage — other fetch errors render a generic retry message", () => {
  it("test_users_page_non_403_error_renders_a_generic_message", () => {
    setupMocks({ isError: true, errorStatus: 500 });
    render(<UsersPage />);

    expect(screen.getByText(/no pudimos cargar los usuarios/i)).toBeInTheDocument();
  });
});

describe("UsersPage — Nuevo usuario wired to POST /users", () => {
  async function openAndFill(user: ReturnType<typeof userEvent.setup>) {
    await user.click(screen.getByRole("button", { name: "Nuevo usuario" }));
    await user.type(screen.getByLabelText("Nombre"), "Nuevo");
    await user.type(screen.getByLabelText("Apellido"), "Usuario");
    await user.type(screen.getByLabelText("Email"), "nuevo@tekiio.com");
  }

  it("test_users_page_new_user_modal_submit_calls_use_create_user_mutate_async", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    setupMocks({ createUserMutate: mutateAsync });
    render(<UsersPage />);

    await openAndFill(user);
    await user.selectOptions(screen.getByLabelText("Área"), "a-tech");
    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-2");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    // El cuerpo del CABLE, no el borrador del formulario: `toSubjectPayload` es
    // el único traductor, y la Sub-área no elegida viaja como `null` —nunca
    // como `""`, que sería un id inexistente y un 422—.
    expect(mutateAsync).toHaveBeenCalledWith({
      first_name: "Nuevo",
      last_name: "Usuario",
      email: "nuevo@tekiio.com",
      is_admin: false,
      area_id: "a-tech",
      subarea_id: null,
      level_id: "l-tech-2",
    });
  });

  it("test_users_page_new_user_modal_creates_an_administrator_without_any_subject", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    setupMocks({ createUserMutate: mutateAsync });
    render(<UsersPage />);

    await openAndFill(user);
    await user.click(screen.getByRole("checkbox", { name: /administrador/i }));
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    expect(mutateAsync).toHaveBeenCalledWith({
      first_name: "Nuevo",
      last_name: "Usuario",
      email: "nuevo@tekiio.com",
      is_admin: true,
      area_id: null,
      subarea_id: null,
      level_id: null,
    });
  });

  it("test_users_page_new_user_modal_creates_a_user_without_a_subject", async () => {
    // Crear sin sujeto es VÁLIDO: deja a la persona en el mismo estado que un
    // auto-aprovisionado, y `PATCH /users/{id}` es la vía de asignación.
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    setupMocks({ createUserMutate: mutateAsync });
    render(<UsersPage />);

    await openAndFill(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    expect(mutateAsync).toHaveBeenCalledWith({
      first_name: "Nuevo",
      last_name: "Usuario",
      email: "nuevo@tekiio.com",
      is_admin: false,
      area_id: null,
      subarea_id: null,
      level_id: null,
    });
  });

  it("test_users_page_new_user_modal_maps_a_409_to_a_duplicate_email_message", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockRejectedValue({ status: 409 });
    setupMocks({ createUserMutate: mutateAsync });
    render(<UsersPage />);

    await openAndFill(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    expect(await screen.findByRole("alert")).toHaveTextContent(/ya existe un usuario/i);
  });

  it("test_users_page_new_user_modal_maps_a_403_to_a_permission_message", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockRejectedValue({ status: 403 });
    setupMocks({ createUserMutate: mutateAsync });
    render(<UsersPage />);

    await openAndFill(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    expect(await screen.findByRole("alert")).toHaveTextContent(/no tenés permisos/i);
  });

  it("test_users_page_new_user_modal_shows_the_invitation_status_the_creation_reports", async () => {
    // usuarios-invitacion-y-borrado (5.3): la página pasa al modal el
    // `invitation.status` de la respuesta de `POST /users`.
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockResolvedValue({
      id: "u-new",
      email: "nuevo@tekiio.com",
      display_name: "Nuevo Usuario",
      status: "pending",
      subject: EMPTY_SUBJECT,
      invitation: { status: "sent" },
    });
    setupMocks({ createUserMutate: mutateAsync });
    render(<UsersPage />);

    await openAndFill(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    expect(await screen.findByTestId("new-user-modal-success")).toHaveTextContent(
      "Usuario creado. Le enviamos una invitación a nuevo@tekiio.com."
    );
  });

  it("test_users_page_new_user_modal_relays_the_domain_rejection_by_its_code", async () => {
    // Un 422 con `code` conocido NO se aplana a la copia genérica por status:
    // la página lo relaya y el modal lo explica con los dominios del backend.
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockRejectedValue({
      status: 422,
      problem: { status: 422, code: "email_domain_not_allowed", allowed_domains: ["tekiio.com"] },
    });
    setupMocks({ createUserMutate: mutateAsync });
    render(<UsersPage />);

    await openAndFill(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Solo se pueden dar de alta mails de tekiio.com."
    );
  });

  it("test_users_page_new_user_modal_timeout_says_the_user_may_exist_and_never_invites_a_retry", async () => {
    // Review RESILIENCE-001: un corte por tiempo NO dice que el usuario no se
    // creó. "Intentá de nuevo" invitaría a un segundo alta del mismo email.
    const user = userEvent.setup();
    const mutateAsync = vi
      .fn()
      .mockRejectedValue({ name: "ApiTimeoutError", timeout: true, timeoutMs: 20_000 });
    setupMocks({ createUserMutate: mutateAsync });
    render(<UsersPage />);

    await openAndFill(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(
      "La creación tardó demasiado. Puede que el usuario se haya creado igual: revisá la lista antes de volver a intentarlo."
    );
    expect(alert).not.toHaveTextContent(/intentá de nuevo/i);
  });
});

describe("UsersPage — el catálogo de Áreas puede no estar disponible", () => {
  it("test_users_page_says_why_the_member_fields_are_missing_on_a_403_from_areas", async () => {
    // `GET /areas` se gatea con `asignar_area_subarea_nivel` y el alta con
    // `crear_editar_desactivar_usuarios`: son claves DISTINTAS, así que este
    // 403 es un caso REAL. Tres selectores vacíos afirmarían que la
    // organización no tiene Áreas.
    const user = userEvent.setup();
    setupMocks({ areasErrorStatus: 403 });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Nuevo usuario" }));

    expect(screen.queryByLabelText("Área")).not.toBeInTheDocument();
    expect(screen.getByText(/no tenés permiso para asignar/i)).toBeInTheDocument();
  });

  it("test_users_page_distinguishes_a_failed_areas_fetch_from_a_missing_permission", async () => {
    // Dos estados distintos que un usuario resolvería distinto: "no tenés
    // permiso" no se arregla reintentando.
    const user = userEvent.setup();
    setupMocks({ areasErrorStatus: 500 });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Nuevo usuario" }));

    expect(screen.getByText(/no pudimos cargar las áreas/i)).toBeInTheDocument();
  });

  it("test_users_page_can_still_create_an_administrator_without_the_catalog", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    setupMocks({ areasErrorStatus: 403, createUserMutate: mutateAsync });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Nuevo usuario" }));
    await user.type(screen.getByLabelText("Nombre"), "Otro");
    await user.type(screen.getByLabelText("Apellido"), "Admin");
    await user.type(screen.getByLabelText("Email"), "otro.admin@tekiio.com");
    await user.click(screen.getByRole("checkbox", { name: /administrador/i }));
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    expect(mutateAsync).toHaveBeenCalledWith({
      first_name: "Otro",
      last_name: "Admin",
      email: "otro.admin@tekiio.com",
      is_admin: true,
      area_id: null,
      subarea_id: null,
      level_id: null,
    });
  });
});

describe("UsersPage — Asignar acceso wired to PATCH /users/{id} (PR3b unidad 5)", () => {
  it("test_users_page_arrow_forward_opens_asignar_acceso_for_that_row", async () => {
    const user = userEvent.setup();
    setupMocks({ users: buildUsers() });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Asignar acceso a Martín Gómez" }));

    const heading = screen.getByRole("heading", { name: "Asignar acceso" });
    expect(heading).toBeInTheDocument();
    // Scoped to the dialog: "Martín Gómez" also renders in the table row behind it.
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("martin.gomez@tekiio.com")).toBeInTheDocument();
  });

  it("test_users_page_edit_user_modal_submit_calls_use_assign_user_subject_mutate_async", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    setupMocks({ users: buildUsers(), assignSubjectMutate: mutateAsync });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Asignar acceso a Martín Gómez" }));
    await user.selectOptions(screen.getByLabelText("Área"), "a-tech");
    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));

    expect(mutateAsync).toHaveBeenCalledWith({
      userId: "user-2",
      subject: { area_id: "a-tech", subarea_id: null, level_id: "l-tech-1" },
    });
  });

  it("test_users_page_edit_user_modal_maps_a_403_to_a_permission_message", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockRejectedValue({ status: 403 });
    setupMocks({ users: buildUsers(), assignSubjectMutate: mutateAsync });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Asignar acceso a Martín Gómez" }));
    await user.selectOptions(screen.getByLabelText("Área"), "a-tech");
    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));

    expect(await screen.findByRole("alert")).toHaveTextContent(/no tenés permisos/i);
  });

  it("test_users_page_edit_user_modal_closes_on_cancelar_without_calling_mutate", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn();
    setupMocks({ users: buildUsers(), assignSubjectMutate: mutateAsync });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Asignar acceso a Martín Gómez" }));
    await user.click(screen.getByRole("button", { name: "Cancelar" }));

    expect(screen.queryByRole("heading", { name: "Asignar acceso" })).not.toBeInTheDocument();
    expect(mutateAsync).not.toHaveBeenCalled();
  });
});

describe("UsersPage — ciclo de vida e invitación (usuarios-invitacion-y-borrado)", () => {
  it("test_users_page_delete_closes_the_modal_without_refetching_the_deleted_id", async () => {
    // El hook REAL contra `apiClient`: lo que se verifica es el cable, no un mock
    // del hook. Tras el 204 el modal se cierra, `["users"]` se invalida (refetch
    // de la LISTA) y ninguna petición nombra el id borrado.
    const actual = await vi.importActual<typeof import("@/lib/api/useDeleteUser")>(
      "@/lib/api/useDeleteUser"
    );
    mockUseDeleteUser.mockImplementation(actual.useDeleteUser);
    vi.mocked(apiClient).mockResolvedValue(undefined);
    const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
    const invalidate = vi.spyOn(client, "invalidateQueries");
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={client}>
        <UsersPage />
      </QueryClientProvider>
    );

    await user.click(screen.getByRole("button", { name: "Asignar acceso a Camila Sosa" }));
    await user.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Eliminar usuario" })
    );
    await user.click(screen.getByRole("button", { name: "Confirmar" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(apiClient).toHaveBeenCalledTimes(1);
    expect(apiClient).toHaveBeenCalledWith("/users/user-4", { method: "DELETE" });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["users"] });
    // Ninguna otra acción tocó el id borrado.
    expect(mockUseAssignUserSubject.mock.results[0]?.value.mutateAsync).not.toHaveBeenCalled();
    expect(mockUseSetAdminRole.mock.results[0]?.value.mutateAsync).not.toHaveBeenCalled();
    expect(mockUseSetUserDeactivation.mock.results[0]?.value.mutateAsync).not.toHaveBeenCalled();
    expect(mockUseResendInvitation.mock.results[0]?.value.mutateAsync).not.toHaveBeenCalled();
  });

  it("test_users_page_wires_deactivation_through_use_set_user_deactivation", async () => {
    const user = userEvent.setup();
    const deactivationMutate = vi.fn().mockResolvedValue(undefined);
    setupMocks({ deactivationMutate });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Asignar acceso a Martín Gómez" }));
    await user.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Desactivar usuario" })
    );
    await user.click(screen.getByRole("button", { name: "Confirmar" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(deactivationMutate).toHaveBeenCalledTimes(1);
    expect(deactivationMutate).toHaveBeenCalledWith({ userId: "user-2", deactivated: true });
  });

  it("test_users_page_offers_resend_only_with_invitations_enabled_and_shows_its_result", async () => {
    // Apagado (el estado embarcado): el modal del `pending` no ofrece reenviar.
    const user = userEvent.setup();
    const first = render(<UsersPage />);
    await user.click(screen.getByRole("button", { name: "Asignar acceso a Camila Sosa" }));
    expect(
      within(screen.getByRole("dialog")).queryByRole("button", { name: "Reenviar invitación" })
    ).not.toBeInTheDocument();
    first.unmount();

    // Encendido: reenviar llama al hook y muestra el `status` de la respuesta.
    const resendMutate = vi.fn().mockResolvedValue({ status: "failed", error: "throttled" });
    setupMocks({ invitationsEnabled: true, resendMutate });
    render(<UsersPage />);
    await user.click(screen.getByRole("button", { name: "Asignar acceso a Camila Sosa" }));
    await user.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Reenviar invitación" })
    );

    expect(await screen.findByText("No pudimos enviar la invitación.")).toBeInTheDocument();
    expect(resendMutate).toHaveBeenCalledWith({ userId: "user-4" });
  });

  it("test_users_page_resend_timeout_says_the_invitation_may_have_left_and_never_invites_a_retry", async () => {
    // Review RESILIENCE-001: el mail pudo haber salido aunque la respuesta no llegó.
    const user = userEvent.setup();
    const resendMutate = vi
      .fn()
      .mockRejectedValue({ name: "ApiTimeoutError", timeout: true, timeoutMs: 20_000 });
    setupMocks({ invitationsEnabled: true, resendMutate });
    render(<UsersPage />);
    await user.click(screen.getByRole("button", { name: "Asignar acceso a Camila Sosa" }));
    await user.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Reenviar invitación" })
    );

    const copy = await screen.findByText(
      "El reenvío tardó demasiado. Puede que la invitación se haya enviado igual: revisá el detalle del usuario antes de reintentar."
    );
    expect(copy).toBeInTheDocument();
    expect(within(screen.getByRole("dialog")).queryByText(/intentá de nuevo/i)).toBeNull();
  });
});

describe("UsersPage — Tipo de usuario wired to PUT /users/{id}/admin", () => {
  async function openAndConfirmRemoveAdminOnSofia(user: ReturnType<typeof userEvent.setup>) {
    await user.click(screen.getByRole("button", { name: "Asignar acceso a Sofía Ramírez" }));
    await user.click(screen.getByRole("button", { name: "Quitar rol de administrador" }));
    await user.click(screen.getByTestId("edit-user-modal-role-confirm-btn"));
  }

  it("test_users_page_maps_409_on_admin_role_to_the_last_admin_message", async () => {
    // El `detail` del backend es genérico ("Conflict."): el mensaje sale del
    // STATUS, nunca del texto de la respuesta.
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockRejectedValue({ status: 409, detail: "Conflict." });
    setupMocks({ users: buildUsers(), setAdminRoleMutate: mutateAsync });
    render(<UsersPage />);

    await openAndConfirmRemoveAdminOnSofia(user);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "No se puede quitar el rol: es el último administrador activo de la organización."
    );
    expect(mutateAsync).toHaveBeenCalledWith({ userId: "user-1", isAdmin: false });
    // El modal sigue abierto.
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it.each([
    [403, /no tenés permisos para cambiar el tipo de usuario/i],
    [404, /este usuario ya no existe/i],
    [500, /no se pudo cambiar el tipo de usuario/i],
  ])(
    "test_users_page_maps_%i_on_admin_role_to_its_own_message",
    async (status, message) => {
      const user = userEvent.setup();
      const mutateAsync = vi.fn().mockRejectedValue({ status });
      setupMocks({ users: buildUsers(), setAdminRoleMutate: mutateAsync });
      render(<UsersPage />);

      await openAndConfirmRemoveAdminOnSofia(user);

      const alert = await screen.findByRole("alert");
      expect(alert).toHaveTextContent(message);
      expect(alert).not.toHaveTextContent(/último administrador activo/);
    }
  );

  it("test_users_page_promotes_a_member_through_use_set_admin_role", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    setupMocks({ users: buildUsers(), setAdminRoleMutate: mutateAsync });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Asignar acceso a Martín Gómez" }));
    await user.click(screen.getByRole("button", { name: "Convertir en administrador" }));
    await user.click(screen.getByTestId("edit-user-modal-role-confirm-btn"));

    expect(mutateAsync).toHaveBeenCalledWith({ userId: "user-2", isAdmin: true });
    // Éxito: el modal se cierra.
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_users_page_marks_the_signed_in_admin_row_as_self_from_claims_sub", async () => {
    // `isSelf` sale de `claims.sub`: abrir la fila propia muestra el texto de
    // la autodegradación; abrir la de otro Admin, no.
    const user = userEvent.setup();
    signInAs({ ...BASE_CLAIMS, sub: "user-1", is_admin: true });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Asignar acceso a Sofía Ramírez" }));
    await user.click(screen.getByRole("button", { name: "Quitar rol de administrador" }));

    expect(screen.getByRole("dialog")).toHaveTextContent(/tu sesión/i);
  });

  it("test_users_page_another_admin_row_is_not_self", async () => {
    const user = userEvent.setup();
    // BASE_CLAIMS.sub es "u-1", no "user-1".
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Asignar acceso a Sofía Ramírez" }));
    await user.click(screen.getByRole("button", { name: "Quitar rol de administrador" }));

    expect(screen.getByRole("dialog")).not.toHaveTextContent(/tu sesión/i);
  });
});

describe("UsersPage — buscador general y orden por columna (P-10)", () => {
  const SEARCH = { name: "Buscar en todas las columnas" };
  const rowNames = () =>
    screen.getAllByTestId("user-table-row").map((row) => row.firstChild?.textContent);

  function twelveUsers(): UserRecord[] {
    return Array.from({ length: 12 }, (_, i) => ({
      id: `u-${i + 1}`,
      display_name: i === 11 ? "Lucía Fernández" : `Persona ${i + 1}`,
      email: `persona${i + 1}@tekiio.com`,
      subject: EMPTY_SUBJECT,
      status: "active" as const,
      invitation: null,
    }));
  }

  it("test_users_page_search_filters_rows_and_resets_to_page_1", async () => {
    const user = userEvent.setup();
    setupMocks({ users: twelveUsers() });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: /página siguiente/i }));
    expect(screen.getByText("11 - 12 de 12")).toBeInTheDocument();

    // "lucia" sin acento encuentra "Lucía", que está en la página 2.
    await user.type(screen.getByRole("textbox", SEARCH), "lucia");

    expect(rowNames()).toEqual(["Lucía Fernández"]);
    expect(screen.getByText("1 - 1 de 1")).toBeInTheDocument();
  });

  it("test_users_page_search_resets_to_page_1_even_when_the_page_would_still_exist", async () => {
    // `clampPage` es la red de seguridad, no el mecanismo: con 12 resultados
    // que siguen ocupando dos páginas, solo el reset explícito vuelve a la 1.
    const user = userEvent.setup();
    setupMocks({ users: twelveUsers() });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: /página siguiente/i }));
    await user.type(screen.getByRole("textbox", SEARCH), "tekiio");

    expect(screen.getByText("1 - 10 de 12")).toBeInTheDocument();
  });

  it("test_users_page_search_combines_with_the_subject_filter", async () => {
    const user = userEvent.setup();
    setupMocks({ users: buildUsers() });
    render(<UsersPage />);

    await user.selectOptions(screen.getByLabelText("Acceso"), "area:a-tech");
    // Tecnología + "gomez" deja a Martín; "sofia" (Administradora) no es de
    // Tecnología, así que la combinación no deja a nadie.
    await user.type(screen.getByRole("textbox", SEARCH), "gomez");
    expect(rowNames()).toEqual(["Martín Gómez"]);

    await user.clear(screen.getByRole("textbox", SEARCH));
    await user.type(screen.getByRole("textbox", SEARCH), "sofia");
    expect(screen.queryAllByTestId("user-table-row")).toHaveLength(0);
  });

  it("test_users_page_untouched_table_keeps_the_fetch_order", () => {
    setupMocks({ users: buildUsers() });
    render(<UsersPage />);
    expect(rowNames()).toEqual([
      "Sofía Ramírez",
      "Martín Gómez",
      "Lucía Fernández",
      "Camila Sosa",
    ]);
  });

  it("test_users_page_header_click_sorts_and_sets_aria_sort", async () => {
    const user = userEvent.setup();
    setupMocks({ users: buildUsers() });
    render(<UsersPage />);

    const nameHeader = () => screen.getByRole("columnheader", { name: "Nombre" });
    expect(nameHeader()).toHaveAttribute("aria-sort", "none");

    await user.click(screen.getByRole("button", { name: "Nombre" }));
    expect(rowNames()).toEqual([
      "Camila Sosa",
      "Lucía Fernández",
      "Martín Gómez",
      "Sofía Ramírez",
    ]);
    expect(nameHeader()).toHaveAttribute("aria-sort", "ascending");
    expect(screen.getByRole("columnheader", { name: "Email" })).toHaveAttribute(
      "aria-sort",
      "none"
    );

    await user.click(screen.getByRole("button", { name: "Nombre" }));
    expect(rowNames()).toEqual([
      "Sofía Ramírez",
      "Martín Gómez",
      "Lucía Fernández",
      "Camila Sosa",
    ]);
    expect(nameHeader()).toHaveAttribute("aria-sort", "descending");
  });

  it("test_users_page_sorting_resets_to_page_1", async () => {
    const user = userEvent.setup();
    setupMocks({ users: twelveUsers() });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: /página siguiente/i }));
    await user.click(screen.getByRole("button", { name: "Email" }));

    expect(screen.getByText("1 - 10 de 12")).toBeInTheDocument();
  });

  // RELIABILITY-002 — el texto libre "activo" también trae "Inactivo" (es
  // subcadena, a propósito); el filtro "Estado" es lo que aísla un estado.
  const ESTADO = { name: "Estado" };

  it("test_users_page_estado_activo_isolates_the_active_users", async () => {
    const user = userEvent.setup();
    setupMocks({ users: buildUsers() });
    render(<UsersPage />);

    await user.type(screen.getByRole("textbox", SEARCH), "activo");
    expect(rowNames()).toEqual(["Sofía Ramírez", "Martín Gómez", "Lucía Fernández"]);

    await user.clear(screen.getByRole("textbox", SEARCH));
    await user.selectOptions(screen.getByRole("combobox", ESTADO), "active");
    expect(rowNames()).toEqual(["Sofía Ramírez", "Martín Gómez"]);
  });

  it("test_users_page_estado_combines_with_acceso_and_search", async () => {
    const user = userEvent.setup();
    setupMocks({ users: buildUsers() });
    render(<UsersPage />);

    await user.selectOptions(screen.getByRole("combobox", ESTADO), "active");
    await user.selectOptions(screen.getByLabelText("Acceso"), "area:a-tech");
    await user.type(screen.getByRole("textbox", SEARCH), "gomez");
    expect(rowNames()).toEqual(["Martín Gómez"]);

    // Martín es de Tecnología y se llama Gómez, pero no está Inactivo.
    await user.selectOptions(screen.getByRole("combobox", ESTADO), "inactive");
    expect(screen.queryAllByTestId("user-table-row")).toHaveLength(0);

    await user.selectOptions(screen.getByRole("combobox", ESTADO), "all");
    expect(rowNames()).toEqual(["Martín Gómez"]);
  });

  it("test_users_page_estado_change_resets_to_page_1", async () => {
    // Las 12 filas están Activas: con "Activo" siguen ocupando dos páginas, así
    // que `clampPage` no la salva — solo el reset explícito vuelve a la 1.
    const user = userEvent.setup();
    setupMocks({ users: twelveUsers() });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: /página siguiente/i }));
    expect(screen.getByText("11 - 12 de 12")).toBeInTheDocument();

    await user.selectOptions(screen.getByRole("combobox", ESTADO), "active");
    expect(screen.getByText("1 - 10 de 12")).toBeInTheDocument();
  });

  it("test_users_page_estado_offers_the_closed_set_even_without_rows_in_that_state", () => {
    // A diferencia de "Acceso", "Estado" es un conjunto CERRADO de tres valores:
    // ofrecerlo entero no fabrica un filtro imposible, dice "no hay ninguno".
    setupMocks({ users: twelveUsers() });
    render(<UsersPage />);

    const options = Array.from(
      screen.getByRole("combobox", ESTADO).querySelectorAll("option")
    ).map((o) => o.textContent);
    expect(options).toEqual(["Todos los estados", "Activo", "Pendiente", "Inactivo"]);
  });
});

// ---------------------------------------------------------------------------
// edit-user-display-name — el renombre real, de punta a punta en la pantalla
// ---------------------------------------------------------------------------

describe("UsersPage — Guardar nombre wired to PUT /users/{id}/display-name", () => {
  it("test_users_page_rename_updates_the_row_after_invalidation", async () => {
    // El hook REAL contra `apiClient`, y `useUsers` respaldado por una query REAL
    // de `["users"]`: lo que se verifica es que la invalidación del hook refresca
    // la fila, no que un mock devuelva lo que se le dijo.
    const actual = await vi.importActual<typeof import("@/lib/api/useRenameUser")>(
      "@/lib/api/useRenameUser"
    );
    mockUseRenameUser.mockImplementation(actual.useRenameUser);
    let rows = buildUsers();
    mockUseUsers.mockImplementation(
      () =>
        useQuery({ queryKey: ["users"], queryFn: async () => rows }) as unknown as ReturnType<
          typeof useUsers
        >
    );
    vi.mocked(apiClient).mockImplementation(async (path: string) => {
      rows = rows.map((row) =>
        row.id === "user-2" ? { ...row, display_name: "Martín Ezequiel Gómez" } : row
      );
      expect(path).toBe("/users/user-2/display-name");
      return rows.find((row) => row.id === "user-2");
    });
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    const invalidate = vi.spyOn(client, "invalidateQueries");
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={client}>
        <UsersPage />
      </QueryClientProvider>
    );

    await user.click(await screen.findByRole("button", { name: "Asignar acceso a Martín Gómez" }));
    const dialog = screen.getByRole("dialog");
    const nameInput = within(dialog).getByLabelText("Nombre");
    await user.clear(nameInput);
    await user.type(nameInput, "Martín Ezequiel Gómez");
    await user.click(within(dialog).getByRole("button", { name: "Guardar nombre" }));

    expect(await within(dialog).findByText("Nombre actualizado.")).toBeInTheDocument();
    expect(apiClient).toHaveBeenCalledTimes(1);
    expect(apiClient).toHaveBeenCalledWith("/users/user-2/display-name", {
      method: "PUT",
      body: JSON.stringify({ display_name: "Martín Ezequiel Gómez" }),
    });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["users"] });
    // Tras la invalidación, la FILA de la tabla (detrás del modal) muestra el nombre nuevo.
    expect(
      await screen.findByRole("button", {
        name: "Asignar acceso a Martín Ezequiel Gómez",
        // El modal abierto marca el resto de la página `aria-hidden`.
        hidden: true,
      })
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Asignar acceso a Martín Gómez", hidden: true })
    ).not.toBeInTheDocument();
    // Renombrar a OTRO no toca el nombre de la sesión de quien está usando la app.
    expect(authStore.getState().claims?.sub).toBe("u-1");
    expect(authStore.getState().claims?.name).toBeUndefined();
  });
});
