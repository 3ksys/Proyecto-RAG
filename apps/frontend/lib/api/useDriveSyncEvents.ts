/**
 * useDriveSyncEvents — TanStack Query hook para
 * `GET /drive-sync-events?collection_id=a&collection_id=b`, la bitácora de
 * sincronización de Drive de UNA SELECCIÓN de colecciones. Lectura pura,
 * paginada por keyset, con una sola secuencia `(occurred_at, seq)` sobre toda la
 * selección.
 *
 * LA SELECCIÓN VIAJA COMO LISTA EXPLÍCITA (design D3). "Todas" la resuelve la
 * página contra las vinculadas antes de llegar acá; el servidor nunca interpreta
 * un marcador. Los ids se ORDENAN para la URL y para la clave de caché, así que
 * el mismo conjunto en otro orden es la misma consulta. `enabled` exige
 * `0 < n ≤ 50`: vacía, el servidor contesta 403; por encima del tope, 422.
 *
 * SIN `placeholderData`. Con una clave nueva `data` vuelve a `undefined`, así que
 * la página de la selección ANTERIOR nunca se pinta bajo la actual mientras la
 * nueva viaja (`test_drive_sync_log_never_paints_the_page_of_a_previous_selection`).
 *
 * ESTE ES EL ÚNICO ARCHIVO DE LA PANTALLA QUE HABLA HTTP. `components/` y
 * `app/` tienen prohibido importar `lib/api/client`, incluso type-only
 * (`test_drive_sync_log_screen_does_not_import_the_http_client`), así que la
 * página compone este hook y recibe datos ya tipados.
 *
 * FRESCURA POR POLLING, NUNCA POR NAVEGACIÓN NI POR `onSuccess` (D15). Los dos
 * modos de falla prohibidos están MEDIDOS en este repo: un `<Link>` a la URL en
 * la que ya se está no produce cambio de estado (bug de "Nueva consulta",
 * reportado dos veces), y el `onSuccess` de nivel hook de TanStack sobrevive al
 * desmontaje (costó un CRITICAL). De ahí las dos consecuencias de este módulo:
 *   1. `refetchInterval` + `refetchOnWindowFocus`, verificados con TIMERS
 *      FALSOS — sin ellos el test pasaría con y sin intervalo, que es un test
 *      que no puede fallar.
 *   2. CERO mutaciones acá dentro. Sin mutación no hay `onSuccess` de nivel
 *      hook que pueda resolver después del desmontaje.
 * El botón "Actualizar" de la pantalla usa el `refetch()` que devuelve este
 * hook; no hace falta nada más en este módulo.
 *
 * EL CURSOR ES OPACO Y VIAJA TAL CUAL. `next_cursor` es una codificación de
 * `(occurred_at, seq)` que el servidor emite y valida; el cliente lo devuelve
 * sin tocarlo en `before`. Se arma con `URLSearchParams` justamente para que el
 * escapado no dependa de que alguien se acuerde: un cursor concatenado a mano
 * produce una URL distinta, y el servidor contesta 422 en vez de degradar a la
 * primera página.
 *
 * NO HAY TOTAL, y por eso la clave de caché lleva el cursor: cada página del
 * keyset es su propia entrada. `GET` no devuelve `COUNT(*)` —es justo la
 * consulta que se degrada sobre una tabla sin retención— así que la pantalla
 * pagina con "más antiguos"/"volver a los más recientes", nunca con "1 - 50
 * de N".
 *
 * Spec: `get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset`,
 *       `la-frescura-es-por-polling-o-boton-nunca-por-navegacion-ni-onSuccess`.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { DriveSyncEventPage } from "@/types/api";

/**
 * 30 s. El barrido de Drive corre en minutos, así que un intervalo más corto
 * pagaría requests sin cambiar lo que se ve; uno más largo haría que un Admin
 * mirando la pantalla durante una corrida creyera que no pasa nada.
 */
export const DRIVE_SYNC_EVENTS_POLL_INTERVAL_MS = 30_000;

/** El default del endpoint, repetido acá para que la URL sea explícita. */
export const DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE = 50;

/** Las opciones de tamaño de página. Todas por debajo del techo duro del endpoint. */
export const DRIVE_SYNC_EVENTS_PAGE_SIZE_OPTIONS = [25, 50, 100] as const;

