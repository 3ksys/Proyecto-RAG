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
 *
 * usuarios-invitacion-y-borrado (D9): `invitation` también se copia TAL CUAL, y
 * `invitations_enabled` —que viaja en la MISMA respuesta— se lee con
 * `useInvitationsEnabled`. Los dos hooks comparten clave y `queryFn` y difieren
 * sólo en el `select`, así que no hay un segundo request ni dos cachés que
 * puedan divergir.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ListUsersResponse } from "@/types/api";
import type { UserRecord } from "@/types/users";

/** Lo que la caché de `["users"]` guarda: las filas mapeadas y el flag de envío. */
interface UsersListing {
  users: UserRecord[];
  invitationsEnabled: boolean;
}

const USERS_STALE_TIME_MS = 60 * 1000;

async function fetchUsersListing(): Promise<UsersListing> {
  const response = await apiClient<ListUsersResponse>("/users");
  return {
    users: response.users.map(
      (row): UserRecord => ({
        id: row.id,
        email: row.email,
        display_name: row.display_name,
        status: row.status as UserRecord["status"],
        // Un usuario SIN sujeto se conserva, no se filtra ni se normaliza a
        // `null`: `GET /users` usa `LEFT JOIN` justamente para que aparezca,
        // porque el único que puede asignarle Área y Nivel tiene que verlo.
        subject: row.subject,
        invitation: row.invitation,
      })
    ),
    invitationsEnabled: response.invitations_enabled,
  };
}

export function useUsers() {
  return useQuery<UsersListing, Error, UserRecord[]>({
    queryKey: ["users"],
    queryFn: fetchUsersListing,
    staleTime: USERS_STALE_TIME_MS,
    select: (listing) => listing.users,
  });
}

/**
 * El flag EFECTIVO de envío de invitaciones (`invitations_enabled`). Mientras la
 * lista no cargó, `false`: no se ofrece "Reenviar invitación" sin saber si el
 * backend lo aceptaría.
 */
export function useInvitationsEnabled(): boolean {
  const { data } = useQuery<UsersListing, Error, boolean>({
    queryKey: ["users"],
    queryFn: fetchUsersListing,
    staleTime: USERS_STALE_TIME_MS,
    select: (listing) => listing.invitationsEnabled,
  });
  return data ?? false;
}
