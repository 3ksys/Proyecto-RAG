/**
 * DriveSyncEventsTable.tsx — Pure presentation molecule. drive-sync-event-log,
 * unidades 6.3 / 6.5 / 6.7 / 6.11.
 *
 * Copia la FORMA de `SourcesTable.tsx`, no su código: `COLUMNS` como tabla de
 * datos que genera las DOS filas de encabezado desde una sola lista, y la fila
 * de filtros con `<td>` en vez de `<th>` para no duplicar cada `columnheader`
 * en el árbol de accesibilidad.
 *
 * LO QUE **NO** SE COPIÓ, Y POR QUÉ. `SourcesTable` tiene un `SortControl` —un
 * `<button>` real dentro del `<th>`— porque su pantalla ordena en el cliente
 * sobre el set completo. Acá el orden lo fija el índice keyset del servidor
 * (`occurred_at DESC, seq DESC`) y `GET /drive-sync-events`
 * **no acepta ningún parámetro de orden**: un botón de orden anunciaría una
 * capacidad que no existe, que es exactamente el criterio con el que las
 * columnas "Proyecto" y "Sincronización" de `SourcesTable` no llevan control.
 * Lo que sí queda es el `aria-sort="descending"` de "Momento", que declara un
 * hecho verdadero y estable de la tabla. Desviación declarada en
 * `apply-progress.md`.
 *
 * EL ÚNICO FILTRO ES "Archivo", Y ES DEL SERVIDOR. El endpoint acepta `file_id`
 * y nada más: la celda muestra el NOMBRE (`file_name`), pero el filtro sigue
 * siendo por ID de Drive, que por eso queda visible como línea secundaria. Un filtro de severidad o de código tendría que correr sobre la
 * página ya cortada, así que diría "3 errores" cuando el servidor tiene 300: un
 * control que miente sin fallar nunca. Por eso hay una sola celda de filtro.
 *
 * `bg-background` VA ESCRITO EN EL TAG DEL `<input>`, no en `CONTROL_CLASSES`.
 * `tests/unit/native-control-themed-background.test.ts` es un escaneo TEXTUAL
 * del tag de apertura: un `bg-*` escondido detrás de una constante compartida
 * es invisible para el guard, y el control quedaría con la caja blanca del
 * user-agent sobre una pantalla oscura. Es la misma nota que lleva
 * `SourcesTable.tsx` y por el mismo motivo.
 *
 * SEGURIDAD DE RENDER. `file_name`, `message` y `payload` traen nombres de
 * archivo de Drive, o sea entrada de un tercero. Se renderizan como TEXTO por React; en esta
 * pantalla no hay ningún `dangerouslySetInnerHTML` y `test_drive_sync_log_
 * screen_uses_no_dangerously_set_inner_html` lo fija sobre los cuatro archivos.
 *
 * PURE: sin hooks, sin lecturas de store, sin llamadas HTTP.
 *
 * Spec: `la-pantalla-es-una-sola-tabla-de-eventos-de-archivo`,
 *       `la-pantalla-cumple-los-guards-transversales-del-frontend`.
 */

import { Table, TableHeader, TableBody, TableRow, TableHead } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { Spinner } from "@/components/atoms/Spinner";
import { EVENT_COPY } from "@/lib/driveSyncEventCopy";
import type { DriveSyncEvent, DriveSyncEventSeverity } from "@/types/api";

// ---------------------------------------------------------------------------
// Tabla de columnas — la única fuente de las DOS filas de encabezado
// ---------------------------------------------------------------------------

/** Qué control, si alguno, renderiza la celda de filtro de la columna. */
type ColumnFilterKind = "none" | "file";

interface EventColumnDef {
  label: string;
  filter: ColumnFilterKind;
  /**
   * `"descending"` sólo en la columna cuyo orden el servidor garantiza.
   * `undefined` en las demás: emitir `"none"` anunciaría "ordenable, apenas no
   * activa", que es lo contrario de la verdad — misma regla que `ariaSortFor`
   * en `SortHeaderButton.tsx`.
   */
  ariaSort?: "descending";
  className: string;
}

const LEFT_ALIGNED = "px-4 py-[18px] text-left text-sm";

const COLUMNS: EventColumnDef[] = [
  { label: "Momento", filter: "none", ariaSort: "descending", className: `w-[170px] ${LEFT_ALIGNED}` },
  // El único filtro que el servidor sabe resolver.
  { label: "Archivo", filter: "file", className: `w-[220px] ${LEFT_ALIGNED}` },
  // Con varias colecciones seleccionadas, es lo único que dice de cuál viene cada
  // fila; y `unattributed` (evento sin colección) es la excepción que hay que poder ver.
  { label: "Colección", filter: "none", className: `w-[180px] ${LEFT_ALIGNED}` },
  { label: "Evento", filter: "none", className: LEFT_ALIGNED },
  { label: "Severidad", filter: "none", className: `w-[130px] ${LEFT_ALIGNED}` },
  { label: "Mensaje", filter: "none", className: LEFT_ALIGNED },
];

