"use client";

import { useRef, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import {
  driveSyncLogSelectionStore,
  useDriveSyncLogCollectionSelection,
} from "@/stores/driveSyncLogSelectionStore";
import { resolveSelectedCollectionIds, type CollectionSelection } from "@/lib/collectionSelection";
import { useCollections } from "@/lib/api/useCollections";
import {
  useDriveSyncEvents,
  isRequestableSelection,
  DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE,
  DRIVE_SYNC_EVENTS_MAX_COLLECTIONS,
} from "@/lib/api/useDriveSyncEvents";
import { CollectionMultiSelector } from "@/components/molecules/CollectionMultiSelector";
import { DriveSyncEventsTableSection } from "@/components/molecules/DriveSyncEventsTableSection";
import { formatEventMoment } from "@/components/molecules/DriveSyncEventsTable";
import { describeSyncSchedule } from "@/lib/driveSyncSchedule";
import { AdminSubjectGate } from "@/components/organisms/AdminSubjectGate";

/**
 * Bitácora de sincronización de Drive — pantalla hermana de `/sources` (D7).
 *
 * SE TITULA "SINCRONIZACIÓN DE DOCUMENTOS", IGUAL QUE SU ENTRADA DE MENú. El
 * usuario renombró LA COSA, no la entrada: un menú que dice una cosa y lleva a
 * una pantalla que dice otra es la inconsistencia que este cambio cierra.
 * `test_user_menu_renders_the_drive_sync_log_link_for_the_admin_subject`
 * assertea las DOS mitades contra la misma constante, así que no pueden volver
 * a divergir. "Bitácora" sigue siendo la palabra del dominio —la capability es
 * `drive-sync-event-log`— y por eso sobrevive en la prosa y en los mensajes.
 *
 * LA SELECCIÓN ES PROPIA Y MÚLTIPLE (bitacora-seleccion-multiple, D7/D8). La
 * pantalla monta `CollectionMultiSelector` —"Todas", una o algunas de las
 * colecciones VINCULADAS— sobre su propio store,
 * `driveSyncLogSelectionStore`, con default `"all"`. NO lee ni escribe el
 * `collectionStore` del chat: elegir acá no mueve la colección del chat, y la
 * del chat no preselecciona nada acá. La selección no está en la URL: anidar la
 * ruta bajo una colección fabricaría una jerarquía que un conjunto no tiene.
 *
 * LA PETICIÓN LLEVA LA LISTA EXPLÍCITA DE IDS RESUELTOS. "Todas" se resuelve
 * acá contra las vinculadas y viaja como lista; el servidor nunca interpreta un
 * marcador. Un id recordado que ya no está entre las vinculadas NUNCA se pide:
 * se descarta de la petición y se anuncia con un aviso (`role="status"`, no un
 * error), que sólo aparece con `GET /collections` resuelto y que NO escribe el
 * store al renderizar —un efecto que escribe el store es un bucle posible—. El
 * aviso dura hasta que el usuario cambia la selección, y ese cambio re-resuelve
 * contra las vinculadas, así que el id descartado deja de estar recordado.
 *
 * SIN SELECCIÓN, LA PANTALLA PIDE UNA Y NO AFIRMA QUE NO HAY EVENTOS. "No hay
 * eventos de sincronización para mostrar" es una afirmación sobre los datos, y
 * es falsa cuando lo que pasó es que no se pidió nada. Por el mismo motivo el
 * encabezado no rellena el nombre con un `—`: un guión donde va un nombre se
 * lee como "esta colección no tiene nombre". Por encima del tope de 50 (D3) la
 * pantalla pide acotar y tampoco pide nada: el servidor contestaría 422.
 *
 * Y EL FALLO DE `GET /collections` SE ANUNCIA COMO TAL. `isError` del listado
 * se lee y tiene su propio mensaje, porque si no `data` queda `undefined`
 * para siempre, el selector no se monta y la pantalla pide elegir en un
 * control que no existe. Carga, fallo y "cero vinculadas" son tres estados
 * con tres causas distintas y MUST renderizar tres DOM distintos.
 *
 * UNA SOLA TABLA, Y EL RESUMEN DE CORRIDA FUERA (spec
 * `la-pantalla-es-una-sola-tabla-de-eventos-de-archivo`). El usuario pidió ver
 * qué archivos se sincronizaron y cuáles fallaron: pidió ARCHIVOS. La corrida
 * es contexto, así que va como encabezado y nunca como una segunda tabla de
 * igual jerarquía. La columna Colección nombra la de CADA fila, con nombres
 * sacados de TODO el conjunto resuelto: una colección que se desvincula con la
 * página abierta no pierde su nombre.
 *
 * EL ENCABEZADO DE CORRIDA SE DERIVA DEL EVENTO MÁS NUEVO DE LA PRIMERA PÁGINA,
 * y desaparece en cuanto la página deja de ser la primera de la secuencia
 * COMPLETA. Es una desviación declarada del spec, que asume "una respuesta
 * con eventos **y** con el resumen de la última corrida": ese resumen NO viaja
 * en la respuesta —el endpoint devuelve `{events, next_cursor}` y nada más— y
 * no existe endpoint de corridas. Las alternativas eran inventar un endpoint
 * (fuera del alcance del clúster) o mostrar un resumen derivado; se eligió lo
 * segundo, diciendo sólo lo que los datos sostienen. Con UNA colección resuelta
 * cuenta los eventos de esa corrida en la página; con dos o más NO los cuenta:
 * la corrida es por unidad de Drive, no por colección, y el conteo mezclaría
 * colecciones (P4).
 *
 * DOS EJES LO INVALIDAN, NO UNO. Al pedir una página más vieja su evento más
 * nuevo ya no es la última corrida; y con un filtro activo —por archivo, o el
 * bucket de eventos fuera de toda carpeta— `events[0]` es el más nuevo DEL
 * SUBCONJUNTO, que si ese archivo no participó de la corrida más reciente es
 * una corrida vieja rotulada "Última corrida". Los handlers de cambio de
 * consulta vacían la pila, así que mirar sólo la pila volvía a montar el
 * encabezado. El tamaño de página queda AFUERA a propósito: vacía la pila pero
 * no recorta el conjunto, así que `events[0]` sigue siendo el más nuevo real.
 *
 * LA GUARDA DEL REFRESCO VIVE EN EL CONTROL, NO EN EL `enabled` DEL HOOK.
 * Un `refetch()` manual de TanStack Query CORRE IGUAL con `enabled` en falso:
 * medido en dev como una petición sin colección -> 403 -> "No se pudo leer la
 * bitácora", o sea la pantalla mandando a buscar un problema de permisos que no
 * existe. Por eso el botón mira la selección RESUELTA —la consultable— y no la
 * recordada: una recordada cuyos ids perdieron el vínculo resuelve a vacío, y
 * mirar la recordada dejaría el botón habilitado
 * (`ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion`). Con
 * una selección válida sigue refrescando exactamente como antes.
 *
 * FRESCURA: polling de 30 s + botón "Actualizar" (D15). NUNCA por navegación
 * —un `<Link>` a la URL actual no produce cambio de estado, el bug de "Nueva
 * consulta" reportado dos veces— y nunca por `onSuccess` de nivel hook, que
 * sobrevive al desmontaje y ya costó un CRITICAL. La pantalla es de LECTURA
 * PURA: no monta una sola mutación.
 *
 * PAGINACIÓN POR KEYSET, CON PILA DE CURSORES. `next_cursor` es opaco y sólo
 * apunta hacia atrás en el tiempo, así que "más recientes" no se puede calcular:
 * se recuerda el camino. Cualquier cambio de filtro, de tamaño de página o de
 * selección HECHO POR EL USUARIO vacía la pila: la página "más recientes" de
 * otra consulta no es la anterior de ésta.
 *
 * `min-h-full`, NUNCA `min-h-screen`: el `<main>` del shell es el único
 * scroller y es dueño del alto (`no-viewport-height-in-app-shell-pages`). El
 * precedente literal es `sources/page.tsx`.
 *
 * Spec: `la-pantalla-es-una-sola-tabla-de-eventos-de-archivo`,
 *       `la-bitacora-elige-su-propia-coleccion-y-nunca-miente-cuando-no-hay-ninguna`,
 *       `en-la-bitacora-el-selector-ofrece-solo-colecciones-con-carpeta-vinculada`,
 *       `la-frescura-es-por-polling-o-boton-nunca-por-navegacion-ni-onSuccess`,
 *       `la-pantalla-cumple-los-guards-transversales-del-frontend`,
 *       `la-pantalla-de-sincronizacion-es-solo-del-admin`.
 *
 * SOLO EL SUJETO ADMIN (admin-acceso-completo-y-shell, D10): `AdminSubjectGate`
 * envuelve el `QueryClientProvider` entero. Para un sujeto que no es Admin no se
 * monta `useDriveSyncEvents`: ni consulta inicial, ni polling, ni botón
 * "Actualizar". Suma a la guarda "hay una selección válida", no la reemplaza.
 */
export default function DriveSyncLogPage() {
  return (
    <AdminSubjectGate>
      <DriveSyncLogPageProviders />
    </AdminSubjectGate>
  );
}

function DriveSyncLogPageProviders() {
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

const DROPPED_UNKNOWN_NOTICE =
  "Una colección que tenías elegida ya no está entre las tuyas y se quitó de la selección.";

function DriveSyncLogPageContent() {
  const selection = useDriveSyncLogCollectionSelection();
  const { data: collections, isError: collectionsFailed } = useCollections();

  /**
   * EL FILTRO DE VINCULADAS ES EXCLUSIVO DE ESTA PANTALLA, y por eso vive acá y
   * no dentro de `CollectionMultiSelector`. En `/sources` y en las rutas de chat
   * una colección sin carpeta es una colección LEGÍTIMA —se le van a cargar
   * fuentes a mano— y esconderla sería una regresión de
   * `selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat`.
   * Acá es al revés: una colección sin carpeta NUNCA va a tener un evento, así
   * que ofrecerla es ofrecer un callejón sin salida indistinguible de una
   * carpeta rota. El componente compartido sigue PURO y sin saber nada de esto.
   *
   * El criterio de "vinculada" lo trae el servidor —`has_linked_drive_folder`,
   * derivado con el MISMO predicado que usa el motor de sincronización— y no se
   * inventa acá: el "vinculado legacy" (texto de link sin identidad resuelta)
   * que el motor excluye a propósito produce exactamente la pantalla vacía que
   * este filtro existe para quitar.
   */
  const collectionList = collections ?? [];
  const linkedIds = collectionList
    .filter((collection) => collection.has_linked_drive_folder)
    .map((collection) => collection.id);
  /** Nombres de TODO el conjunto resuelto, no sólo de las vinculadas (D6). */
  const collectionNames: Record<string, string> = {};
  for (const collection of collectionList) {
    collectionNames[collection.id] = collection.name;
  }

  /**
   * LAS EXPLICACIONES SOBRE EL VÍNCULO EXIGEN QUE `GET /collections` HAYA
   * RESUELTO. Con `data` todavía en `undefined` no se sabe NADA del vínculo, y
   * afirmar cualquier cosa sería la misma clase de mentira que esta pantalla
   * viene a sacar —una afirmación sobre datos que no se pidieron— sólo que
   * durando un frame.
   */
  const collectionsResolved = collections !== undefined;
  const noCollectionIsLinked = collectionsResolved && linkedIds.length === 0;

  /** Los ids que se piden: la selección recordada ∩ las vinculadas de HOY. */
  const selectedIds = resolveSelectedCollectionIds(selection, linkedIds);
  const selectionIsRequestable = isRequestableSelection(selectedIds);
  const selectionIsOverTheCap = selectedIds.length > DRIVE_SYNC_EVENTS_MAX_COLLECTIONS;

  /**
   * Los ids recordados que se DESCARTAN de la petición. `"all"` no descarta
   * nada: se resuelve contra lo que haya. Un id del conjunto resuelto sin
   * carpeta se nombra; uno ausente del conjunto —acceso revocado, colección
   * borrada— no habilita ninguna afirmación sobre su carpeta: de él no se sabe
   * nada, así que el aviso es genérico. Se DERIVA en cada render y nunca se
   * escribe en el store desde acá.
   */
  const droppedIds =
    collectionsResolved && selection !== "all"
      ? selection.filter((id) => !linkedIds.includes(id))
      : [];
  const droppedKnownNames = droppedIds
    .filter((id) => collectionNames[id] !== undefined)
    .map((id) => collectionNames[id]);
  const someDroppedIdIsUnknown = droppedIds.some((id) => collectionNames[id] === undefined);

  const [fileFilter, setFileFilter] = useState("");
  const [pageSize, setPageSize] = useState(DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE);
  /** `true` = se mira el bucket de eventos SIN colección. Ver el hook. */
  const [unattributed, setUnattributed] = useState(false);
  /** El camino recorrido hacia atrás en el tiempo. Vacío = primera página. */
  const [cursorStack, setCursorStack] = useState<string[]>([]);

  const cursor = cursorStack.length > 0 ? cursorStack[cursorStack.length - 1] : null;
  const query = useDriveSyncEvents({
    collectionIds: selectedIds,
    cursor,
    fileId: fileFilter.trim() === "" ? null : fileFilter.trim(),
    limit: pageSize,
    unattributed,
  });

  const events = query.data?.events ?? [];
  const nextCursor = query.data?.next_cursor ?? null;

  /**
   * Un cursor tomado con otro filtro o con otro tamaño de página es la
   * continuación de OTRA consulta, así que cualquier cambio de consulta vuelve a
   * la primera página. Es la misma regla de "toda vista nueva resetea la página"
   * que `sources/page.tsx` documenta.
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
   * un cursor tomado sobre los eventos de la selección, devuelto sobre el bucket
   * sin colección, pediría una página que no es la primera de ese bucket.
   */
  function handleUnattributedChange(value: boolean) {
    setUnattributed(value);
    setCursorStack([]);
  }

  /**
   * UN CAMBIO DE SELECCIÓN DEL USUARIO escribe el store y vacía la pila. Con el
   * orden total global `(occurred_at, seq)` un cursor sigue siendo válido sobre
   * otro subconjunto, así que la razón ya no es de corrección sino de
   * usabilidad: la página "más recientes" de otra selección no es la anterior
   * de ésta. Un cambio IMPLÍCITO —las vinculadas se achican al refetchear— no
   * pasa por acá y no la vacía, y no hace falta (V8 del design).
   */
  function handleSelectionChange(next: CollectionSelection) {
    driveSyncLogSelectionStore.getState().setSelection(next);
    setCursorStack([]);
  }

  function handleRefresh() {
    if (!selectionIsRequestable) return;
    void query.refetch();
  }

  function handleOlderPage() {
    if (!nextCursor) return;
    setCursorStack((stack) => [...stack, nextCursor]);
  }

  function handleNewerPage() {
    setCursorStack((stack) => stack.slice(0, -1));
  }

  /**
   * El evento más nuevo de la página sólo describe la ÚLTIMA corrida cuando la
   * página es la primera de la secuencia COMPLETA: primera página Y sin filtro.
   * Un filtro recorta el conjunto, así que su evento más nuevo puede ser de una
   * corrida vieja, y rotularlo "Última corrida" es exactamente la mentira que
   * el ocultamiento existe para evitar. Ver el docstring del módulo.
   */
  const queryIsNarrowed = fileFilter.trim() !== "" || unattributed;
  const newestEvent =
    cursorStack.length === 0 && !queryIsNarrowed ? events[0] : undefined;
  const countsEventsOfTheRun = selectedIds.length === 1;
  const eventsOfNewestRun = newestEvent
    ? events.filter((event) => event.run_id === newestEvent.run_id).length
    : 0;

  const scheduleText = query.data ? describeSyncSchedule(query.data.sync_schedule) : null;

  /** Subtítulo (D9): una → su nombre; `"all"` → todas; si no, cuántas. */
  const subtitleScope =
    selectedIds.length === 1
      ? (collectionNames[selectedIds[0]] ?? selectedIds[0])
      : selectedIds.length === 0
        ? null
        : selection === "all"
          ? "todas las colecciones vinculadas"
          : `${selectedIds.length} colecciones`;

  return (
    <main className="flex min-h-full flex-col gap-6 py-8">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-medium text-foreground">
            Sincronización de documentos
          </h1>
          <p className="text-base text-foreground">
            {subtitleScope
              ? `Qué pasó con cada archivo de Drive en ${subtitleScope}, del más reciente al más antiguo.`
              : "Qué pasó con cada archivo de Drive de las colecciones que elijas, del más reciente al más antiguo."}
          </p>
          {/*
            FUERA de la condición de `newestEvent`: un filtro, una página vieja
            o el bucket sin colección ocultan "Última corrida", y la frecuencia
            sigue siendo cierta. Sólo con respuesta: sin una selección válida no
            hay petición y no se afirma nada.
          */}
          {scheduleText ? (
            <p className="text-sm text-muted-foreground">{scheduleText}</p>
          ) : null}
        </div>
        <div className="flex items-center gap-3">
          {/*
            Con CERO vinculadas no se monta: el vacío del componente compartido
            dice "No hay colecciones asignadas", que sería otra afirmación falsa
            —colecciones hay, vinculadas no— y el requirement pide un mensaje que
            lo explique, no un desplegable vacío.
          */}
          {linkedIds.length > 0 ? (
            <CollectionMultiSelector
              collectionIds={linkedIds}
              collectionNames={collectionNames}
              selection={selection}
              onSelectionChange={handleSelectionChange}
            />
          ) : null}
          <button
            type="button"
            onClick={handleRefresh}
            disabled={!selectionIsRequestable}
            className="inline-flex items-center gap-2 rounded-md border border-input px-3 py-2 text-sm text-foreground disabled:cursor-not-allowed disabled:opacity-40 hover:enabled:bg-muted/50 focus:outline-none focus:ring-2 focus:ring-ring"
          >
            <RefreshCw className="size-4" aria-hidden="true" />
            Actualizar
          </button>
        </div>
      </div>

      {droppedIds.length > 0 ? (
        <div role="status" className="rounded-lg border border-border p-4 text-sm text-foreground">
          {droppedKnownNames.map((name) => (
            <span key={name} className="block">
              {name} ya no tiene carpeta de Drive vinculada y se quitó de la selección.
            </span>
          ))}
          {someDroppedIdIsUnknown ? (
            <span className="block">{DROPPED_UNKNOWN_NOTICE}</span>
          ) : null}
        </div>
      ) : null}

      {newestEvent ? (
        <section
          data-testid="drive-sync-run-header"
          aria-label="Última corrida"
          className="rounded-lg border border-border p-4"
        >
          <h2 className="text-sm font-medium text-foreground">Última corrida</h2>
          <p className="text-sm text-muted-foreground">
            {formatEventMoment(newestEvent.occurred_at)} · identificador{" "}
            {newestEvent.run_id}
            {countsEventsOfTheRun
              ? ` · ${eventsOfNewestRun} evento${eventsOfNewestRun === 1 ? "" : "s"} en esta página`
              : null}
          </p>
        </section>
      ) : null}

      {query.isError ? (
        <p role="alert" className="text-sm text-destructive">
          No se pudo leer la bitácora de sincronización.
        </p>
      ) : null}

      {selectionIsRequestable ? (
        <DriveSyncEventsTableSection
          events={events}
          collectionNames={collectionNames}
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
      ) : collectionsFailed ? (
        /*
          EL FALLO DEL LISTADO SE ANUNCIA COMO TAL, Y NO SE PARECE A NINGUNO DE
          LOS OTROS ESTADOS. Sin leer `isError`, `data` se queda en `undefined`
          para siempre: la lista de vinculadas queda vacía, el selector no se
          monta, y la pantalla pedía elegir nombrando un control que no existe.
          El `query.isError` de arriba es el de EVENTOS, y esa query está
          deshabilitada sin selección, así que no dice una palabra de este
          fallo. Carga, fallo y "cero vinculadas" tienen causas distintas —y
          sólo una se arregla reintentando—, así que colapsarlos en el mismo
          párrafo es volver a mentir.
        */
        <p
          role="alert"
          data-testid="drive-sync-log-state"
          className="text-base text-destructive"
        >
          No se pudo leer tus colecciones, así que no hay ninguna para elegir.
        </p>
      ) : (
        /*
          NO se renderiza la tabla vacía: su estado vacío dice "No hay eventos de
          sincronización para mostrar", que es una afirmación sobre los datos y es
          FALSA cuando lo que pasó es que no se pidió nada.
        */
        <p data-testid="drive-sync-log-state" className="text-base text-muted-foreground">
          {!collectionsResolved
            ? "Cargando tus colecciones…"
            : noCollectionIsLinked
              ? "Ninguna de tus colecciones tiene una carpeta de Drive vinculada, así que todavía no hay nada que sincronizar."
              : selectionIsOverTheCap
                ? `Elegí hasta ${DRIVE_SYNC_EVENTS_MAX_COLLECTIONS} colecciones a la vez para ver sus eventos de sincronización.`
                : "Elegí al menos una colección para ver sus eventos de sincronización."}
        </p>
      )}
    </main>
  );
}
