"use client";

import { useRef, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { collectionStore, useActiveCollectionId } from "@/stores/collectionStore";
import { useCollections } from "@/lib/api/useCollections";
import {
  useDriveSyncEvents,
  DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE,
} from "@/lib/api/useDriveSyncEvents";
import { CollectionSelector } from "@/components/molecules/CollectionSelector";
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
 * LA COLECCIÓN NO ESTÁ EN LA URL, y eso es deliberado: sale de
 * `collectionStore` con `useActiveCollectionId`, exactamente como `/sources`.
 * Anidar la ruta bajo la colección fabricaría una jerarquía que la URL no
 * lleva y la pantalla seguiría dependiendo del mismo store igual.
 *
 * PERO LA PANTALLA MONTA SU PROPIO SELECTOR, Y COMPARTIR EL STORE NO ALCANZA.
 * Es la corrección de una lectura de D7 —"ruta hermana con el selector de
 * colección compartido"— que se implementó compartiendo EL STORE y no EL
 * SELECTOR: el único control que lo escribe vive en `SourcesFilterBar`, dentro
 * de `/sources`, así que un usuario que entra directo acá —el estado inicial de
 * CUALQUIER usuario nuevo— no tenía forma de elegir nada y veía una pantalla
 * permanentemente vacía. Medido en dev: 22 eventos escritos y la pantalla
 * diciendo que no había ninguno.
 *
 * SIN COLECCIÓN, LA PANTALLA PIDE UNA Y NO AFIRMA QUE NO HAY EVENTOS. "No hay
 * eventos de sincronización para mostrar" es una afirmación sobre los datos, y
 * es falsa cuando lo que pasó es que no se pidió nada. Por el mismo motivo el
 * encabezado no rellena el nombre con un `—`: un guión donde va un nombre se
 * lee como "esta colección no tiene nombre".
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
 * igual jerarquía.
 *
 * EL ENCABEZADO DE CORRIDA SE DERIVA DEL EVENTO MÁS NUEVO DE LA PRIMERA PÁGINA,
 * y desaparece en cuanto la página deja de ser la primera de la secuencia
 * COMPLETA. Es una desviación declarada del spec, que asume "una respuesta
 * con eventos **y** con el resumen de la última corrida": ese resumen NO viaja
 * en la respuesta —el endpoint devuelve `{events, next_cursor}` y nada más— y
 * no existe endpoint de corridas. Las alternativas eran inventar un endpoint
 * (fuera del alcance del clúster) o mostrar un resumen derivado; se eligió lo
 * segundo, diciendo sólo lo que los datos sostienen.
 *
 * DOS EJES LO INVALIDAN, NO UNO. Al pedir una página más vieja su evento más
 * nuevo ya no es la última corrida; y con un filtro activo —por archivo, o el
 * bucket de eventos fuera de toda carpeta— `events[0]` es el más nuevo DEL
 * SUBCONJUNTO, que si ese archivo no participó de la corrida más reciente es
 * una corrida vieja rotulada "Última corrida". Los tres handlers de cambio de
 * consulta vacían la pila, así que mirar sólo la pila volvía a montar el
 * encabezado. El tamaño de página queda AFUERA a propósito: vacía la pila pero
 * no recorta el conjunto, así que `events[0]` sigue siendo el más nuevo real.
 *
 * LA GUARDA DEL REFRESCO VIVE EN EL CONTROL, NO EN EL `enabled` DEL HOOK.
 * `useDriveSyncEvents` declara `enabled: !!collectionId`, pero un `refetch()`
 * manual de TanStack Query CORRE IGUAL con `enabled` en falso: medido en dev
 * como `GET /collections/null/drive-sync-events` -> 403 -> "No se pudo leer la
 * bitácora", o sea la pantalla mandando a buscar un problema de permisos que no
 * existe. Por eso el botón mira `queryCollectionId` —la colección
 * CONSULTABLE— y no `activeCollectionId`: con una activa que no está
 * vinculada las dos divergen, y mirar la activa deja el botón habilitado y
 * reproduce el mismo 403
 * (`ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion`). Con
 * una colección consultable sigue refrescando exactamente como antes.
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
 *       `la-pantalla-cumple-los-guards-transversales-del-frontend`,
 *       `la-pantalla-de-sincronizacion-es-solo-del-admin`.
 *
 * SOLO EL SUJETO ADMIN (admin-acceso-completo-y-shell, D10): `AdminSubjectGate`
 * envuelve el `QueryClientProvider` entero. Para un sujeto que no es Admin no se
 * monta `useDriveSyncEvents`: ni consulta inicial, ni polling, ni botón
 * "Actualizar". Suma a la guarda "hay colección", no la reemplaza.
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

function DriveSyncLogPageContent() {
  const activeCollectionId = useActiveCollectionId();
  const { data: collections, isError: collectionsFailed } = useCollections();

  /**
   * EL FILTRO DE VINCULADAS ES EXCLUSIVO DE ESTA PANTALLA, y por eso vive acá y
   * no dentro de `CollectionSelector`. En `/sources` y en las rutas de chat una
   * colección sin carpeta es una colección LEGÍTIMA —se le van a cargar fuentes
   * a mano— y esconderla sería una regresión de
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
  const linkedCollections = collectionList.filter(
    (collection) => collection.has_linked_drive_folder
  );
  const collectionIds = linkedCollections.map((collection) => collection.id);
  const collectionNames: Record<string, string> = {};
  for (const collection of linkedCollections) {
    collectionNames[collection.id] = collection.name;
  }

  /**
   * La colección que esta pantalla puede consultar: la activa, sólo si el
   * conjunto resuelto la trae Y la trae vinculada. La activa puede venir de
   * `/sources`, donde el conjunto es el completo, así que "activa" y
   * "consultable" no son lo mismo — y "ausente del conjunto resuelto" es un
   * TERCER caso, distinto de los dos: no se sabe nada de ella.
   */
  const queryCollectionId =
    activeCollectionId && collectionIds.includes(activeCollectionId)
      ? activeCollectionId
      : null;
  /** `null` cuando no hay colección: el encabezado NO rellena con un guión. */
  const collectionName = queryCollectionId ? collectionNames[queryCollectionId] : null;
  /**
   * LAS DOS EXPLICACIONES EXIGEN QUE `GET /collections` HAYA RESUELTO. Con
   * `data` todavía en `undefined` no se sabe NADA del vínculo, y afirmar
   * cualquiera de las dos sería la misma clase de mentira que esta pantalla
   * viene a sacar —una afirmación sobre datos que no se pidieron— sólo que
   * durando un frame. Mientras carga, la pantalla pide elegir y nada más.
   */
  const collectionsResolved = collections !== undefined;
  const noCollectionIsLinked = collectionsResolved && collectionIds.length === 0;
  /**
   * "No tiene carpeta vinculada" es una afirmación sobre el ESTADO DE VÍNCULO
   * de una colección concreta, así que sólo se puede hacer sobre una colección
   * que el conjunto resuelto trae. Una activa ausente de ese conjunto —acceso
   * revocado, colección borrada, o un id persistido que ya no es del usuario—
   * no habilita ninguna afirmación sobre su carpeta: de ella no se sabe nada.
   * Sin esta distinción la pantalla afirmaba lo que no podía saber, que es la
   * misma familia de mentira que este cambio entero viene a cerrar.
   */
  const activeCollectionIsKnown =
    activeCollectionId !== null &&
    collectionList.some((collection) => collection.id === activeCollectionId);
  const activeCollectionIsUnlinked =
    collectionsResolved &&
    !noCollectionIsLinked &&
    activeCollectionIsKnown &&
    queryCollectionId === null;

  const [fileFilter, setFileFilter] = useState("");
  const [pageSize, setPageSize] = useState(DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE);
  /** `true` = se mira el bucket de eventos SIN colección. Ver el hook. */
  const [unattributed, setUnattributed] = useState(false);
  /** El camino recorrido hacia atrás en el tiempo. Vacío = primera página. */
  const [cursorStack, setCursorStack] = useState<string[]>([]);

  const cursor = cursorStack.length > 0 ? cursorStack[cursorStack.length - 1] : null;
  const query = useDriveSyncEvents({
    collectionIds: queryCollectionId ? [queryCollectionId] : [],
    cursor,
    fileId: fileFilter.trim() === "" ? null : fileFilter.trim(),
    limit: pageSize,
    unattributed,
  });

  const events = query.data?.events ?? [];
  const nextCursor = query.data?.next_cursor ?? null;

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

  /**
   * Cambiar de colección vacía la pila por la MISMA razon que los tres de
   * arriba: el cursor de keyset se tomó sobre la secuencia de OTRA colección y
   * apunta a una posición que en ésta no existe. Es corrección, no usabilidad.
   */
  function handleCollectionSelect(id: string) {
    collectionStore.getState().setActiveCollectionId(id);
    setCursorStack([]);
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
  const eventsOfNewestRun = newestEvent
    ? events.filter((event) => event.run_id === newestEvent.run_id).length
    : 0;

  const scheduleText = query.data ? describeSyncSchedule(query.data.sync_schedule) : null;

  return (
    <main className="flex min-h-full flex-col gap-6 py-8">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-medium text-foreground">
            Sincronización de documentos
          </h1>
          <p className="text-base text-foreground">
            {collectionName
              ? `Qué pasó con cada archivo de Drive en ${collectionName}, del más reciente al más antiguo.`
              : "Qué pasó con cada archivo de Drive de una colección, del más reciente al más antiguo."}
          </p>
          {/*
            FUERA de la condición de `newestEvent`: un filtro, una página vieja
            o el bucket sin colección ocultan "Última corrida", y la frecuencia
            sigue siendo cierta. Sólo con respuesta: sin colección no hay
            petición y no se afirma nada.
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
          {collectionIds.length > 0 ? (
            <CollectionSelector
              collectionIds={collectionIds}
              activeCollectionId={queryCollectionId}
              onSelect={handleCollectionSelect}
              collectionNames={collectionNames}
            />
          ) : null}
          <button
            type="button"
            onClick={() => void query.refetch()}
            disabled={!queryCollectionId}
            className="inline-flex items-center gap-2 rounded-md border border-input px-3 py-2 text-sm text-foreground disabled:cursor-not-allowed disabled:opacity-40 hover:enabled:bg-muted/50 focus:outline-none focus:ring-2 focus:ring-ring"
          >
            <RefreshCw className="size-4" aria-hidden="true" />
            Actualizar
          </button>
        </div>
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

      {queryCollectionId && collectionName ? (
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
          LOS OTROS DOS ESTADOS. Sin leer `isError`, `data` se queda en
          `undefined` para siempre: la lista de vinculadas queda vacía, el
          selector no se monta, y la pantalla pedía "elegí una colección"
          nombrando un control que no existe. El `query.isError` de abajo es el
          de EVENTOS, y esa query está deshabilitada sin colección, así que no
          dice una palabra de este fallo. Carga, fallo y "cero vinculadas"
          tienen causas distintas —y sólo una se arregla reintentando—, así que
          colapsarlos en el mismo párrafo es volver a mentir.
        */
        <p role="alert" className="text-base text-destructive">
          No se pudo leer tus colecciones, así que no hay ninguna para elegir.
        </p>
      ) : (
        /*
          NO se renderiza la tabla vacía: su estado vacío dice "No hay eventos de
          sincronización para mostrar", que es una afirmación sobre los datos y es
          FALSA cuando lo que pasó es que no se pidió nada.
        */
        <p className="text-base text-muted-foreground">
          {noCollectionIsLinked
            ? "Ninguna de tus colecciones tiene una carpeta de Drive vinculada, así que todavía no hay nada que sincronizar."
            : activeCollectionIsUnlinked
              ? "La colección activa no tiene una carpeta de Drive vinculada, así que no puede tener eventos de sincronización. Elegí una de las vinculadas."
              : "Elegí una colección para ver sus eventos de sincronización."}
        </p>
      )}
    </main>
  );
}
