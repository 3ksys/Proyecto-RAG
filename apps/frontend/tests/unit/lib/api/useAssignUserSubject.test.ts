/**
 * useAssignUserSubject.test.ts — Strict TDD (RED first).
 *
 * TanStack Query mutation hook para `PATCH /users/{user_id}` — asignar, cambiar
 * o **retirar** el sujeto de una fila que YA existe.
 *
 * LO QUE ESTE ENDPOINT DESBLOQUEA
 * --------------------------------
 * `POST /users` sólo crea filas nuevas. Un usuario auto-aprovisionado nace sin
 * Área, sin Nivel y sin marca de administrador, y desde que el sujeto del alta
 * es opcional ese estado es además el caso normal. Sin esta ruta, "sin sujeto"
 * es un estado del que **no se sale**: la fila existe, no tiene ningún acceso, y
 * ninguna pantalla podía cambiarlo.
 *
 * EL CUERPO VACÍO ES SIGNIFICATIVO
 * ---------------------------------
 * `{area_id: null, subarea_id: null, level_id: null}` RETIRA el sujeto. Es la
 * rama "o ninguno" del par, y hace falta: sin ella una asignación equivocada no
 * se revierte por API. Un hook que "limpiara" los `null` mandaría un cuerpo
 * distinto del que el llamante armó, y ese cuerpo no retira nada.
 *
 * `is_admin` NO viaja, y no es un olvido: el endpoint declara `extra="forbid"`,
 * así que un cuerpo que lo traiga es 422. Admin y Miembro son tipos mutuamente
 * excluyentes y cambiar de tipo va por `PUT /users/{user_id}/admin`
 * (`useSetAdminRole`).
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { AssignUserSubjectRequest, UserManagementRow } from "@/types/api";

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
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return {
    client,
    Wrapper: function Wrapper({ children }: { children: ReactNode }) {
      return createElement(QueryClientProvider, { client }, children);
    },
  };
}

const ASSIGNED: UserManagementRow = {
  id: "u-1",
  email: "sin.acceso@tekiio.com",
  display_name: "Sin Acceso",
  status: "active",
  subject: {
    is_admin: false,
    area_id: "a-tech",
    area_name: "Tecnología",
    subarea_id: null,
    subarea_name: null,
    level_id: "l-tech-2",
    level_number: 2,
    level_alias: "Jefatura",
  },
  invitation: null,
};

describe("useAssignUserSubject", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_assign_user_subject_patches_the_user_id_in_the_path_not_in_the_body", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(ASSIGNED);

    const { useAssignUserSubject } = await import("@/lib/api/useAssignUserSubject");
    const { Wrapper } = makeWrapper();
    const { result } = renderHook(() => useAssignUserSubject(), { wrapper: Wrapper });

    const subject: AssignUserSubjectRequest = {
      area_id: "a-tech",
      subarea_id: null,
      level_id: "l-tech-2",
    };
    result.current.mutate({ userId: "u-1", subject });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    // El id va en la RUTA. Mandarlo además en el cuerpo seria 422 por
    // `extra="forbid"`, y el test lo fija aseverando el cuerpo EXACTO.
    expect(apiClient).toHaveBeenCalledWith("/users/u-1", {
      method: "PATCH",
      body: JSON.stringify(subject),
    });
    expect(result.current.data).toEqual(ASSIGNED);
  });

  it("test_use_assign_user_subject_sends_the_three_nulls_verbatim_to_clear_the_subject", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({
      ...ASSIGNED,
      subject: {
        is_admin: false,
        area_id: null,
        area_name: null,
        subarea_id: null,
        subarea_name: null,
        level_id: null,
        level_number: null,
        level_alias: null,
      },
    });

    const { useAssignUserSubject } = await import("@/lib/api/useAssignUserSubject");
    const { Wrapper } = makeWrapper();
    const { result } = renderHook(() => useAssignUserSubject(), { wrapper: Wrapper });

    const cleared: AssignUserSubjectRequest = {
      area_id: null,
      subarea_id: null,
      level_id: null,
    };
    result.current.mutate({ userId: "u-1", subject: cleared });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    // La aserción de fondo: el cuerpo llega TAL CUAL. Un hook que omitiera los
    // `null` mandaría `{}` —que también retira— pero uno que los convirtiera en
    // `""` mandaría tres ids inexistentes y recibiría 422.
    expect(apiClient).toHaveBeenCalledWith("/users/u-1", {
      method: "PATCH",
      body: JSON.stringify(cleared),
    });
  });

  it("test_use_assign_user_subject_invalidates_the_users_list_query_on_success", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(ASSIGNED);

    const { useAssignUserSubject } = await import("@/lib/api/useAssignUserSubject");
    const { client, Wrapper } = makeWrapper();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const { result } = renderHook(() => useAssignUserSubject(), { wrapper: Wrapper });

    result.current.mutate({
      userId: "u-1",
      subject: { area_id: "a-tech", subarea_id: null, level_id: "l-tech-2" },
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    // Sin esto la fila sigue mostrando "Sin asignar" después de asignar, y el
    // administrador no tiene forma de saber si funcionó.
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["users"] });
  });

  it("test_use_assign_user_subject_relays_a_403_from_the_assignment_permission", async () => {
    // `PATCH` exige `asignar_area_subarea_nivel`, distinto del permiso del
    // alta: un administrador puede crear usuarios y no poder asignarles acceso.
    const { apiClient, ApiError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiError(403, "Forbidden"));

    const { useAssignUserSubject } = await import("@/lib/api/useAssignUserSubject");
    const { Wrapper } = makeWrapper();
    const { result } = renderHook(() => useAssignUserSubject(), { wrapper: Wrapper });

    result.current.mutate({
      userId: "u-1",
      subject: { area_id: null, subarea_id: null, level_id: null },
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as InstanceType<typeof ApiError>).status).toBe(403);
  });

  it("test_use_assign_user_subject_relays_a_422_from_an_incoherent_subject", async () => {
    // La incoherencia cross-área la verifica el handler contra la base porque
    // ninguna constraint la cubre. La UI ya la vuelve inexpresable, así que este
    // 422 sólo llega si el catálogo quedó rancio — y hay que mostrarlo, no
    // tragarlo.
    const { apiClient, ApiError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(
      new ApiError(422, "the level must belong to the declared area")
    );

    const { useAssignUserSubject } = await import("@/lib/api/useAssignUserSubject");
    const { Wrapper } = makeWrapper();
    const { result } = renderHook(() => useAssignUserSubject(), { wrapper: Wrapper });

    result.current.mutate({
      userId: "u-1",
      subject: { area_id: "a-mkt", subarea_id: null, level_id: "l-tech-2" },
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as InstanceType<typeof ApiError>).status).toBe(422);
  });
});
