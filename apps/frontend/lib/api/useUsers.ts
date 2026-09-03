/**
 * useUsers.ts — TanStack Query hook para `GET /users`.
 *
 * El listado de gestión — `require_org("crear_editar_desactivar_usuarios")` en
 * el backend, así que un llamante sin ese permiso recibe 403. No hay
 * pre-chequeo del lado del cliente: `GET /me` no expone hoy la marca de
 * administrador de forma utilizable para esconder la pantalla de antemano, así
 * que el 403 se relaya como error de la query y lo renderiza la página
 * (`app/(app)/users/page.tsx`).
 *
 * PR3b — MAPEA `subject`, NO `role`
 * ----------------------------------
 * La versión anterior hacía `role: row.role as UserRecord["role"]` contra un
 * campo que `UserManagementItem` dejó de emitir en PR2b. El `as` es lo que hizo
 * que el typecheck no dijera nada: `undefined` casteado a `UserRole | "none"`
 * pasa, y `UserTableRow` renderizaba `ROLE_LABELS[undefined]` → celda vacía.
 * **Ningún gate lo vio, y su test era verde contra un fixture escrito a mano
 * con la forma anterior.** Por eso este mapper ya no castea nada.
 *
 * El `subject` se copia TAL CUAL, sin componer ninguna etiqueta: la etiqueta la
 * produce `subjectLabel` (`lib/users/userSubject.ts`) en un solo lugar. Un
 * mapper que devolviera además un `label` daría dos fuentes para el mismo
 * hecho, y `useUsers.test.ts` asevera las claves EXACTAS del resultado para que
 * agregar una rompa.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ListUsersResponse } from "@/types/api";
import type { UserRecord } from "@/types/users";

export function useUsers() {
  return useQuery<UserRecord[], Error>({
    queryKey: ["users"],
    queryFn: async () => {
      const response = await apiClient<ListUsersResponse>("/users");
      return response.users.map(
        (row): UserRecord => ({
          id: row.id,
          email: row.email,
          display_name: row.display_name,
          status: row.status as UserRecord["status"],
          // Un usuario SIN sujeto se conserva, no se filtra ni se normaliza a
          // `null`: `GET /users` usa `LEFT JOIN` justamente para que aparezca,
          // porque el único que puede asignarle Área y Nivel tiene que verlo.
          subject: row.subject,
        })
      );
    },
    staleTime: 60 * 1000,
  });
}
