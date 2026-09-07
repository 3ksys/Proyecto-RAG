/**
 * areasFilter.ts — filtrado puro por NOMBRE (buscador) y por ESTADO DE
 * CONEXIÓN DE CARPETAS para la pantalla de lista de Áreas (PR6-A-FE, unidad
 * A-FE.1, Figma frame `2411:33336`).
 *
 * `GET /areas` no tiene ningún query param de filtrado —igual que `GET
 * /users`—, así que el filtro vive del lado del cliente sobre la lista ya
 * traída (`useAreas`). Puro y total: ninguna entrada, ni la lista vacía, tira
 * ni devuelve `undefined`.
 *
 * `folders_linked_count` (0-3) es el dato agregado que
 * `get-areas-catalogo-asignable-con-niveles-y-subareas` agrega (api-endpoints,
 * PR6-A-BE): 3 = "Completa", 0 = "Sin vincular", 1-2 = "Parcial".
 */

import type { Area } from "@/types/api";

export type ConnectionStatusFilter = "all" | "complete" | "partial" | "none";

export function connectionStatus(area: Area): "complete" | "partial" | "none" {
  if (area.folders_linked_count >= 3) return "complete";
  if (area.folders_linked_count <= 0) return "none";
  return "partial";
}

export function connectionStatusLabel(area: Area): string {
  return `${area.folders_linked_count} de 3`;
}

export function filterAreasByConnectionStatus(
  areas: Area[],
  filter: ConnectionStatusFilter
): Area[] {
  if (filter === "all") return areas;
  return areas.filter((area) => connectionStatus(area) === filter);
}

/** Búsqueda por nombre, case-insensitive, sobre el nombre del Área. */
export function filterAreasBySearchTerm(areas: Area[], term: string): Area[] {
  const trimmed = term.trim().toLowerCase();
  if (trimmed.length === 0) return areas;
  return areas.filter((area) => area.name.toLowerCase().includes(trimmed));
}
