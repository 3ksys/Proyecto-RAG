/**
 * usersSort.ts — orden puro del lado del cliente y estado de vista (búsqueda +
 * orden) de la tabla "Usuarios" (P-10).
 *
 * Mismo contrato que `lib/sourcesSort.ts` y por la misma razón: `GET /users`
 * trae la lista COMPLETA en una sola respuesta (sin paginar, sin ordenar por
 * parámetro), así que el comparador ve todo el dataset y un encabezado nunca
 * promete un orden sobre filas que no llegaron.
 *
 * DECISIONES
 * ----------
 * - Acceso y Estado se ordenan por la ETIQUETA VISIBLE ("Administrador",
 *   "Tecnología — Nivel 2", "Sin asignar"; "Activo", "Inactivo", "Pendiente"),
 *   no por el valor crudo: un orden que la pantalla contradice se lee como bug.
 *   La etiqueta de Estado se INYECTA (`UserLabelResolvers`) porque vive en
 *   `UserStatusPill`, un componente, y ningún archivo de `lib/` importa de
 *   `components/`. La del sujeto (`subjectLabel`) ya vive en `lib/`.
 * - Tres estados por columna (asc → desc → sin orden), igual que `/sources`.
 *   Sin orden es el orden de llegada (`ORDER BY u.email` en
 *   `api/routers/users.py`): la tabla sin tocar se ve exactamente como antes.
 * - Desempate por nombre ascendente, que NO se invierte con la dirección.
 *
 * Spec requirement: la-tabla-de-usuarios-se-busca-y-se-ordena-sobre-el-dataset-completo
 */

import { SOURCES_COLLATOR } from "@/lib/sourcesSort";
import { subjectLabel } from "@/lib/users/userSubject";
import type { UserRecord, UserStatus } from "@/types/users";

/** El MISMO collator `es` numérico de `/sources`: una sola regla de orden de texto en la app. */
const COLLATOR = SOURCES_COLLATOR;

export interface UserLabelResolvers {
  statusLabel: (status: UserStatus) => string;
}

export type UserSortKey = "display_name" | "email" | "subject" | "status";

export type SortDirection = "asc" | "desc";

/** Las cuatro columnas de datos. "Acciones" no es dato y no se ordena. */
export const SORTABLE_USER_COLUMNS: readonly UserSortKey[] = [
  "display_name",
  "email",
  "subject",
  "status",
];

export interface UsersViewState {
  /** El buscador general; ver `filterUsersBySearch`. */
  search: string;
  /** `null` = sin orden; la tabla dibuja el orden de llegada. */
  sortKey: UserSortKey | null;
  sortDirection: SortDirection;
}

export const DEFAULT_USERS_VIEW: UsersViewState = {
  search: "",
  sortKey: null,
  sortDirection: "asc",
};

function sortText(user: UserRecord, sortKey: UserSortKey, labels: UserLabelResolvers): string {
  switch (sortKey) {
    case "display_name":
      return user.display_name;
    case "email":
      return user.email;
    case "subject":
      return subjectLabel(user.subject);
    case "status":
      return labels.statusLabel(user.status);
  }
}

/**
 * Devuelve un array NUEVO ordenado por `sortKey`; nunca ordena el del llamante.
 * Total: lista vacía y `sortKey` nulo devuelven normalmente.
 */
export function sortUsers<T extends UserRecord>(
  users: T[],
  sortKey: UserSortKey | null,
  direction: SortDirection,
  labels: UserLabelResolvers
): T[] {
  const rows = [...users];
  if (sortKey === null) return rows;

  const sign = direction === "desc" ? -1 : 1;
  return rows.sort((a, b) => {
    const primary =
      COLLATOR.compare(sortText(a, sortKey, labels), sortText(b, sortKey, labels)) * sign;
    if (primary !== 0) return primary;
    return COLLATOR.compare(a.display_name, b.display_name);
  });
}

/**
 * La transición del control de orden: asc → desc → sin orden sobre la MISMA
 * columna; otra columna arranca en asc. La búsqueda se conserva.
 */
export function toggleUsersSort(view: UsersViewState, sortKey: UserSortKey): UsersViewState {
  if (view.sortKey === sortKey) {
    if (view.sortDirection === "asc") return { ...view, sortDirection: "desc" };
    return { ...view, sortKey: null, sortDirection: "asc" };
  }
  return { ...view, sortKey, sortDirection: "asc" };
}
