/**
 * driveSyncEventCopy.ts — la copia en español de los 26 eventos de la bitácora.
 *
 * drive-sync-event-log, unidad 1.5. Es el **pie 4** de los cuatro mecanismos que
 * el requirement `vocabulario-cerrado-de-eventos-verificado-en-tres-capas` exige,
 * y el único cuyo verificador es el **typecheck**.
 *
 * EL VERIFICADOR ES `npm run typecheck`, NO UN TEST DE VITEST
 * -----------------------------------------------------------
 * `Record<DriveSyncEventCode, string>` con una clave borrada **no compila**, y
 * eso es lo que lo hace un mecanismo: `DriveSyncEventCode` es una unión literal
 * y no `string`, así que el mapa no puede quedar corto. Un test de runtime
 * **nunca vería** un `Record` incompleto — los tipos de TypeScript se borran al
 * compilar, así que en tiempo de ejecución no existe nada contra qué comparar
 * salvo una lista de códigos escrita a mano, que es justamente el dato que el
 * mapa ya tiene y que se pondría rancio con él. Agregar acá un test de vitest
 * reintroduciría esa vacuidad, y este repo ya cazó tres tests que pasaban con la
 * implementación correcta Y con la incorrecta.
 *
 * Lo que este mapa **no** protege, dicho explícitamente: que un código agregado
 * en Python llegue a la unión TS. Esa es la otra mitad, y la cubre
 * `tests/unit/lib/driveSyncEventsWireContract.test.ts` leyendo el módulo Python.
 * Los dos pies son independientes a propósito.
 *
 * IDIOMA. Identificadores en inglés snake_case, copy en español — misma regla que
 * `syncStatus.ts`. El español es la **etiqueta accesible** que lee el Admin de
 * Tekiio, nunca el valor serializado.
 *
 * TONO. Cada etiqueta dice **qué pasó con el archivo**, en pasado y sin jerga de
 * implementación: la bitácora la lee un Admin para decidir si tiene que hacer
 * algo, no un desarrollador leyendo logs.
 */

import type { DriveSyncEventCode } from "@/types/api";

/**
 * La etiqueta accesible de cada uno de los 26 códigos.
 *
 * El orden es el de las familias del spec —descubrimiento, carpeta, despacho,
 * gobierno, fallo terminal, chunks— y se mantiene igual al de la tupla de Python
 * y al de la unión de `types/api.ts` para que las tres se puedan diffear de a
 * pares.
 */
export const EVENT_COPY: Record<DriveSyncEventCode, string> = {
  // Descubrimiento
  discovered_initial: "Detectada en el listado inicial de la carpeta",
  discovered_feed: "Detectada por un cambio en Drive",
  unattributed: "Fuera de toda carpeta vinculada: no se sincroniza",
  tombstoned_skipped: "Ignorada: la borró una persona desde la plataforma",
  // Carpeta
  folder_listing: "Listando la carpeta por primera vez",
  folder_active: "Carpeta activa: el listado inicial terminó",
  folder_listing_failed: "Falló el listado inicial de la carpeta",
  folder_deferred_lock: "Sincronización postergada: la carpeta ya estaba en proceso",
  // Despacho
  dispatched: "Enviada a ingesta",
  skipped_same_hash: "Sin cambios en el contenido: no se reingesta",
  repoint_failed: "No se pudo reapuntar la fuente existente",
  name_collision: "Nombre repetido en la colección: se renombró",
  budget_starved: "Cola llena: queda pendiente para la próxima corrida",
  // Gobierno
  suspended: "Suspendida: la movieron de carpeta, espera acción humana",
  lifted: "Suspensión levantada: volvió a una carpeta vinculada",
  removed_in_drive: "Eliminada en Drive: se conserva la copia",
  access_lost: "Se perdió el acceso al archivo en Drive",
  undetermined: "Drive no contestó: la decisión queda para la próxima corrida",
  cursor_held: "Cursor retenido: la próxima corrida vuelve a ver los cambios",
  cut_deferred_in_flight: "Baja postergada: la ingesta todavía no terminó",
  // Fallo terminal
  fetch_failed: "No se pudo descargar el contenido desde Drive",
  export_unsupported: "Formato de Google no exportable: no se puede ingerir",
  too_large: "Supera el tamaño máximo admitido",
  change_isolated:
    "Cambio omitido: no se pudo atribuir a una colección; se reintenta con su próximo cambio en Drive",
  // Chunks
  chunks_archived: "Fragmentos archivados: sale de las búsquedas",
  chunks_purged: "Fragmentos purgados del índice de búsqueda",
};
