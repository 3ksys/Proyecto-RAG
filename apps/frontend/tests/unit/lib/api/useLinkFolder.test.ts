/**
 * useLinkFolder.test.ts — paga la deuda de cobertura de `lib/api/useLinkFolder.ts`
 * (drive-sync-event-log, clúster 7, unidades 7.1 y 7.2; design **D16**).
 *
 * POR QUÉ ESTE ARCHIVO EXISTE, y por qué mockear el hook habría sido peor que
 * no tener test: el único consumidor de producción del hook
 * (`components/organisms/AreaDetail.tsx`) lo mockea entero en su propio test
 * (`tests/unit/components/AreaDetail.test.tsx:24`), así que el cuerpo real del
 * hook no se ejecutaba en ninguna suite — 0% de statements y 0% de funciones,
 * invisible para el gate porque el umbral de coverage del frontend es GLOBAL,
 * no por archivo. Un archivo en 0% pasa mientras el agregado siga arriba de 80.
 *
 * De ahí la regla que gobierna todo este archivo: se mockea
 * **`@/lib/api/client`, nunca el hook**. Un test que mockea el hook pasa con la
 * implementación correcta Y con una que invierta las claves de invalidación, o
 * que borre una de las dos: sería un test que no puede fallar, que es
 * exactamente el defecto que estas dos unidades vienen a pagar.
 *
 * Lo que se verifica son los dos efectos REALES del hook:
 *   1. la llamada — URL `/areas/{areaId}/folders/{sensitivity}/link`, `PUT` y
 *      cuerpo `{drive_link}`;
 *   2. las DOS invalidaciones de `onSuccess` — `["areas"]` (lleva el conteo
 *      agregado `folders_linked_count`) y `["areaDetail", areaId]` (lleva el
 *      link y el `linked` por carpeta). La segunda es la que evita que
 *      `AreaDetail` siga mostrando el estado anterior después de vincular, y es
 *      la que hoy no observaba nadie.
 *
 * Patrón copiado de `tests/unit/useRenameConversation.test.ts`: `renderHook`
 * con un `QueryClientProvider` REAL, `mutations: { retry: false }`, y
 * `invalidateQueries` espiado sobre un `QueryClient` propio del test.
 *
 * Spec: drive-sync-event-log
 * §la-deuda-de-cobertura-de-useLinkFolder-se-paga-sin-mockear-el-hook.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";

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

function makeWrapper(queryClient?: QueryClient) {
  const client =
    queryClient ??
    new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client }, children);
  };
}

const AREA_ID = "a-1";
const SENSITIVITY = "R";
const DRIVE_LINK = "https://drive.google.com/drive/folders/abc123";

const MOCK_LINKED = {
  id: "f-1",
  area_id: AREA_ID,
  sensitivity: SENSITIVITY,
  drive_link: DRIVE_LINK,
};

describe("useLinkFolder", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_link_folder_calls_the_link_route_with_put_and_the_drive_link", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_LINKED);

    const { useLinkFolder } = await import("@/lib/api/useLinkFolder");
    const { result } = renderHook(() => useLinkFolder(), {
      wrapper: makeWrapper(),
    });

    result.current.mutate({
      areaId: AREA_ID,
      sensitivity: SENSITIVITY,
      driveLink: DRIVE_LINK,
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith(
      `/areas/${AREA_ID}/folders/${SENSITIVITY}/link`,
      expect.objectContaining({
        method: "PUT",
        body: JSON.stringify({ drive_link: DRIVE_LINK }),
      })
    );
  });

  it("test_use_link_folder_invalidates_both_areas_and_area_detail_with_exact_keys", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_LINKED);

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { useLinkFolder } = await import("@/lib/api/useLinkFolder");
    const { result } = renderHook(() => useLinkFolder(), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate({
      areaId: AREA_ID,
      sensitivity: SENSITIVITY,
      driveLink: DRIVE_LINK,
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    // Las dos claves, exactas. `["areas"]` sin sufijo: el conteo agregado vive
    // en la lista, no en el detalle.
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["areas"] });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: ["areaDetail", AREA_ID],
    });

    // Y en ESE orden, y sólo dos veces. Sin esto, el mutante que INVIERTE las
    // dos claves sobreviviría: las dos llamadas seguirían existiendo con las
    // dos claves, sólo que cruzadas, y dos `toHaveBeenCalledWith` sueltos no
    // distinguen "la clave del detalle lleva el areaId" de "la del listado lo
    // lleva". El orden es lo que ata cada clave a su invalidación.
    expect(invalidateSpy).toHaveBeenCalledTimes(2);
    expect(invalidateSpy.mock.calls.map(([arg]) => arg)).toEqual([
      { queryKey: ["areas"] },
      { queryKey: ["areaDetail", AREA_ID] },
    ]);
  });
});
