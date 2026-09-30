/**
 * DriveSyncEventsTableSection.tsx — Pure presentation molecule.
 * drive-sync-event-log, unidades 6.3 / 6.4 / 6.7.
 *
 * El pegamento entre "la página que devolvió el servidor" y la tabla. A
 * diferencia de `SourcesTableSection`, acá NO hay pipeline de filtrar → ordenar
 * → paginar: **las tres las hace el servidor**. Este componente no reordena ni
 * recorta nada; renderiza exactamente lo que recibe y reporta hacia arriba qué
 * página se pidió.
 *
 * POR QUÉ NO SE REUSA `TablePagination` NI `lib/pagination.ts`, CONTRA EL BRIEF.
 * El brief pedía reusar `TablePagination` tal cual y a la vez no usar
 * `lib/pagination.ts`. Las dos cosas juntas son imposibles: `TablePagination`
 * importa `paginationRangeLabel()` de ese módulo y exige `pageCount` y
 * `totalItems`. El endpoint **no devuelve total** —y el diseño lo declara
 * normativo: un `COUNT(*)` sobre la tabla más grande del sistema es justo la
 * consulta que se degrada, y un estimado es un número que miente—, así que
 * reusarlo obligaría a inventar un total, que es el defecto que la decisión de
 * no reusar `lib/pagination.ts` existía para evitar. Se resolvió a favor del
 * diseño (D4) y contra el brief, y queda declarado en `apply-progress.md`.
 * `test_drive_sync_log_pager_never_shows_an_invented_total` fija la elección.
 *
 * El paginador keyset dice "más antiguos"/"más recientes" y nunca un número de
 * página: con un cursor opaco no hay forma honesta de saber cuántas páginas hay.
 *
 * `bg-background` va escrito EN EL TAG del `<select>` — ver la nota del
 * escaneo textual en `DriveSyncEventsTable.tsx`.
 *
 * PURE: sin hooks, sin lecturas de store, sin llamadas HTTP.
 */

import { ChevronLeft, ChevronRight } from "lucide-react";
import { DriveSyncEventsTable } from "@/components/molecules/DriveSyncEventsTable";
import type { DriveSyncEventsStatus } from "@/components/molecules/DriveSyncEventsTable";
import { DRIVE_SYNC_EVENTS_PAGE_SIZE_OPTIONS } from "@/lib/api/useDriveSyncEvents";
import type { DriveSyncEvent } from "@/types/api";

export interface DriveSyncEventsTableSectionProps {
  /** La página tal cual la devolvió el servidor. */
  events: DriveSyncEvent[];
  /** Si la página llegó; ver `DriveSyncEventsStatus`. */
  status: DriveSyncEventsStatus;
  /** Nombre por id de colección; ver `DriveSyncEventsTable`. */
  collectionNames: Record<string, string>;
  fileFilter: string;
  onFileFilterChange: (value: string) => void;
  /** Viaja como `limit`; el esquema del endpoint tiene techo duro. */
  pageSize: number;
  onPageSizeChange: (pageSize: number) => void;
  /** `next_cursor !== null`: hay una página más vieja. */
  hasOlderPage: boolean;
  /** Hay cursores apilados, o sea que no estamos en la primera página. */
  hasNewerPage: boolean;
  onOlderPage: () => void;
  onNewerPage: () => void;
  /** `true` = se está mirando el bucket de eventos SIN colección. */
  unattributed: boolean;
  onUnattributedChange: (value: boolean) => void;
}

const PAGER_BUTTON_CLASSES =
  "inline-flex items-center gap-1 rounded-md px-3 py-2 text-sm text-foreground " +
  "disabled:cursor-not-allowed disabled:opacity-40 hover:enabled:bg-muted/50 " +
  "focus:outline-none focus:ring-2 focus:ring-ring";

export function DriveSyncEventsTableSection({
  events,
  status,
  collectionNames,
  fileFilter,
  onFileFilterChange,
  pageSize,
  onPageSizeChange,
  hasOlderPage,
  hasNewerPage,
  onOlderPage,
  onNewerPage,
  unattributed,
  onUnattributedChange,
}: DriveSyncEventsTableSectionProps) {
  return (
    <div className="flex flex-col gap-4">
      {/*
        EL BUCKET SIN COLECCION, Y POR QUE ES UN CONTROL Y NO UNA MEZCLA.
        Tres de los 25 codigos se emiten con `collection_id` nulo —
        `unattributed`, `cursor_held` y `budget_starved` — y en SQL una igualdad
        contra NULL nunca es verdadera, asi que el listado de la coleccion no
        puede devolverlos jamas. Mezclarlos en la misma consulta resigna el
        indice del listado (medido: 1116 buffers contra 5) y ademas pondria
        eventos de archivos que no son de ninguna coleccion en la primera pagina
        de todas. El control lo hace ALCANZABLE sin pagar ninguna de las dos.
      */}
      <div className="flex items-center gap-2">
        <input
          id="drive-sync-events-unattributed"
          type="checkbox"
          checked={unattributed}
          onChange={(e) => onUnattributedChange(e.target.checked)}
          className="size-4 rounded border-input bg-background text-accent focus:outline-none focus:ring-2 focus:ring-ring"
        />
        <label
          htmlFor="drive-sync-events-unattributed"
          className="text-sm text-foreground"
        >
          Fuera de toda carpeta vinculada
        </label>
      </div>
      <DriveSyncEventsTable
        events={events}
        status={status}
        collectionNames={collectionNames}
        fileFilter={fileFilter}
        onFileFilterChange={onFileFilterChange}
      />
      <div className="flex items-center justify-end gap-6 py-2">
        <div className="flex items-center gap-3">
          <label htmlFor="drive-sync-events-page-size" className="text-sm text-foreground">
            Eventos por página
          </label>
          <select
            id="drive-sync-events-page-size"
            value={pageSize}
            onChange={(e) => onPageSizeChange(Number(e.target.value))}
            className="rounded-md border border-input bg-background px-2 py-1 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          >
            {DRIVE_SYNC_EVENTS_PAGE_SIZE_OPTIONS.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onNewerPage}
            disabled={!hasNewerPage}
            className={PAGER_BUTTON_CLASSES}
          >
            <ChevronLeft className="size-4" aria-hidden="true" />
            Más recientes
          </button>
          <button
            type="button"
            onClick={onOlderPage}
            disabled={!hasOlderPage}
            className={PAGER_BUTTON_CLASSES}
          >
            Más antiguos
            <ChevronRight className="size-4" aria-hidden="true" />
          </button>
        </div>
      </div>
    </div>
  );
}
