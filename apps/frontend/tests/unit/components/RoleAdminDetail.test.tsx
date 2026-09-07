/**
 * RoleAdminDetail.test.tsx — Strict TDD (RED first). PR6-B-FE, unidad
 * B-FE.4, Figma frame `2436:47719` (UC-R2b).
 *
 * Los 6 permisos de administración: 5 destildables + el mínimo
 * (`configurar_roles_y_permisos`, design D5) SIEMPRE tildado y visualmente
 * deshabilitado — el backend no tiene ni campo para él en el `PUT`
 * (`AdminPermissionsRequest` no lo declara, `extra="forbid"`), así que esta
 * UI NUNCA debe intentar mandarlo en el body.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("@/lib/api/useAdminPermissions", () => ({
  useAdminPermissions: vi.fn(),
  usePutAdminPermissions: vi.fn(),
}));

import { RoleAdminDetail } from "@/components/organisms/RoleAdminDetail";
import { useAdminPermissions, usePutAdminPermissions } from "@/lib/api/useAdminPermissions";
import type { AdminPermissionsResponse } from "@/types/api";

const mockUseAdminPermissions = vi.mocked(useAdminPermissions);
const mockUsePutAdminPermissions = vi.mocked(usePutAdminPermissions);

function buildPermissions(
  overrides?: Partial<AdminPermissionsResponse>
): AdminPermissionsResponse {
  return {
    crear_editar_eliminar_areas: true,
    vincular_carpetas_drive: false,
    crear_editar_subareas: true,
    configurar_roles_y_permisos: true,
    crear_editar_desactivar_usuarios: false,
    asignar_area_subarea_nivel: true,
    ...overrides,
  };
}

function setupMocks(overrides?: {
  permissions?: AdminPermissionsResponse;
  isLoading?: boolean;
  isError?: boolean;
  mutate?: ReturnType<typeof vi.fn>;
  mutationIsError?: boolean;
}) {
  mockUseAdminPermissions.mockReturnValue({
    data: overrides?.permissions ?? buildPermissions(),
    isLoading: overrides?.isLoading ?? false,
    isError: overrides?.isError ?? false,
  } as unknown as ReturnType<typeof useAdminPermissions>);

  mockUsePutAdminPermissions.mockReturnValue({
    mutate: overrides?.mutate ?? vi.fn(),
    isError: overrides?.mutationIsError ?? false,
  } as unknown as ReturnType<typeof usePutAdminPermissions>);
}

beforeEach(() => {
  vi.clearAllMocks();
  setupMocks();
});

describe("RoleAdminDetail", () => {
  it("test_admin_role_detail_renders_six_permissions_minimum_disabled", () => {
    render(<RoleAdminDetail />);

    const switches = screen.getAllByRole("switch");
    expect(switches).toHaveLength(6);

    const minimum = screen.getByRole("switch", { name: /configurar roles y permisos/i });
    expect(minimum).toHaveAttribute("aria-checked", "true");
    expect(minimum).toBeDisabled();
  });

  it("test_admin_role_detail_reflects_current_state_of_the_five_destildable_permissions", () => {
    render(<RoleAdminDetail />);

    expect(
      screen.getByRole("switch", { name: /crear, editar y eliminar áreas/i })
    ).toHaveAttribute("aria-checked", "true");
    expect(
      screen.getByRole("switch", { name: /vincular carpetas de drive/i })
    ).toHaveAttribute("aria-checked", "false");
  });

  it("test_admin_role_detail_toggling_a_destildable_permission_does_not_send_the_minimum", async () => {
    const user = userEvent.setup();
    const mutate = vi.fn();
    setupMocks({ mutate });
    render(<RoleAdminDetail />);

    await user.click(screen.getByRole("switch", { name: /vincular carpetas de drive/i }));

    expect(mutate).toHaveBeenCalledTimes(1);
    const body = mutate.mock.calls[0][0];
    expect(body).not.toHaveProperty("configurar_roles_y_permisos");
    expect(body.vincular_carpetas_drive).toBe(true);
  });

  // RESI-002 (review correction) — neither the initial load's `isError` nor
  // the mutation's `isError` was read anywhere: a failed toggle produced
  // literally no signal, indistinguishable from a click that never
  // registered.
  it("test_admin_role_detail_shows_an_error_banner_when_the_initial_load_fails", () => {
    setupMocks({ isError: true });
    render(<RoleAdminDetail />);

    expect(screen.getByRole("alert")).toHaveTextContent(/no pudimos cargar/i);
    expect(screen.queryAllByRole("switch")).toHaveLength(0);
  });

  it("test_admin_role_detail_shows_an_error_signal_when_a_toggle_mutation_fails", () => {
    setupMocks({ mutationIsError: true });
    render(<RoleAdminDetail />);

    expect(screen.getByRole("alert")).toHaveTextContent(/no pudimos guardar/i);
  });

  // RESI-003 (review correction) — reproduction verified by the refuter:
  // A:false→true (pending), then B:false→true BEFORE the first PUT settles.
  // Composing the second body from the (still-stale) query cache reads
  // `crear_editar_eliminar_areas: true` (its ORIGINAL value) instead of the
  // just-toggled `false`, silently reverting the first click when the
  // second PUT lands. The fix must compose every body from the latest
  // LOCALLY known desired state, never straight from the possibly-stale
  // query cache, while a toggle is in flight.
  it("test_admin_role_detail_second_rapid_toggle_composes_from_pending_body_not_stale_cache", async () => {
    const user = userEvent.setup();
    const mutate = vi.fn(); // never settles within this test — same window the refuter reproduced
    setupMocks({ mutate });
    render(<RoleAdminDetail />);

    await user.click(screen.getByRole("switch", { name: /crear, editar y eliminar áreas/i }));
    await user.click(screen.getByRole("switch", { name: /vincular carpetas de drive/i }));

    expect(mutate).toHaveBeenCalledTimes(2);
    const secondBody = mutate.mock.calls[1][0];
    // Must carry the FIRST click's change (false) — reading the stale
    // cache here would silently revert it back to true.
    expect(secondBody.crear_editar_eliminar_areas).toBe(false);
    expect(secondBody.vincular_carpetas_drive).toBe(true);
  });
});
