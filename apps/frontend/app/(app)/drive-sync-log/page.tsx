"use client";

import { useRef, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useActiveCollectionId } from "@/stores/collectionStore";
import { useCollections } from "@/lib/api/useCollections";
import {
  useDriveSyncEvents,
  DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE,
} from "@/lib/api/useDriveSyncEvents";
import { DriveSyncEventsTableSection } from "@/components/molecules/DriveSyncEventsTableSection";
import { formatEventMoment } from "@/components/molecules/DriveSyncEventsTable";

/**
 * Bitácora de sincronización de Drive — pantalla hermana de `/sources` (D7).
 *
 * SE TITULA "SINCRONIZACIÓN DE DOCUMENTOS", IGUAL QUE SU ENTRADA DE MENú. El
 * usuario renombró LA COSA, no la entrada: un menú que dice una cosa y lleva a
 * una pantalla que dice otra es la inconsistencia que este cambio cierra.
 * `test_user_menu_renders_the_drive_sync_log_link_for_any_authenticated_user`
 * assertea las DOS mitades contra la misma constante, así que no pueden volver
 * a divergir. "Bitácora" sigue siendo la palabra del dominio —la capability es
 * `drive-sync-event-log`— y por eso sobrevive en la prosa y en los mensajes.
 *
 * LA COLECCIÓN NO ESTÁ EN LA URL, y eso es deliberado: sale de
 * `collectionStore` con `useActiveCollectionId`, exactamente como `/sources`.
 * Anidar la ruta bajo la colección fabricaría una jerarquía que la URL no
 * lleva y la pantalla seguiría dependiendo del mismo store igual.
 *
 * UNA SOLA TABLA, Y EL RESUMEN DE CORRIDA FUERA (spec
 * `la-pantalla-es-una-sola-tabla-de-eventos-de-archivo`). El usuario pidió ver
 * qué archivos se sincronizaron y cuáles fallaron: pidió ARCHIVOS. La corrida
 * es contexto, así que va como encabezado y nunca como una segunda tabla de
 * igual jerarquía.
 *
 * EL ENCABEZADO DE CORRIDA SE DERIVA DEL EVENTO MÁS NUEVO DE LA PRIMERA PÁGINA,
 * y desaparece al paginar hacia atrás. Es una desviación declarada del spec,
 * que asume "una respuesta con eventos **y** con el resumen de la última
 * corrida": ese resumen NO viaja en la respuesta —el endpoint devuelve
 * `{events, next_cursor}` y nada más— y no existe endpoint de corridas. Las
 * alternativas eran inventar un endpoint (fuera del alcance del clúster) o
 * mostrar un resumen derivado; se eligió lo segundo, diciendo sólo lo que los
 * datos sostienen. Al pedir una página más vieja, su evento más nuevo ya no es
 * la última corrida, así que el encabezado se oculta en vez de mentir.
 *
 * LA GUARDA DEL REFRESCO VIVE EN EL CONTROL, NO EN EL `enabled` DEL HOOK.
 * `useDriveSyncEvents` declara `enabled: !!collectionId`, pero un `refetch()`
 * manual de TanStack Query CORRE IGUAL con `enabled` en falso: medido en dev
 * como `GET /collections/null/drive-sync-events` -> 403 -> "No se pudo leer la
 * bitácora", o sea la pantalla mandando a buscar un problema de permisos que no
 * existe. Por eso el botón se deshabilita sin colección
 * (`ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion`), y con
 * colección sigue refrescando exactamente como antes.
 *
 * FRESCURA: polling de 30 s + botón "Actualizar" (D15). NUNCA por navegación
 * —un `<Link>` a la URL actual no produce cambio de estado, el bug de "Nueva
 * consulta" reportado dos veces— y nunca por `onSuccess` de nivel hook, que
 * sobrevive al desmontaje y ya costó un CRITICAL. La pantalla es de LECTURA
 * PURA: no monta una sola mutación.
 *
 * PAGINACIÓN POR KEYSET, CON PILA DE CURSORES. `next_cursor` es opaco y sólo
 * apunta hacia atrás en el tiempo, así que "más recientes" no se puede calcular:
 * se recuerda el camino. Cualquier cambio de filtro o de tamaño de página vacía
 * la pila, porque un cursor tomado con otro filtro apunta a una posición de otra
 * secuencia.
 *
 * `min-h-full`, NUNCA `min-h-screen`: el `<main>` del shell es el único
 * scroller y es dueño del alto (`no-viewport-height-in-app-shell-pages`). El
 * precedente literal es `sources/page.tsx`.
 *
 * Spec: `la-pantalla-es-una-sola-tabla-de-eventos-de-archivo`,
 *       `la-frescura-es-por-polling-o-boton-nunca-por-navegacion-ni-onSuccess`,
 *       `la-pantalla-cumple-los-guards-transversales-del-frontend`.
 */
