/**
 * useUsers.test.ts — Strict TDD (RED first).
 *
 * TanStack Query hook para `GET /users` — el listado de gestión, gateado con
 * `require_org("crear_editar_desactivar_usuarios")`, así que un llamante sin ese
 * permiso recibe 403 y este hook sólo lo relaya (no hay pre-chequeo del lado
 * del cliente).
 *
 * REESCRITO EN PR3b, Y EL MOTIVO ES UNA LECCIÓN
 * ----------------------------------------------
 * La versión anterior de este archivo construía **a mano** el fixture
 * `{ role: "org_admin", grants: [{...}] }` — la forma de cable de ANTES de PR2b.
 * O sea que era VERDE probando que el mapper copia un campo que producción ya no
 * manda: pasaba por una razón distinta a su nombre, y es la primera instancia de
 * esa clase que aparece en el frontend de este repo.
 *
 * **Un fixture escrito a mano no caduca cuando cambia el contrato.** Las dos
 * defensas que se agregan acá, y ninguna sola alcanza:
 *
 * 1. El fixture está **tipado** como `ListUsersResponse` en vez de pasar por el
 *    `any` de `mockResolvedValueOnce`, así que un campo que salga del contrato
 *    rompe `npm run typecheck`, que es un gate del CI.
 * 2. Y como `types/api.ts` también se mantiene a mano —los dos podrían quedar
 *    rancios JUNTOS—, `tests/unit/lib/usersWireContract.test.ts` compara los
 *    nombres de campo contra los modelos Pydantic REALES. Esa es la aserción que
 *    se rompe cuando el contrato del backend cambia.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { ListUsersResponse, UserSubject } from "@/types/api";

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

const MEMBER_SUBJECT: UserSubject = {
  is_admin: false,
  area_id: "area-tech",
  area_name: "Tecnología",
  subarea_id: "sub-plataforma",
  subarea_name: "Plataforma",
  level_id: "level-2",
  level_number: 2,
  level_alias: "Jefatura",
};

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

describe("useUsers", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_users_fetches_get_users_and_maps_the_subject_verbatim", async () => {
    const { apiClient } = await import("@/lib/api/client");
    // TIPADO, no un objeto libre: es la defensa 1 del docstring.
    const response: ListUsersResponse = {
      users: [
        {
          id: "u-1",
          email: "sofia@tekiio.com",
          display_name: "Sofía Ramírez",
          status: "active",
          subject: MEMBER_SUBJECT,
          invitation: null,
        },
      ],
      invitations_enabled: false,
    };
    vi.mocked(apiClient).mockResolvedValueOnce(response);

    const { useUsers } = await import("@/lib/api/useUsers");
    const { result } = renderHook(() => useUsers(), { wrapper: makeWrapper() });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith("/users");
    expect(result.current.data).toEqual([
      {
        id: "u-1",
        email: "sofia@tekiio.com",
        display_name: "Sofía Ramírez",
        status: "active",
        subject: MEMBER_SUBJECT,
        invitation: null,
      },
    ]);
  });

  it("test_use_users_keeps_a_user_without_a_subject_instead_of_dropping_it", async () => {
    // La razón por la que `GET /users` usa `LEFT JOIN`: un usuario sin sujeto es
    // el estado NORMAL de un alta self-service, y el único que puede asignarle
    // Área y Nivel tiene que poder verlo. Un mapper que filtrara o normalizara
    // ese sujeto a `null` reintroduciría el defecto del lado del cliente.
    const { apiClient } = await import("@/lib/api/client");
    const response: ListUsersResponse = {
      users: [
        {
          id: "u-2",
          email: "sin.acceso@tekiio.com",
          display_name: "Sin Acceso",
          status: "pending",
          subject: EMPTY_SUBJECT,
          invitation: null,
        },
      ],
      invitations_enabled: false,
    };
    vi.mocked(apiClient).mockResolvedValueOnce(response);

    const { useUsers } = await import("@/lib/api/useUsers");
    const { result } = renderHook(() => useUsers(), { wrapper: makeWrapper() });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toHaveLength(1);
    expect(result.current.data?.[0].subject).toEqual(EMPTY_SUBJECT);
  });

  it("test_use_users_maps_no_field_the_wire_response_does_not_carry", async () => {
    // La aserción que habría matado al test vacuo: las claves del `UserRecord`
    // son EXACTAMENTE las que el contrato trae. Un mapper que agregara un campo
    // derivado —una etiqueta ya compuesta, un `role` reconstruido— haría fallar
    // esto, y es lo que se quiere: el label lo compone `subjectLabel`, para que
    // haya UNA sola forma de decir qué es esta persona.
    const { apiClient } = await import("@/lib/api/client");
    const response: ListUsersResponse = {
      users: [
        {
          id: "u-3",
          email: "a@tekiio.com",
          display_name: "A",
          status: "active",
          subject: EMPTY_SUBJECT,
          invitation: null,
        },
      ],
      invitations_enabled: false,
    };
    vi.mocked(apiClient).mockResolvedValueOnce(response);

    const { useUsers } = await import("@/lib/api/useUsers");
    const { result } = renderHook(() => useUsers(), { wrapper: makeWrapper() });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    const record = result.current.data?.[0] ?? {};
    expect(Object.keys(record).sort()).toEqual([
      "display_name",
      "email",
      "id",
      "invitation",
      "status",
      "subject",
    ]);
  });

  it("test_use_users_maps_the_invitation_state_verbatim", async () => {
    // usuarios-invitacion-y-borrado (5.6): el estado de invitación se copia TAL
    // CUAL; la línea de la tabla la compone `invitationLineText`, no el mapper.
    const { apiClient } = await import("@/lib/api/client");
    const invitation = {
      last_sent_at: "2026-10-05T12:00:00Z",
      sends_last_24h: 2,
      last_error: "throttled" as const,
    };
    const response: ListUsersResponse = {
      users: [
        {
          id: "u-4",
          email: "pendiente@tekiio.com",
          display_name: "Pendiente",
          status: "pending",
          subject: EMPTY_SUBJECT,
          invitation,
        },
      ],
      invitations_enabled: true,
    };
    vi.mocked(apiClient).mockResolvedValueOnce(response);

    const { useUsers } = await import("@/lib/api/useUsers");
    const { result } = renderHook(() => useUsers(), { wrapper: makeWrapper() });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.[0].invitation).toEqual(invitation);
  });

  it("test_use_invitations_enabled_reads_the_flag_from_the_same_listing", async () => {
    // `invitations_enabled` viaja en la MISMA respuesta de `GET /users`: un
    // segundo hook sobre la misma clave no hace un segundo request.
    const { apiClient } = await import("@/lib/api/client");
    for (const flag of [true, false]) {
      vi.mocked(apiClient).mockClear();
      const response: ListUsersResponse = { users: [], invitations_enabled: flag };
      vi.mocked(apiClient).mockResolvedValueOnce(response);

      const { useUsers, useInvitationsEnabled } = await import("@/lib/api/useUsers");
      const { result } = renderHook(
        () => ({ users: useUsers(), enabled: useInvitationsEnabled() }),
        { wrapper: makeWrapper() }
      );

      await waitFor(() => expect(result.current.users.isSuccess).toBe(true));
      expect(result.current.enabled, String(flag)).toBe(flag);
      expect(result.current.users.data).toEqual([]);
      expect(apiClient).toHaveBeenCalledTimes(1);
    }
  });

  it("test_use_users_relays_a_403_as_a_query_error: no client-side admin pre-check exists", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiError(403, "Forbidden"));

    const { useUsers } = await import("@/lib/api/useUsers");
    const { result } = renderHook(() => useUsers(), { wrapper: makeWrapper() });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as InstanceType<typeof ApiError>).status).toBe(403);
  });
});