/**
 * El tope del endpoint (`COLLECTION_IDS_MAX` del esquema), repetido acá con el
 * mismo criterio que `DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE`: por encima, el
 * servidor contesta 422, así que la query ni se habilita y la página lo dice.
 */
export const DRIVE_SYNC_EVENTS_MAX_COLLECTIONS = 50;

export interface UseDriveSyncEventsArgs {
  /**
   * Los ids RESUELTOS de la selección. Vacía o con más de
   * `DRIVE_SYNC_EVENTS_MAX_COLLECTIONS` deja la query deshabilitada.
   */
  collectionIds: readonly string[];
  /** Cursor OPACO de continuación; se manda tal cual en `before`. */
  cursor?: string | null;
  /** Filtro por identificador de archivo de Drive; lo resuelve el servidor. */
  fileId?: string | null;
  limit?: number;
  /**
   * Pide EL OTRO BUCKET: los eventos sin colección. Tres de los 25 códigos se
   * emiten con `collection_id` nulo porque no tienen colección a la que
   * pertenecer —`unattributed` (un archivo fuera de toda carpeta vinculada),
   * `cursor_held` y `budget_starved` (los dos por unidad de Drive)— y en SQL
   * una igualdad contra NULL NUNCA es verdadera: sin este parámetro el listado
   * de la selección no puede devolver ninguno de los tres, jamás. El bucket es
   * de la organización y no depende de la selección, pero la selección igual se
   * autoriza completa.
   *
   * Es un bucket APARTE y no un `OR` en el servidor por dos motivos medidos:
   * el `OR` resigna el índice del listado (1116 buffers contra 5) y pondría
   * eventos de archivos que no son de ninguna colección en la primera página
   * de TODAS.
   */
  unattributed?: boolean;
}

/**
 * La clave de caché. Lleva el cursor y el filtro porque cada combinación es una
 * página distinta del keyset: compartir clave entre cursores haría que "más
 * antiguos" pintara la página anterior hasta que la request resolviera.
 */
export function driveSyncEventsQueryKey(args: UseDriveSyncEventsArgs) {
  return [
    "drive-sync-events",
    sortedIds(args.collectionIds),
    args.cursor ?? null,
    args.fileId ?? null,
    args.limit ?? DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE,
    args.unattributed ?? false,
  ] as const;
}

/** El mismo conjunto en cualquier orden da la misma URL y la misma clave. */
function sortedIds(ids: readonly string[]): string[] {
  return [...ids].sort();
}

/** `0 < n ≤ 50`: la única forma de la selección que el servidor contesta con 200. */
export function isRequestableSelection(ids: readonly string[]): boolean {
  return ids.length > 0 && ids.length <= DRIVE_SYNC_EVENTS_MAX_COLLECTIONS;
}

function buildPath(args: UseDriveSyncEventsArgs): string {
  const params = new URLSearchParams();
  for (const id of sortedIds(args.collectionIds)) params.append("collection_id", id);
  params.set("limit", String(args.limit ?? DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE));
  if (args.cursor) params.set("before", args.cursor);
  if (args.fileId) params.set("file_id", args.fileId);
  // Sólo cuando se pide: el default del endpoint ya es el listado de la
  // selección, y un `unattributed=false` explícito sería una URL distinta para
  // exactamente la misma consulta.
  if (args.unattributed) params.set("unattributed", "true");
  return `/drive-sync-events?${params.toString()}`;
}

/**
 * useDriveSyncEvents — una página keyset de la bitácora de una selección.
 *
 * @returns el resultado de TanStack Query con `data: DriveSyncEventPage` y el
 * `refetch()` que el botón "Actualizar" de la pantalla dispara.
 */
export function useDriveSyncEvents(args: UseDriveSyncEventsArgs) {
  return useQuery<DriveSyncEventPage, Error>({
    queryKey: driveSyncEventsQueryKey(args),
    queryFn: async () => apiClient<DriveSyncEventPage>(buildPath(args)),
    enabled: isRequestableSelection(args.collectionIds),
    refetchInterval: DRIVE_SYNC_EVENTS_POLL_INTERVAL_MS,
    refetchOnWindowFocus: true,
  });
}