export default function DriveSyncLogPage() {
  const queryClientRef = useRef<QueryClient | null>(null);
  if (!queryClientRef.current) {
    queryClientRef.current = new QueryClient();
  }

  return (
    <QueryClientProvider client={queryClientRef.current}>
      <DriveSyncLogPageContent />
    </QueryClientProvider>
  );
}

function DriveSyncLogPageContent() {
  const activeCollectionId = useActiveCollectionId();
  const { data: collections } = useCollections();

  const [fileFilter, setFileFilter] = useState("");
  const [pageSize, setPageSize] = useState(DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE);
  /** `true` = se mira el bucket de eventos SIN colección. Ver el hook. */
  const [unattributed, setUnattributed] = useState(false);
  /** El camino recorrido hacia atrás en el tiempo. Vacío = primera página. */
  const [cursorStack, setCursorStack] = useState<string[]>([]);

  const cursor = cursorStack.length > 0 ? cursorStack[cursorStack.length - 1] : null;
  const query = useDriveSyncEvents({
    collectionId: activeCollectionId,
    cursor,
    fileId: fileFilter.trim() === "" ? null : fileFilter.trim(),
    limit: pageSize,
    unattributed,
  });

  const events = query.data?.events ?? [];
  const nextCursor = query.data?.next_cursor ?? null;

  const collectionName =
    (collections ?? []).find((collection) => collection.id === activeCollectionId)?.name ??
    "—";

  /**
   * Un cursor tomado con otro filtro o con otro tamaño de página apunta a una
   * posición de OTRA secuencia, así que cualquier cambio de consulta vuelve a la
   * primera página. Es la misma regla de "toda vista nueva resetea la página"
   * que `sources/page.tsx` documenta, y acá además es una condición de
   * corrección del keyset, no sólo de usabilidad.
   */
  function handleFileFilterChange(value: string) {
    setFileFilter(value);
    setCursorStack([]);
  }

  function handlePageSizeChange(size: number) {
    setPageSize(size);
    setCursorStack([]);
  }

  /**
   * Cambiar de bucket vacía la pila por la MISMA razón que cambiar el filtro:
   * un cursor tomado sobre los eventos de la colección apunta a una posición de
   * otra secuencia, y devolverlo sobre el bucket sin colección pediría una
   * página que no existe.
   */
  function handleUnattributedChange(value: boolean) {
    setUnattributed(value);
    setCursorStack([]);
  }

  function handleOlderPage() {
    if (!nextCursor) return;
    setCursorStack((stack) => [...stack, nextCursor]);
  }

  function handleNewerPage() {
    setCursorStack((stack) => stack.slice(0, -1));
  }

  // El evento más nuevo de la página. Sólo describe la ÚLTIMA corrida cuando
  // estamos en la primera página; ver el docstring del módulo.
  const newestEvent = cursorStack.length === 0 ? events[0] : undefined;
  const eventsOfNewestRun = newestEvent
    ? events.filter((event) => event.run_id === newestEvent.run_id).length
    : 0;

  return (
    <main className="flex min-h-full flex-col gap-6 py-8">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-medium text-foreground">
            Sincronización de documentos
          </h1>
          <p className="text-base text-foreground">
            Qué pasó con cada archivo de Drive en {collectionName}, del más reciente al
            más antiguo.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void query.refetch()}
          disabled={!activeCollectionId}
          className="inline-flex items-center gap-2 rounded-md border border-input px-3 py-2 text-sm text-foreground disabled:cursor-not-allowed disabled:opacity-40 hover:enabled:bg-muted/50 focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <RefreshCw className="size-4" aria-hidden="true" />
          Actualizar
        </button>
      </div>

      {newestEvent ? (
        <section
          data-testid="drive-sync-run-header"
          aria-label="Última corrida"
          className="rounded-lg border border-border p-4"
        >
          <h2 className="text-sm font-medium text-foreground">Última corrida</h2>
          <p className="text-sm text-muted-foreground">
            {formatEventMoment(newestEvent.occurred_at)} · identificador{" "}
            {newestEvent.run_id} · {eventsOfNewestRun} evento
            {eventsOfNewestRun === 1 ? "" : "s"} en esta página
          </p>
        </section>
      ) : null}

      {query.isError ? (
        <p role="alert" className="text-sm text-destructive">
          No se pudo leer la bitácora de sincronización.
        </p>
      ) : null}

      <DriveSyncEventsTableSection
        events={events}
        collectionName={collectionName}
        fileFilter={fileFilter}
        onFileFilterChange={handleFileFilterChange}
        pageSize={pageSize}
        onPageSizeChange={handlePageSizeChange}
        hasOlderPage={nextCursor !== null}
        hasNewerPage={cursorStack.length > 0}
        onOlderPage={handleOlderPage}
        onNewerPage={handleNewerPage}
        unattributed={unattributed}
        onUnattributedChange={handleUnattributedChange}
      />
    </main>
  );
}
