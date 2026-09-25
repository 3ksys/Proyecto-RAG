/**
 * areasSort.ts — orden puro de la tabla de `/areas` (areas-eliminar-y-ordenar,
 * unidad G1). Misma forma que `lib/sourcesSort.ts`.
 *
 * - Nombre: `Intl.Collator("es", { sensitivity: "base", numeric: true })` —
 *   sin distinguir mayúsculas ni acentos, y "área 2" antes que "Área 10".
 * - Subáreas: por cantidad (`subareas.length`).
 * - Estado de conexión: por `folders_linked_count`, la misma cantidad que
 *   muestra la columna.
 *
 * Todo empate se desempata por Nombre ASCENDENTE, en las dos direcciones (el
 * signo de la dirección se aplica sólo al criterio primario), y como último
 * desempate por `id`: dos nombres iguales en `base` ("Ventas"/"ventas") no
 * deben saltar de lugar entre renders.
 *
 * Devuelve SIEMPRE un array nuevo; la entrada no se muta (viene de la caché de
 * TanStack).
 *
 * Spec: areas-folders-levels §la-lista-de-areas-se-ordena-por-cualquier-columna.
 */

import type { Area } from "@/types/api";

export const AREAS_COLLATOR = new Intl.Collator("es", { sensitivity: "base", numeric: true });

export type AreaSortKey = "name" | "subareas" | "connection";

export type AreaSortDirection = "asc" | "desc";

export interface AreasSortState {
  key: AreaSortKey;
  direction: AreaSortDirection;
}

/** Al entrar a `/areas`: Nombre ascendente. No se persiste entre visitas. */
export const DEFAULT_AREAS_SORT: AreasSortState = { key: "name", direction: "asc" };

function comparePrimary(a: Area, b: Area, key: AreaSortKey): number {
  switch (key) {
    case "name":
      return AREAS_COLLATOR.compare(a.name, b.name);
    case "subareas":
      return a.subareas.length - b.subareas.length;
    case "connection":
      return a.folders_linked_count - b.folders_linked_count;
  }
}

export function sortAreas(areas: readonly Area[], sort: AreasSortState): Area[] {
  const sign = sort.direction === "desc" ? -1 : 1;

  return [...areas].sort((a, b) => {
    const primary = comparePrimary(a, b, sort.key) * sign;
    if (primary !== 0) return primary;

    const byName = AREAS_COLLATOR.compare(a.name, b.name);
    if (byName !== 0) return byName;

    if (a.id === b.id) return 0;
    return a.id < b.id ? -1 : 1;
  });
}

/**
 * Dos estados: la columna activa alterna ascendente/descendente; otra columna
 * arranca ascendente. No hay "sin orden" — el orden del servidor coincide con
 * Nombre ascendente, así que no haría falta volver a él.
 */
export function toggleAreasSort(state: AreasSortState, key: AreaSortKey): AreasSortState {
  if (state.key === key) {
    return { key, direction: state.direction === "asc" ? "desc" : "asc" };
  }
  return { key, direction: "asc" };
}