/**
 * Geometría y tipografía del control de filtro. El FONDO queda deliberadamente
 * fuera de esta constante — ver la nota del docstring del módulo.
 */
const CONTROL_CLASSES =
  "rounded-md border border-input px-2 py-1 text-sm font-normal text-foreground focus:border-ring focus:outline-none focus:ring-1 focus:ring-ring";

// ---------------------------------------------------------------------------
// Copy de severidad
// ---------------------------------------------------------------------------

/**
 * La etiqueta VISIBLE de cada severidad. `Record<DriveSyncEventSeverity, …>`
 * con una clave de menos no compila, igual que `EVENT_COPY`.
 *
 * Es texto renderizado, nunca un `aria-label`: el requirement pide que la
 * severidad se distinga "por algo más que el color", y una etiqueta que sólo
 * lee un lector de pantalla deja al color como único canal para quien mira.
 */
const SEVERITY_LABELS: Record<DriveSyncEventSeverity, string> = {
  info: "Información",
  warning: "Advertencia",
  error: "Error",
};

/** El color acompaña al texto; nunca lo reemplaza. */
const SEVERITY_VARIANTS: Record<
  DriveSyncEventSeverity,
  "outline" | "secondary" | "destructive"
> = {
  info: "outline",
  warning: "secondary",
  error: "destructive",
};

// ---------------------------------------------------------------------------
// Formato del momento
// ---------------------------------------------------------------------------

function pad2(value: number): string {
  return value.toString().padStart(2, "0");
}

/**
 * `DD/MM/AAAA HH:MM` en UTC. Métodos UTC y no locales, misma razón que
 * `LastUpdatedLabel.tsx`: el resultado no puede depender de la zona horaria de
 * quien corre el test ni del servidor que sirvió el bundle.
 */
export function formatEventMoment(occurredAt: string): string {
  const date = new Date(occurredAt);
  const day = `${pad2(date.getUTCDate())}/${pad2(date.getUTCMonth() + 1)}/${date.getUTCFullYear()}`;
  return `${day} ${pad2(date.getUTCHours())}:${pad2(date.getUTCMinutes())}`;
}

/**
 * Las claves de payload que la línea de Mensaje NO repite: `file_name` ya está
 * en su propia columna.
 */
const PAYLOAD_KEYS_SHOWN_ELSEWHERE = new Set(["file_name"]);

/**
 * El payload como texto plano `clave: valor`, sin las claves que ya tienen
 * columna; `""` si no queda ninguna. Los valores se pasan por
 * `String(...)`/`JSON.stringify` y se renderizan como hijos de React, así que
 * un nombre de archivo con markup sale escapado.
 */
function formatPayload(payload: Record<string, unknown>): string {
  return Object.entries(payload)
    .filter(([key]) => !PAYLOAD_KEYS_SHOWN_ELSEWHERE.has(key))
    .map(([key, value]) => `${key}: ${typeof value === "string" ? value : JSON.stringify(value)}`)
    .join(" · ");
}

// ---------------------------------------------------------------------------
// DriveSyncEventsTable
// ---------------------------------------------------------------------------

/**
 * Qué se sabe de `events` (lote-chico-rutas-y-errores U4). "No hay eventos" es
 * una afirmación sobre los DATOS: sólo se puede hacer en `ready`. Sin
 * `placeholderData` —el spec lo prohíbe, pintaría la selección anterior— toda
 * clave nueva (selección, tecla del filtro, página) arranca en `loading` sin
 * datos, y antes eso se dibujaba como "no hay eventos".
 */
export type DriveSyncEventsStatus = "loading" | "error" | "ready";

export interface DriveSyncEventsTableProps {
  /** La página que devolvió el servidor, en su orden. Este componente no reordena. */
  events: DriveSyncEvent[];
  /**
   * Si la página llegó. Con filas ya presentes se muestran igual en cualquier
   * estado (un refetch fallido conserva sus datos); sin filas, `loading` y
   * `error` reemplazan al estado vacío en vez de afirmarlo.
   */
  status: DriveSyncEventsStatus;
  /**
   * Nombre por id de colección, armado con TODO el conjunto resuelto y no sólo
   * con las vinculadas: una colección que se desvincula con la página abierta
   * no pierde su nombre. Un id que no está en el mapa se muestra como id, con el
   * mismo criterio que `nameOf` de `CollectionMultiSelector` (D6).
   */
  collectionNames: Record<string, string>;
  /** Valor actual del filtro por archivo; lo resuelve el servidor. */
  fileFilter: string;
  onFileFilterChange: (value: string) => void;
}

