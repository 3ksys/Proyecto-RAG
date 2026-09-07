/**
 * PlatformPermissionsPanel.test.tsx — Strict TDD (RED first). PR6-B-FE,
 * unidad B-FE.3.
 *
 * Los 5 permisos de plataforma de un Nivel (B-BE.3, api-endpoints
 * §put-platform-permissions-de-un-nivel). PURE — sin hooks, sin HTTP: el
 * llamante (`RoleAreaDetail.tsx`) posee el estado y decide cuándo persistir.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { PlatformPermissionsPanel } from "@/components/molecules/PlatformPermissionsPanel";
import type { PlatformPermissionsState } from "@/types/api";

function buildState(overrides?: Partial<PlatformPermissionsState>): PlatformPermissionsState {
  return {
    crear_proyectos: true,
    compartir_conversaciones: false,
    gestionar_fuentes_propias: true,
    marcar_no_relevante: false,
    ver_consumo: true,
    ...overrides,
  };
}

describe("PlatformPermissionsPanel", () => {
  it("test_platform_permissions_panel_toggles_all_five", async () => {
    const user = userEvent.setup();
    const onToggle = vi.fn();
    render(<PlatformPermissionsPanel state={buildState()} onToggle={onToggle} />);

    const switches = screen.getAllByRole("switch");
    expect(switches).toHaveLength(5);

    await user.click(screen.getByRole("switch", { name: /crear proyectos/i }));
    expect(onToggle).toHaveBeenCalledWith("crear_proyectos", false);

    await user.click(screen.getByRole("switch", { name: /compartir conversaciones/i }));
    expect(onToggle).toHaveBeenCalledWith("compartir_conversaciones", true);

    await user.click(screen.getByRole("switch", { name: /gestionar fuentes propias/i }));
    expect(onToggle).toHaveBeenCalledWith("gestionar_fuentes_propias", false);

    await user.click(screen.getByRole("switch", { name: /marcar no relevante/i }));
    expect(onToggle).toHaveBeenCalledWith("marcar_no_relevante", true);

    await user.click(screen.getByRole("switch", { name: /ver consumo/i }));
    expect(onToggle).toHaveBeenCalledWith("ver_consumo", false);

    expect(onToggle).toHaveBeenCalledTimes(5);
  });

  it("test_platform_permissions_panel_reflects_current_state", () => {
    render(
      <PlatformPermissionsPanel
        state={buildState({ crear_proyectos: false, ver_consumo: false })}
        onToggle={vi.fn()}
      />
    );

    expect(screen.getByRole("switch", { name: /crear proyectos/i })).toHaveAttribute(
      "aria-checked",
      "false"
    );
    expect(screen.getByRole("switch", { name: /ver consumo/i })).toHaveAttribute(
      "aria-checked",
      "false"
    );
    expect(screen.getByRole("switch", { name: /gestionar fuentes propias/i })).toHaveAttribute(
      "aria-checked",
      "true"
    );
  });
});
