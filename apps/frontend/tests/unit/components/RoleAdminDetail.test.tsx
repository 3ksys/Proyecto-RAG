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

/**
 * Deferred promise helper — used to hold a `mutateAsync()` call "in flight"
 * under direct test control, mirroring the REAL promise that
 * `MutationObserver.mutate()`/`mutateAsync()` returns (a promise tied to
 * that specific `Mutation.execute()` call, settling independently of
 * whichever mutation the observer is currently attached to).
 */
function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (error: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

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
  // `mutateAsync` — NOT `mutate` — because `RoleAdminDetail.handleToggle`
  // calls `mutation.mutateAsync(body)` (RESI-003-FIX): a plain `vi.fn()`
  // standing in for `mutate` would let a mock swallow the very callback
  // ordering the production defect lived in. Defaults to an
  // always-resolving promise so `.finally()`/`.catch()` never throw on an
  // undefined return value.
  mutateAsync?: ReturnType<typeof vi.fn>;
  mutationIsError?: boolean;
}) {
  mockUseAdminPermissions.mockReturnValue({
    data: overrides?.permissions ?? buildPermissions(),
    isLoading: overrides?.isLoading ?? false,
    isError: overrides?.isError ?? false,
  } as unknown as ReturnType<typeof useAdminPermissions>);

  mockUsePutAdminPermissions.mockReturnValue({
    mutateAsync: overrides?.mutateAsync ?? vi.fn().mockResolvedValue(undefined),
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
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    setupMocks({ mutateAsync });
    render(<RoleAdminDetail />);

    await user.click(screen.getByRole("switch", { name: /vincular carpetas de drive/i }));

    expect(mutateAsync).toHaveBeenCalledTimes(1);
    const body = mutateAsync.mock.calls[0][0];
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
    const mutateAsync = vi.fn().mockImplementation(() => new Promise(() => {})); // never settles within this test — same window the refuter reproduced
    setupMocks({ mutateAsync });
    render(<RoleAdminDetail />);

    await user.click(screen.getByRole("switch", { name: /crear, editar y eliminar áreas/i }));
    await user.click(screen.getByRole("switch", { name: /vincular carpetas de drive/i }));

    expect(mutateAsync).toHaveBeenCalledTimes(2);
    const secondBody = mutateAsync.mock.calls[1][0];
    // Must carry the FIRST click's change (false) — reading the stale
    // cache here would silently revert it back to true.
    expect(secondBody.crear_editar_eliminar_areas).toBe(false);
    expect(secondBody.vincular_carpetas_drive).toBe(true);
  });

  // RESI-003's OWN escaped defect (this correction unit) — the refuter
  // proved that `mutate(body, { onSettled })`'s per-call `onSettled` is
  // delivered through the MutationObserver's single shared `_mutateOptions`
  // slot: a second `mutate()` call before the first settles overwrites that
  // slot and detaches the observer from the FIRST Mutation, so the FIRST
  // click's `onSettled` never fires. The 23 original tests never caught
  // this because every one of them mocked `mutate` as a bare `vi.fn()` that
  // never invokes ANY callback — a mock testing a different function than
  // the one shipped. This test uses controllable, per-call promises
  // (`mutateAsync`, which the fix switches to) so BOTH calls' cleanup
  // actually runs, and asserts on the state ONLY OBSERVABLE after both
  // settle: with the bug present, the in-flight counter gets stuck above
  // zero and `pendingBodyRef` never clears, so a later external correction
  // (simulating the post-invalidate refetch) stays masked forever.
  it("test_admin_role_detail_pending_body_clears_once_both_concurrent_puts_settle", async () => {
    const user = userEvent.setup();
    const first = deferred<void>();
    const second = deferred<void>();
    const mutateAsync = vi
      .fn()
      .mockImplementationOnce(() => first.promise)
      .mockImplementationOnce(() => second.promise);
    setupMocks({ mutateAsync });
    const { rerender } = render(<RoleAdminDetail />);

    await user.click(screen.getByRole("switch", { name: /crear, editar y eliminar áreas/i }));
    await user.click(screen.getByRole("switch", { name: /vincular carpetas de drive/i }));

    expect(mutateAsync).toHaveBeenCalledTimes(2);

    // Settle BOTH in-flight PUTs — order matches the two clicks above.
    first.resolve();
    await Promise.resolve();
    await Promise.resolve();
    second.resolve();
    await Promise.resolve();
    await Promise.resolve();

    // External truth AFTER both PUTs landed and the query cache refetched —
    // deliberately CONTRADICTS the last locally-pending body
    // (`crear_editar_eliminar_areas: false`) so a stuck `pendingBodyRef`
    // and a correctly-cleared one produce DIFFERENT, distinguishable DOM
    // states.
    setupMocks({
      mutateAsync,
      permissions: buildPermissions({
        crear_editar_eliminar_areas: true,
        vincular_carpetas_drive: true,
      }),
    });
    rerender(<RoleAdminDetail />);

    expect(
      screen.getByRole("switch", { name: /crear, editar y eliminar áreas/i })
    ).toHaveAttribute("aria-checked", "true");
  });
});
