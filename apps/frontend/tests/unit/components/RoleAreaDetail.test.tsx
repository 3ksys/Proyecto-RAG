/**
 * RoleAreaDetail.test.tsx — Strict TDD (RED first). PR6-B-FE, unidad B-FE.2,
 * Figma frame `943:23176`.
 *
 * Shell de tabs Nivel 1/2/3 + edición de P/R/C PROPIAS del Área (contra
 * `own_access` de `GET /areas/{area_id}/levels/{level_number}`, B-BE.5) +
 * `PlatformPermissionsPanel` (B-BE.3) + `ContentAccessMatrix` para OTRAS
 * áreas (B-BE.5 paginado).
 *
 * SUJETOS DISJUNTOS (§6.4): esta pantalla es de un Nivel, NUNCA ofrece los 6
 * permisos de administración como editables — sólo los 5 de plataforma y el
 * acceso propio/cruzado.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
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

vi.mock("@/lib/api/useLevelConfig", () => ({ useLevelConfig: vi.fn() }));
vi.mock("@/lib/api/usePutContentAccess", () => ({
  usePutLevelContentAccess: vi.fn(),
  usePutAdminContentAccess: vi.fn(),
}));
vi.mock("@/lib/api/usePutLevelPlatformPermissions", () => ({
  usePutLevelPlatformPermissions: vi.fn(),
}));

import { RoleAreaDetail } from "@/components/organisms/RoleAreaDetail";
import { useLevelConfig } from "@/lib/api/useLevelConfig";
import { usePutLevelContentAccess } from "@/lib/api/usePutContentAccess";
import { usePutLevelPlatformPermissions } from "@/lib/api/usePutLevelPlatformPermissions";
import type { GetLevelConfigResponse } from "@/types/api";

const mockUseLevelConfig = vi.mocked(useLevelConfig);
const mockUsePutLevelContentAccess = vi.mocked(usePutLevelContentAccess);
const mockUsePutLevelPlatformPermissions = vi.mocked(usePutLevelPlatformPermissions);

function buildConfig(overrides?: Partial<GetLevelConfigResponse>): GetLevelConfigResponse {
  return {
    level_id: "l-tech-1",
    area_id: "a-tech",
    area_name: "Tecnología",
    level_number: 1,
    platform_permissions: {
      crear_proyectos: true,
      compartir_conversaciones: false,
      gestionar_fuentes_propias: true,
      marcar_no_relevante: false,
      ver_consumo: true,
    },
    own_access: { publico_interno: true, restringido: false, confidencial: false },
    other_areas: [
      {
        area_id: "a-legal",
        area_name: "Legal",
        access: { publico_interno: false, restringido: false, confidencial: false },
      },
    ],
    page: 1,
    page_size: 20,
    total: 1,
    ...overrides,
  };
}

function setupMocks(overrides?: {
  config?: GetLevelConfigResponse;
  isLoading?: boolean;
  isError?: boolean;
  contentAccessMutate?: ReturnType<typeof vi.fn>;
  contentAccessMutationIsError?: boolean;
  // `mutateAsync` — NOT `mutate` — because
  // `RoleAreaDetail.handleTogglePlatformPermission` calls
  // `platformPermissionsMutation.mutateAsync(...)` (RESI-003-FIX). Deliberately
  // NOT applied to `usePutLevelContentAccess` above: that mutation is out of
  // this correction unit's scope (single-key body, not the composed 5-key
  // one this defect lives in).
  platformPermissionsMutateAsync?: ReturnType<typeof vi.fn>;
  platformPermissionsMutationIsError?: boolean;
}) {
  mockUseLevelConfig.mockReturnValue({
    data: overrides?.config ?? buildConfig(),
    isLoading: overrides?.isLoading ?? false,
    isError: overrides?.isError ?? false,
  } as unknown as ReturnType<typeof useLevelConfig>);

  mockUsePutLevelContentAccess.mockReturnValue({
    mutate: overrides?.contentAccessMutate ?? vi.fn(),
    isError: overrides?.contentAccessMutationIsError ?? false,
  } as unknown as ReturnType<typeof usePutLevelContentAccess>);

  mockUsePutLevelPlatformPermissions.mockReturnValue({
    mutateAsync: overrides?.platformPermissionsMutateAsync ?? vi.fn().mockResolvedValue(undefined),
    isError: overrides?.platformPermissionsMutationIsError ?? false,
  } as unknown as ReturnType<typeof usePutLevelPlatformPermissions>);
}

beforeEach(() => {
  vi.clearAllMocks();
  setupMocks();
});

describe("RoleAreaDetail — tabs", () => {
  it("test_role_area_detail_tabs_switch_level_and_edit_own_prc", async () => {
    const user = userEvent.setup();
    render(<RoleAreaDetail areaId="a-tech" />);

    // Default tab is Nivel 1 — useLevelConfig called with level 1.
    expect(mockUseLevelConfig).toHaveBeenCalledWith("a-tech", 1, expect.anything());

    await user.click(screen.getByRole("tab", { name: "Nivel 2" }));
    expect(mockUseLevelConfig).toHaveBeenCalledWith("a-tech", 2, expect.anything());

    await user.click(screen.getByRole("tab", { name: "Nivel 3" }));
    expect(mockUseLevelConfig).toHaveBeenCalledWith("a-tech", 3, expect.anything());
  });

  it("test_role_area_detail_toggling_own_access_calls_the_content_access_mutation", async () => {
    const user = userEvent.setup();
    const mutate = vi.fn();
    setupMocks({ contentAccessMutate: mutate });
    render(<RoleAreaDetail areaId="a-tech" />);

    const ownSection = screen.getByTestId("own-access-panel");
    await user.click(within(ownSection).getByRole("switch", { name: /restringido/i }));

    expect(mutate).toHaveBeenCalledWith({
      areaId: "a-tech",
      levelNumber: 1,
      targetAreaId: "a-tech",
      sensitivity: "restringido",
      granted: true,
    });
  });

  it("test_role_area_detail_renders_platform_permissions_and_other_areas_matrix", () => {
    render(<RoleAreaDetail areaId="a-tech" />);

    expect(screen.getByText("Permisos de uso dentro del área")).toBeInTheDocument();
    expect(screen.getByText("Acceso a otras áreas")).toBeInTheDocument();
    expect(screen.getByText("Legal")).toBeInTheDocument();
  });

  // RESI-002 (review correction) — neither the initial load's `isError` nor
  // either mutation's `isError` was read anywhere: a failed toggle produced
  // literally no signal.
  it("test_role_area_detail_shows_an_error_banner_when_the_initial_load_fails", () => {
    setupMocks({ isError: true });
    render(<RoleAreaDetail areaId="a-tech" />);

    expect(screen.getByRole("alert")).toHaveTextContent(/no pudimos cargar/i);
    expect(screen.queryAllByRole("switch")).toHaveLength(0);
  });

  it("test_role_area_detail_shows_an_error_signal_when_the_content_access_mutation_fails", () => {
    setupMocks({ contentAccessMutationIsError: true });
    render(<RoleAreaDetail areaId="a-tech" />);

    expect(screen.getByRole("alert")).toHaveTextContent(/no pudimos guardar/i);
  });

  it("test_role_area_detail_shows_an_error_signal_when_the_platform_permissions_mutation_fails", () => {
    setupMocks({ platformPermissionsMutationIsError: true });
    render(<RoleAreaDetail areaId="a-tech" />);

    expect(screen.getByRole("alert")).toHaveTextContent(/no pudimos guardar/i);
  });

  // RESI-003 (review correction) — same reproduction as RoleAdminDetail's
  // equivalent test, applied to `handleTogglePlatformPermission`: it composes
  // the full 5-key body from `config.platform_permissions` (the query
  // cache), which does not reflect a toggle still in flight. Explicitly OUT
  // OF SCOPE: `contentAccessMutation` (own/other-area cells) — the refuter
  // excluded it because each cell is a single independent key, not a
  // composed 5-key body.
  it("test_role_area_detail_second_rapid_platform_toggle_composes_from_pending_body_not_stale_cache", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockImplementation(() => new Promise(() => {})); // never settles within this test
    setupMocks({ platformPermissionsMutateAsync: mutateAsync });
    render(<RoleAreaDetail areaId="a-tech" />);

    await user.click(screen.getByRole("switch", { name: /crear proyectos/i }));
    await user.click(screen.getByRole("switch", { name: /compartir conversaciones/i }));

    expect(mutateAsync).toHaveBeenCalledTimes(2);
    const secondCallBody = mutateAsync.mock.calls[1][0].state;
    // Must carry the FIRST click's change (false) — reading the stale cache
    // here would silently revert it back to true.
    expect(secondCallBody.crear_proyectos).toBe(false);
    expect(secondCallBody.compartir_conversaciones).toBe(true);
  });

  // RESI-003's OWN escaped defect (this correction unit) — see
  // RoleAdminDetail.test.tsx's equivalent test for the full mechanism
  // (MutationObserver's shared `_mutateOptions` slot drops the FIRST
  // concurrent call's `onSettled`). Uses controllable per-call promises
  // (`mutateAsync`, which the fix switches to) so both toggles' cleanup
  // actually runs, then asserts on state only observable AFTER both settle.
  it("test_role_area_detail_pending_platform_permissions_clear_once_both_concurrent_puts_settle", async () => {
    const user = userEvent.setup();
    const first = deferred<void>();
    const second = deferred<void>();
    const mutateAsync = vi
      .fn()
      .mockImplementationOnce(() => first.promise)
      .mockImplementationOnce(() => second.promise);
    setupMocks({ platformPermissionsMutateAsync: mutateAsync });
    const { rerender } = render(<RoleAreaDetail areaId="a-tech" />);

    await user.click(screen.getByRole("switch", { name: /crear proyectos/i }));
    await user.click(screen.getByRole("switch", { name: /compartir conversaciones/i }));

    expect(mutateAsync).toHaveBeenCalledTimes(2);

    first.resolve();
    await Promise.resolve();
    await Promise.resolve();
    second.resolve();
    await Promise.resolve();
    await Promise.resolve();

    // External truth AFTER both PUTs landed and the query cache refetched —
    // deliberately CONTRADICTS the last locally-pending state
    // (`crear_proyectos: false`) so a stuck ref and a correctly-cleared one
    // produce DIFFERENT, distinguishable DOM states.
    setupMocks({
      platformPermissionsMutateAsync: mutateAsync,
      config: buildConfig({
        platform_permissions: {
          crear_proyectos: true,
          compartir_conversaciones: true,
          gestionar_fuentes_propias: true,
          marcar_no_relevante: false,
          ver_consumo: true,
        },
      }),
    });
    rerender(<RoleAreaDetail areaId="a-tech" />);

    expect(screen.getByRole("switch", { name: /crear proyectos/i })).toHaveAttribute(
      "aria-checked",
      "true"
    );
  });
});

describe("RoleAreaDetail — area title", () => {
  it("test_role_area_detail_titles_the_screen_with_the_area_name", () => {
    setupMocks({ config: buildConfig({ area_name: "Tecnología" }) });
    render(<RoleAreaDetail areaId="a-tech" />);

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Tecnología");
  });

  it("test_role_area_detail_has_no_title_while_the_first_load_is_pending", () => {
    mockUseLevelConfig.mockReturnValue({
      data: undefined,
      isLoading: true,
      isError: false,
    } as unknown as ReturnType<typeof useLevelConfig>);
    render(<RoleAreaDetail areaId="a-tech" />);

    expect(screen.queryByRole("heading", { level: 1 })).not.toBeInTheDocument();
  });

  it("test_role_area_detail_keeps_the_title_while_another_level_loads", async () => {
    // Each level is its own query with no placeholder data, so switching tabs
    // leaves `data` undefined until the new level arrives. The area did not
    // change: its name must not blink out with it.
    mockUseLevelConfig.mockImplementation(
      (_areaId, levelNumber) =>
        (levelNumber === 1
          ? { data: buildConfig({ area_name: "Tecnología" }), isLoading: false, isError: false }
          : { data: undefined, isLoading: true, isError: false }) as unknown as ReturnType<
          typeof useLevelConfig
        >
    );
    const user = userEvent.setup();
    render(<RoleAreaDetail areaId="a-tech" />);

    await user.click(screen.getByRole("tab", { name: "Nivel 2" }));

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Tecnología");
  });
});
