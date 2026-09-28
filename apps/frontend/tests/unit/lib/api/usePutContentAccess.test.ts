/**
 * usePutContentAccess.test.ts — Strict TDD (RED first).
 *
 * EL SEGMENTO DE SENSIBILIDAD DE LA URL ES EL CÓDIGO P/R/C, NO EL NOMBRE
 * ---------------------------------------------------------------------
 * `PUT /areas/{area_id}/levels/{n}/content-access/{target}/{sensitivity}` y
 * `PUT /admin/content-access/{target}/{sensitivity}` resuelven el último segmento
 * con `_sensitivity_from_path`, que acepta SOLO `P`, `R` o `C` y responde 422 con
 * cualquier otra cosa (`api/routers/roles_permissions.py`). La pantalla trabaja
 * con las claves de `SensitivityAccessState` (`publico_interno`, ...), y durante
 * meses las mandó tal cual: todo cambio de acceso de un Nivel respondía 422 y
 * ningún test lo vio, porque los tests de la pantalla mockean el hook y los del
 * backend mandan `P` directamente. Estos tests fijan la URL real que sale.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";

vi.mock("@/lib/api/client", () => ({
  apiClient: vi.fn(),
}));

import { apiClient } from "@/lib/api/client";
import { usePutAdminContentAccess, usePutLevelContentAccess } from "@/lib/api/usePutContentAccess";

function makeWrapper() {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client }, children);
  };
}

const CASES = [
  ["publico_interno", "P"],
  ["restringido", "R"],
  ["confidencial", "C"],
] as const;

describe("usePutContentAccess — the sensitivity path segment is the P/R/C code", () => {
  beforeEach(() => {
    vi.mocked(apiClient).mockReset();
    vi.mocked(apiClient).mockResolvedValue({});
  });

  it.each(CASES)(
    "test_level_content_access_sends_the_code_for_%s",
    async (sensitivity, code) => {
      const { result } = renderHook(() => usePutLevelContentAccess(), { wrapper: makeWrapper() });

      result.current.mutate({
        areaId: "area-1",
        levelNumber: 2,
        targetAreaId: "area-9",
        sensitivity,
        granted: false,
      });

      await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(1));
      expect(vi.mocked(apiClient).mock.calls[0][0]).toBe(
        `/areas/area-1/levels/2/content-access/area-9/${code}`
      );
      expect(vi.mocked(apiClient).mock.calls[0][1]).toMatchObject({
        method: "PUT",
        body: JSON.stringify({ granted: false }),
      });
    }
  );

  it.each(CASES)(
    "test_admin_content_access_sends_the_code_for_%s",
    async (sensitivity, code) => {
      const { result } = renderHook(() => usePutAdminContentAccess(), { wrapper: makeWrapper() });

      result.current.mutate({ targetAreaId: "area-9", sensitivity, granted: true });

      await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(1));
      expect(vi.mocked(apiClient).mock.calls[0][0]).toBe(`/admin/content-access/area-9/${code}`);
    }
  );
});