export function DriveSyncEventsTable({
  events,
  collectionNames,
  fileFilter,
  onFileFilterChange,
  status,
}: DriveSyncEventsTableProps) {
  return (
    <div className="w-full overflow-hidden rounded-lg shadow-m3-1">
      <Table>
        <TableHeader>
          <TableRow>
            {COLUMNS.map((column) => (
              <TableHead
                key={column.label}
                scope="col"
                aria-sort={column.ariaSort}
                className={`border-b border-border ${column.className}`}
              >
                {column.label}
              </TableHead>
            ))}
          </TableRow>
          {/*
            `<td>`, no `<th>`: una segunda fila de encabezados duplicaría cada
            `columnheader` del árbol de accesibilidad, y "las 6 columnas" se
            leerían como 12.
          */}
          <TableRow>
            {COLUMNS.map((column) => (
              <td key={column.label} className="border-b border-border px-4 pb-3 align-top">
                {column.filter === "file" ? (
                  <input
                    type="text"
                    value={fileFilter}
                    onChange={(e) => onFileFilterChange(e.target.value)}
                    aria-label="Filtrar por Archivo (ID de Drive)"
                    placeholder="ID de Drive"
                    className={`w-full bg-background ${CONTROL_CLASSES}`}
                  />
                ) : null}
              </td>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {events.length === 0 && status === "loading" ? (
            <TableRow data-testid="drive-sync-events-loading-row">
              <td colSpan={COLUMNS.length} className="p-8">
                <div className="flex items-center justify-center gap-2">
                  <Spinner label="Cargando eventos de sincronización..." />
                  <span className="text-xs text-muted-foreground">Cargando…</span>
                </div>
              </td>
            </TableRow>
          ) : events.length === 0 && status === "error" ? (
            /*
              Sin `role="alert"`: la página ya anuncia el fallo encima de la
              tabla. Esta fila sólo ocupa el lugar donde antes se afirmaba que
              no había eventos.
            */
            <TableRow data-testid="drive-sync-events-error-row">
              <td
                colSpan={COLUMNS.length}
                className="p-8 text-center text-sm text-muted-foreground"
              >
                No se pudieron cargar los eventos.
              </td>
            </TableRow>
          ) : events.length === 0 ? (
            <TableRow data-testid="drive-sync-events-empty-row">
              <td
                colSpan={COLUMNS.length}
                className="p-8 text-center text-sm text-muted-foreground"
              >
                No hay eventos de sincronización para mostrar.
              </td>
            </TableRow>
          ) : (
            events.map((event) => (
              <TableRow
                key={event.id}
                data-testid="drive-sync-event-row"
                className="border-b border-muted"
              >
                <td className="px-4 py-4 text-left text-sm text-foreground">
                  {formatEventMoment(event.occurred_at)}
                </td>
                <td className="px-4 py-4 text-left text-sm text-foreground">
                  {/*
                    El nombre, y el ID de Drive como línea secundaria: el
                    filtro de esta columna es por ID. Sin nombre, el ID es el
                    único texto, como antes.
                  */}
                  {event.file_name ? (
                    <>
                      <span>{event.file_name}</span>
                      {event.file_id ? (
                        <span className="block text-xs text-muted-foreground">
                          {event.file_id}
                        </span>
                      ) : null}
                    </>
                  ) : (
                    (event.file_id ?? "—")
                  )}
                </td>
                <td className="px-4 py-4 text-left text-sm text-foreground">
                  {/*
                    `collection_id: null` casi siempre significa que el archivo
                    no cae bajo ninguna carpeta vinculada (`unattributed`).
                    Pintar ahí el nombre de alguna colección afirmaría lo
                    contrario. La excepción es `change_isolated`: la atribución
                    FALLÓ, así que no se sabe, y afirmar "fuera de toda carpeta"
                    sería la misma mentira al revés
                    (§el-evento-change-isolated-publica-un-diagnostico-cerrado).
                    Con una colección, la fila nombra LA SUYA: la selección
                    puede tener varias.
                  */}
                  {event.collection_id === null
                    ? event.code === "change_isolated"
                      ? "Sin colección atribuida"
                      : "Fuera de toda carpeta vinculada"
                    : (collectionNames[event.collection_id] ?? event.collection_id)}
                </td>
                <td className="px-4 py-4 text-left text-sm text-foreground">
                  {EVENT_COPY[event.code]}
                </td>
                <td className="px-4 py-4 text-left text-sm">
                  <span data-testid="drive-sync-event-severity">
                    <Badge variant={SEVERITY_VARIANTS[event.severity]}>
                      {SEVERITY_LABELS[event.severity]}
                    </Badge>
                  </span>
                </td>
                <td className="px-4 py-4 text-left text-sm text-foreground">
                  {event.message ? <span>{event.message}</span> : null}
                  {formatPayload(event.payload) ? (
                    <span className="block text-xs text-muted-foreground">
                      {formatPayload(event.payload)}
                    </span>
                  ) : null}
                  {!event.message && !formatPayload(event.payload) ? "—" : null}
                </td>
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>
    </div>
  );
}
