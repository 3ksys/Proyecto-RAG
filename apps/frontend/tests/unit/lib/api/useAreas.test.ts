/**
 * useAreas.test.ts — Strict TDD (RED first).
 *
 * TanStack Query hook para `GET /areas` — el catálogo ASIGNABLE: las Áreas de la
 * organización con sus Niveles y sus Sub-áreas.
 *
 * POR QUÉ EXISTE ESTE HOOK Y NO SE DERIVA EL CATÁLOGO DE `useUsers`
 * -----------------------------------------------------------------
 * Es la trampa de derivación de esta unidad. Las opciones de FILTRO se derivan
 * de las filas cargadas y está bien —sólo se puede filtrar lo que se cargó—,
 * pero derivar las ASIGNABLES de la misma lista dejaría a la **primera persona
 * de un Área sin poder ser creada nunca** y a un Área recién creada
 * **invisible**. Las dos derivaciones se ven iguales y sólo una es válida.
 *
 * EL 403 ES UN CASO REAL Y DECLARADO, NO DEFENSIVO
 * ------------------------------------------------
 * `GET /areas` está gateado con `asignar_area_subarea_nivel` y `POST /users`
 * con `crear_editar_desactivar_usuarios`: son claves distintas. Un
 * administrador con la gestión de usuarios y sin la de asignación puede MANDAR
 * un sujeto en el alta y no puede LEER el catálogo para elegirlo. El hook relaya
 * el 403 y la pantalla lo dice explícitamente en vez de mostrar tres selectores
 * vacíos.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { ListAreasResponse } from "@/types/api";

vi.mock("@/lib/api/client", () => ({
  apiClient: vi.fn(),
  ApiError: class ApiError extends Error {
    status: number;
    detail: string;
    type: string;
    title?: string;
    constructor(status: number, detail: string, type = "about:blank", title?: string) {
      super(`HTTP ${status}: ${detail}`);
      this.name = "ApiError";
      this.status = status;
      this.detail = detail;
      this.type = type;
      this.title = title;
    }
  },
}));

function makeWrapper() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client }, children);
  };
}

const CATALOG: ListAreasResponse = {
  areas: [
    {
      id: "a-mkt",
      name: "Marketing",
      levels: [{ id: "l-mkt-1", level_number: 1, alias: null }],
      // Vacío A PROPÓSITO: `subareas` no tiene ningún escritor todavía, así que
      // hoy este es el caso NORMAL en todo despliegue.
      subareas: [],
      folders_linked_count: 2,
    },
    {
      id: "a-tech",
      name: "Tecnología",
      levels: [
        { id: "l-tech-1", level_number: 1, alias: null },
        { id: "l-tech-2", level_number: 2, alias: "Jefatura" },
      ],
      subareas: [{ id: "s-plataforma", name: "Plataforma" }],
      folders_linked_count: 3,
    },
  ],
};

describe("useAreas", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_areas_fetches_get_areas_and_returns_the_catalog_verbatim", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(CATALOG);

    const { useAreas } = await import("@/lib/api/useAreas");
    const { result } = renderHook(() => useAreas(), { wrapper: makeWrapper() });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith("/areas");
    // TAL CUAL: ni reordenado, ni con los tres Niveles sintetizados, ni con las
    // Sub-áreas rellenadas. El backend devuelve lo que HAY, y un hook que
    // completara el catálogo produciría ids inexistentes.
    expect(result.current.data).toEqual(CATALOG.areas);
  });

  it("test_use_areas_keeps_an_area_without_subareas_and_without_levels", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const sparse: ListAreasResponse = {
      areas: [
        {
          id: "a-nueva",
          name: "Área nueva",
          levels: [],
          subareas: [],
          folders_linked_count: 0,
        },
      ],
    };
    vi.mocked(apiClient).mockResolvedValueOnce(sparse);

    const { useAreas } = await import("@/lib/api/useAreas");
    const { result } = renderHook(() => useAreas(), { wrapper: makeWrapper() });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    // Un Área sin Niveles no es asignable, pero MUST llegar igual: filtrarla acá
    // la volvería invisible y nadie sabría por qué no se puede asignar.
    expect(result.current.data).toEqual(sparse.areas);
  });

  it("test_use_areas_relays_a_403_as_a_query_error: el permiso del catálogo no es el del alta", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiError(403, "Forbidden"));

    const { useAreas } = await import("@/lib/api/useAreas");
    const { result } = renderHook(() => useAreas(), { wrapper: makeWrapper() });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as InstanceType<typeof ApiError>).status).toBe(403);
  });
});
