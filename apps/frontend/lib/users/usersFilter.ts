/**
 * usersFilter.ts — filtrado puro por SUJETO para la tabla "Usuarios".
 *
 * `GET /users` no tiene ningún query param de filtrado, así que el filtro vive
 * del lado del cliente sobre la lista ya traída (`useUsers`), misma forma que
 * `lib/sourcesFilter.ts`: puro y total — ninguna entrada, ni la lista vacía,
 * tira ni devuelve `undefined`.
 *
 * PR3b: `filterUsersByRole` MURIÓ CON EL ENUM, Y NO ES UN RENOMBRE
 * ----------------------------------------------------------------
 * El eje viejo era UN valor ordenado por usuario. El nuevo es una disyunción de
 * tres estados —Administrador, Miembro de un Área concreta, o **sin asignar**—
 * y ese tercero es un valor FILTRABLE que antes no existía: `role: "none"` sólo
 * aparecía bajo "Todos". Es el filtro que la pantalla más necesita, porque es
 * la lista de trabajo del administrador: a quién le falta acceso.
 *
 * Las opciones del filtro las deriva `subjectFilterOptions` de las filas
 * cargadas, y es correcto. Las opciones ASIGNABLES del alta no —salen de
 * `GET /areas`—: ver `lib/users/userSubject.ts`.
 */

import { normalizeSearchText } from "@/lib/textSearch";
import { subjectLabel, subjectState } from "@/lib/users/userSubject";
import type { UserLabelResolvers } from "@/lib/users/usersSort";
import type { SubjectFilterValue } from "@/lib/users/userSubject";
import type { UserRecord, UserStatus } from "@/types/users";

export function filterUsersBySubject(
  users: UserRecord[],
  filter: SubjectFilterValue
): UserRecord[] {
  if (filter === "all") return users;
  if (filter === "admin") {
    return users.filter((user) => subjectState(user.subject) === "admin");
  }
  if (filter === "unassigned") {
    return users.filter((user) => subjectState(user.subject) === "unassigned");
  }

  // `area:<uuid>` — se compara el ID y NO el nombre: dos Áreas pueden llamarse
  // parecido, y filtrar por nombre mezclaría gente de organigramas distintos.
  // El `subjectState === "member"` no es redundante con `area_id`: un Admin
  // tiene los cinco campos de área en `null`, pero una fila con Sub-área y sin
  // Nivel DERIVA un `area_id` en `GET /users` (`COALESCE(lv.area_id, sa.area_id)`)
  // sin tener ningún grant — devolverla bajo un filtro de Área afirmaría un
  // acceso que no existe.
  const areaId = filter.slice("area:".length);
  return users.filter(
    (user) => subjectState(user.subject) === "member" && user.subject.area_id === areaId
  );
}


/**
 * P-10 — el buscador general. True cuando el término aparece DENTRO de una de
 * las celdas de texto que la fila muestra: Nombre, Email, Acceso (la etiqueta
 * del sujeto) y Estado (la etiqueta visible).
 *
 * Por celda, nunca sobre un texto concatenado: unir los campos dejaría que un
 * término cruce el borde entre dos columnas y matchee algo que no se ve en
 * ningún lado. Los valores crudos (`pending`, el `area_id`) no se buscan: no
 * aparecen en pantalla. Mayúsculas y acentos se pliegan con
 * `normalizeSearchText` (`lib/textSearch.ts`), el único normalizador.
 *
 * Total y pura: un término vacío o de solo espacios devuelve la lista entera.
 */
export function filterUsersBySearch<T extends UserRecord>(
  users: T[],
  query: string,
  labels: UserLabelResolvers
): T[] {
  const needle = normalizeSearchText(query);
  if (needle === "") return users;

  return users.filter((user) =>
    [user.display_name, user.email, subjectLabel(user.subject), labels.statusLabel(user.status)].some(
      (cell) => normalizeSearchText(cell).includes(needle)
    )
  );
}

/**
 * RELIABILITY-002 — EL FILTRO "ESTADO"
 * ------------------------------------
 * El buscador es texto libre y matchea por subcadena, así que "activo" también
 * trae las filas "Inactivo". Es lo esperable en un buscador y no se cambia; lo
 * que faltaba era una forma de AISLAR un estado, y ésa es este filtro.
 *
 * Compara el VALOR (`active`, `pending`, `inactive`) por igualdad exacta. Nunca
 * por subcadena, ni de la etiqueta ni del valor: "Activo" está dentro de
 * "Inactivo" y `"active"` está dentro de `"inactive"`.
 */

/** El valor del filtro "Estado": `"all"` o un `UserStatus` exacto. */
export type UserStatusFilterValue = "all" | UserStatus;

export interface UserStatusFilterOption {
  value: UserStatusFilterValue;
  label: string;
}

/** La opción "sin filtro" del dropdown "Estado". */
export const USER_STATUS_FILTER_ALL_LABEL = "Todos los estados";

/**
 * El orden del dropdown. `satisfies Record<UserStatus, number>` lo vuelve
 * exhaustivo en compilación: un `UserStatus` nuevo que no figure acá es un
 * error de tipos, no una opción que falta en silencio.
 */
const USER_STATUS_FILTER_ORDER = {
  active: 0,
  pending: 1,
  inactive: 2,
} satisfies Record<UserStatus, number>;

/** Total y pura: `"all"` devuelve la lista entera. */
export function filterUsersByStatus<T extends UserRecord>(
  users: T[],
  filter: UserStatusFilterValue
): T[] {
  if (filter === "all") return users;
  return users.filter((user) => user.status === filter);
}

/**
 * Las opciones del dropdown "Estado". A diferencia de "Acceso" NO se derivan de
 * las filas: es un conjunto CERRADO de tres valores, y ofrecer uno que ninguna
 * fila tiene dice "no hay ninguno", no fabrica un filtro imposible.
 *
 * Las etiquetas se INYECTAN —las mismas `getUserStatusConfig` que pinta el
 * `UserStatusPill` de la fila—, porque `lib/` no importa de `components/`.
 */
export function userStatusFilterOptions(labels: UserLabelResolvers): UserStatusFilterOption[] {
  const statuses = (Object.keys(USER_STATUS_FILTER_ORDER) as UserStatus[]).sort(
    (a, b) => USER_STATUS_FILTER_ORDER[a] - USER_STATUS_FILTER_ORDER[b]
  );
  return [
    { value: "all", label: USER_STATUS_FILTER_ALL_LABEL },
    ...statuses.map((status) => ({ value: status, label: labels.statusLabel(status) })),
  ];
}
