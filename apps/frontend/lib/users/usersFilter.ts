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
import type { UserRecord } from "@/types/users";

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
