/**
 * SourceList.tsx — Pure molecule component.
 *
 * Tasks: T2-11 (implementation for T2-10 RED tests); Phase 19 (web-source-upload-and-delete);
 * sources-debt-paydown slice B (task 3.8) adds the failure reason + correlation id.
 * Spec: R-DP-01, R-DP-02, delete-affordance-gated-by-delete-tier, source-list-keyed-by-source-id,
 *       failed-source-shows-reason-and-correlation-id
 *
 * Renders a list of SourceSummary items — read-only unless the caller
 * supplies `onRequestDelete` (see the delete control note below). Each row
 * shows:
 *   - source name
 *   - type badge (SourceType)
 *   - status badge (color-coded via token language)
 *   - chunk_count (integer, or '—' if 0)
 *   - when status === "failed": a closed-set failure reason (`failureReasonFor`,
 *     total on any input including `null`/`undefined` — never raw server text)
 *     plus a correlation id (the source's own `id`, first 8 chars, full id in
 *     `title`) an operator can use to find the raw diagnostic — either via
 *     `SELECT config->>'error' FROM sources WHERE id = '<uuid>'` (always
 *     real, regardless of failure class), or by grepping worker logs, WHICH
 *     ONLY CARRY THE SOURCE ID for failure sites that actually log it (see
 *     `application/use_cases/ingest_document.py`'s `_logger.warning` calls,
 *     added by the same review correction that documented this gap —
 *     RESIL-003; `enqueue_failed`/`invalid_job_payload` already logged it).
 *
 * Status color mapping (Phase-1 Tekiio tokens):
 *   completed          → success (green)
 *   failed             → danger  (red)
 *   queued             → muted   (gray)
 *   processing         → warning (yellow/orange)
 *   pending_transcription → muted (gray, same as queued)
 *
 * Delete control (web-source-upload-and-delete): renders ONLY when the
 * optional `onRequestDelete` prop is supplied — every caller that omits it
 * gets the exact same read-only rendering as before this change. No
 * edit/re-ingest controls exist either way. Rows are keyed and referenced by
 * `source.id`, not a `name`+`type` composite — two rows can share a name and
 * type (real project data does).
 * PURE: no hooks, no store reads, no HTTP calls.
 */

import { cn } from "@/lib/utils";
import type { SourceSummary, SourceStatus, SourceType } from "@/types/api";

// ---------------------------------------------------------------------------
// Status badge config
// ---------------------------------------------------------------------------

interface StatusBadgeConfig {
  label: string;
  variant: "success" | "danger" | "warning" | "muted";
  classes: string;
}

/**
 * Exported (additive — was module-private) so `SourceTableRow.tsx` (ledger
 * C.2, the Figma table-row fragment) can reuse the EXACT SAME status→label/
 * colour mapping instead of re-declaring a second copy that could drift.
 * Behaviour is unchanged for every existing caller in this file.
 */
export function getStatusConfig(status: SourceStatus): StatusBadgeConfig {
  switch (status) {
    case "completed":
      return { label: "Completado", variant: "success", classes: "bg-success/10 text-success" };
    case "failed":
      return { label: "Fallido", variant: "danger", classes: "bg-danger/10 text-danger" };
    case "processing":
      return { label: "Procesando", variant: "warning", classes: "bg-warning/10 text-warning" };
    case "queued":
    case "pending_transcription":
      return { label: status === "pending_transcription" ? "Transcripción pendiente" : "En cola", variant: "muted", classes: "bg-muted text-muted-foreground" };
  }
}

// ---------------------------------------------------------------------------
// Type badge labels
// ---------------------------------------------------------------------------

const TYPE_LABELS: Record<SourceType, string> = {
  google_drive: "Google Drive",
  openproject: "OpenProject",
  transcript: "Transcript",
  video: "Video",
  manual: "Manual",
};

// ---------------------------------------------------------------------------
// failureReasonFor — closed-set voseo copy map (sources-debt-paydown, D7/U1)
//
// TOTAL on any input, mirroring the same shape as CreateSourceForm's
// submitErrorMessageFor / DeleteConfirmDialog's errorMessageFor (mapping IN,
// copy OUT — never the raw value). A code outside the known keys — including
// the server's own "unknown" fallback, `null`, and `undefined` (a legacy row
// that predates this field) — ALL degrade to the SAME generic message. No raw
// exception string, status code, or path ever reaches this map's input; the
// server already stripped that (design.md U1).
// ---------------------------------------------------------------------------

// R2-008 (review correction): this map is the CONSUMER half of a matched
// pair split across the backend/frontend boundary. The PRODUCER is
// `failure_code` in `apps/backend/src/mobeats_kb/application/services/failure_codes.py`
// (moved out of `api/routers/sources.py` by reintentar-fuentes-fallidas) —
// adding a new sentinel there requires adding a matching key HERE, or it
// silently degrades to GENERIC_FAILURE_REASON below. Nothing enforces this
// pairing automatically; if you add a code on one side, go add it on the
// other side too, and list it in the `SourceSummary` comment of
// `types/api.ts` and in the `SourceSummary` schema description
// (`api/schemas/sources.py`). Closed set today: parse_failed,
// persistence_failed, storage_failed, timeout_failed, orphaned,
// drive_fetch_failed, drive_too_large, no_text_extracted, enqueue_failed,
// invalid_job_payload, embedding_throttled (+ the `unknown` fallback).
//
// Two surfaces render this copy through `failureReasonFor` (exported for that
// reason): the legacy `SourceRow` below and the `/sources` table's
// `SourceTableRow` (via `FailureReasonDisclosure`). Never duplicate the map.
//
// reintentar-fuentes-fallidas: the six codes in `RETRYABLE_FAILURE_CODES`
// (below) get a «Reintentar» button on their `/sources` table row, so their
// copy names it; no other code's copy may mention «Reintentar», because its
// row offers no such action (pinned by
// `test_failure_reason_mentions_retry_exactly_for_the_retryable_codes`).
const FAILURE_REASON_COPY: Record<string, string> = {
  parse_failed:
    "No pudimos leer el archivo: puede estar dañado o en un formato no compatible.",
  // ingest-json-source-type review Unit 5 (RESIL-002): the previous copy
  // ("puede ser un documento escaneado sin texto seleccionable") only made
  // sense for a scanned PDF — `no_text_extracted` also fires for an empty
  // JSON source (`[]`/`{}`/`null`, which JSONParser legitimately flattens to
  // "" with zero leaves), where "scanned document" is simply false. Kept
  // format-agnostic so it reads true for both.
  no_text_extracted:
    "No encontramos texto para indexar en este archivo: puede estar vacío o no tener contenido extraíble.",
  // Retryable: nothing is wrong with the file, the job never reached the queue.
  enqueue_failed:
    "No pudimos poner la fuente en la cola de procesamiento. Tocá «Reintentar» para volver a intentarlo.",
  invalid_job_payload: "Hubo un problema interno al procesar la fuente.",
  // ingest-nul-sanitization-and-worker-logging (task 3.4). Producido en
  // `infrastructure/workers/ingest.py` vía `PERSISTENCE_FAILURE_PREFIX` y
  // clasificado por `failure_code` en `application/services/failure_codes.py`.
  //
  // La copy nombra el camino de recuperación REAL, que desde
  // reintentar-fuentes-fallidas es el botón «Reintentar» de la fila. Antes
  // mandaba a volver a subir el archivo con «Sobrescribir», que es imposible
  // para una fuente de Drive (no hay nada que volver a subir).
  persistence_failed:
    "Leímos el archivo pero no pudimos guardar su contenido. Tocá «Reintentar» para volver a procesarlo.",
  // RELI-001: producido por la rama `except StorageError` de
  // `infrastructure/workers/ingest.py`, que va ARRIBA del handler genérico.
  //
  // Por qué NO reusa la copy de `persistence_failed`: la descarga del objeto
  // crudo (`ingest_document.py:200`) corre ANTES del parseo (`:230`). Con un
  // solo centinela sobre todo el bloque, un `AccessDenied` de S3 mostraba
  // "Leímos el archivo" — falso, no se leyó nada — e instruía un re-upload que
  // falla igual siempre, porque el defecto son los permisos del bucket. Un
  // mensaje falso con una instrucción inútil es peor que el genérico.
  //
  // Esta copy es honesta sobre qué pasó (no se pudo RECUPERAR el archivo) y
  // apunta a una causa de infraestructura, no al archivo. Es REINTENTABLE
  // (reintentar-fuentes-fallidas): un `StorageError` transitorio (red, throttling
  // del bucket) se resuelve volviendo a encolar el MISMO objeto, sin re-upload.
  // Un defecto persistente (permisos del bucket) vuelve a fallar igual, y por eso
  // el equipo con el identificador sigue siendo el camino si vuelve a pasar.
  storage_failed:
    "No pudimos recuperar el archivo almacenado, así que no llegamos a leerlo. Es un problema del almacenamiento, no del archivo: tocá «Reintentar», y si vuelve a pasar, avisale al equipo con el identificador de abajo.",
  // Producido por la rama `except asyncio.CancelledError` de
  // `infrastructure/workers/ingest.py`: el `job_timeout` de arq.
  //
  // Antes de esa rama la fila NO se actualizaba nunca y se quedaba en "En cola"
  // para siempre — el 2026-08-16 un job cancelado a las 8h29m dejó una fuente
  // así, mostrando "En cola" mientras arq ya la había dado por perdida.
  //
  // Por qué NO reusa `persistence_failed`: no se guardó nada y puede que no se
  // haya llegado a leer nada, así que "Leímos el archivo" sería falso.
  //
  // Por qué ofrece «Reintentar» Y conserva el consejo de dividir
  // (reintentar-fuentes-fallidas, pendientes I-11): desde el backoff ante
  // throttling (resiliencia-throttling-embeddings) el `job_timeout` también se
  // consume en ESPERAS a un proveedor saturado, no sólo en procesar. Un timeout
  // ya no prueba que el archivo sea demasiado grande, así que reintentar el MISMO
  // archivo es un primer intento razonable. Pero si el tamaño era la causa, el
  // reintento vuelve a agotar el mismo presupuesto, y dividirlo sigue siendo el
  // arreglo durable: la copy dice las dos cosas, en ese orden.
  timeout_failed:
    "El procesamiento tardó más de lo permitido y se canceló. Tocá «Reintentar» como primer intento; si vuelve a pasar, el archivo es demasiado grande para procesarse de una sola vez: probá subirlo dividido en partes más chicas.",
  // Producido por el RECONCILIADOR, no por el pipeline
  // (`infrastructure/workers/reconcile_orphaned_sources.py`). Es la única copy
  // que describe una falla que ningún `except` pudo capturar: el proceso murió
  // por SIGKILL (OOMKill) o arq agotó los reintentos y soltó el job.
  //
  // Por qué NO reusa `timeout_failed`: aquella culpa al tamaño y manda a partir
  // el archivo. Para un huérfano eso puede ser directamente falso — la causa
  // típica es un evento de infraestructura, así que el MISMO archivo puede
  // andar perfecto en el próximo intento. Mandar a partir un archivo que no
  // tenía nada de malo es trabajo inútil basado en un diagnóstico equivocado.
  // Reintentable: el camino es «Reintentar» en la fila, no un re-upload con
  // «Sobrescribir» (imposible para una fuente de Drive).
  orphaned:
    "El procesamiento se interrumpió y no va a retomarse solo. No es un problema del archivo: tocá «Reintentar». Si vuelve a pasar, avisale al equipo con el identificador de abajo.",
  // drive-shared-drive-sync (3.14). Producido por el MOTOR DE SYNC, no por
  // el pipeline: para cuando el job de ingesta corre, el objeto crudo ya está
  // en storage, así que esta clase de fallo no puede llegarle.
  //
  // Por qué NO reusa `storage_failed`: aquella dice que el problema es
  // NUESTRO almacenamiento. Acá el objeto nunca existió porque DRIVE se negó a
  // producirlo, y el camino de recuperación está del lado de Drive — no hay
  // re-upload que arregle un export que el propio Drive rechaza.
  //
  // Y NO menciona la credencial ni el diagnóstico crudo: la respuesta del
  // listado sólo trae la clasificación, nunca el texto del error (U1).
  drive_fetch_failed:
    "No pudimos obtener el contenido de este archivo desde Google Drive. Suele pasar con archivos demasiado grandes para exportar: revisalo en Drive o subilo a mano.",
  // drive-shared-drive-sync, corrección del review C-2. Producido por
  // `DRIVE_TOO_LARGE_FAILURE_PREFIX` en el motor de sync y clasificado por
  // `failure_code` en `application/services/failure_codes.py`.
  //
  // Por qué NO reusa `drive_fetch_failed`: aquella termina en "subilo a mano", y
  // el camino manual aplica EL MISMO tope (`resolve_max_bytes`), así que el
  // consejo no puede funcionar. Es el mismo defecto que RELI-001 cerró para
  // `storage_failed`: una copy que instruye una recuperación imposible.
  //
  // El camino real es reducir el archivo o dividirlo, y eso es lo que dice.
  drive_too_large:
    "Este archivo supera el tamaño máximo que podemos ingerir. Reducilo o dividilo en partes más chicas: subirlo a mano tiene el mismo límite.",
  // resiliencia-throttling-embeddings. Producido por la rama
  // `except EmbeddingThrottledError` de `infrastructure/workers/ingest.py` en el
  // ÚLTIMO intento del job: el proveedor de embeddings siguió saturado después
  // del backoff del adapter y de los reintentos con espera creciente del job.
  //
  // Por qué NO reusa `persistence_failed` (que es donde caía antes): aquella
  // afirma "Leímos el archivo" y manda a «Sobrescribir». Lo segundo es imposible
  // para una fuente de Drive —no hay nada que volver a subir—. Tampoco dice
  // "probá más tarde" como única salida. Desde reintentar-fuentes-fallidas el
  // camino real es el botón «Reintentar» de la fila (antes: el código de
  // correlación y el equipo, que la re-encolaba con el comando de operación
  // `ops/reenqueue_failed_sources.py`): para cuando el usuario lo ve, la
  // saturación que agotó los reintentos automáticos suele haber pasado.
  embedding_throttled:
    "El servicio que usamos para indexar el contenido estuvo saturado y, aunque reintentamos automáticamente varias veces, no pudimos procesar esta fuente. No es un problema del archivo: tocá «Reintentar» para volver a procesarla.",
};

const GENERIC_FAILURE_REASON =
  "No pudimos procesar esta fuente por un error inesperado.";

/**
 * The failure codes a `failed` source can be retried from (reintentar-fuentes-fallidas).
 *
 * MIRROR of the backend-owned allowlist
 * `apps/backend/src/mobeats_kb/application/services/failure_codes.py::RETRYABLE_FAILURE_CODES`,
 * which is the one that decides: `POST .../sources/{id}/retry` answers 409 for any
 * other code. This copy only decides whether the row OFFERS the button, so a
 * drift here shows a button the server refuses, or hides one it would accept.
 * Pinned on both sides: `test_frontend_retryable_failure_codes_mirror_the_backend_allowlist`
 * here, `test_retryable_failure_codes_are_exactly_the_closed_allowlist` there.
 *
 * The ONE place the frontend lists them (spec
 * `fila-fallida-reintentable-ofrece-reintentar`); import it, never re-declare it.
 */
export const RETRYABLE_FAILURE_CODES: ReadonlySet<string> = new Set([
  "embedding_throttled",
  "orphaned",
  "persistence_failed",
  "enqueue_failed",
  "storage_failed",
  "timeout_failed",
]);

/** Whether a source row may offer «Reintentar»: `failed` with a retryable code. */
export function isRetryableFailure(source: Pick<SourceSummary, "status" | "failure_code">): boolean {
  return (
    source.status === "failed" &&
    source.failure_code != null &&
    RETRYABLE_FAILURE_CODES.has(source.failure_code)
  );
}

export function failureReasonFor(code: string | null | undefined): string {
  if (code != null && code in FAILURE_REASON_COPY) {
    return FAILURE_REASON_COPY[code];
  }
  return GENERIC_FAILURE_REASON;
}

// ---------------------------------------------------------------------------
// StatusBadge atom
// ---------------------------------------------------------------------------

interface StatusBadgeProps {
  status: SourceStatus;
}

function StatusBadge({ status }: StatusBadgeProps) {
  const config = getStatusConfig(status);
  return (
    <span
      data-testid={`status-badge-${status}`}
      data-variant={config.variant}
      className={cn(
        "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium",
        config.classes
      )}
    >
      {config.label}
    </span>
  );
}

// ---------------------------------------------------------------------------
// TypeBadge atom
// ---------------------------------------------------------------------------

interface TypeBadgeProps {
  type: SourceType;
}

function TypeBadge({ type }: TypeBadgeProps) {
  return (
    <span
      data-testid={`type-badge-${type}`}
      className="inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium bg-primary/10 text-primary"
    >
      {TYPE_LABELS[type]}
    </span>
  );
}

// ---------------------------------------------------------------------------
// SourceRow atom
// ---------------------------------------------------------------------------

interface SourceRowProps {
  source: SourceSummary;
  /** Present only when the caller wants a delete affordance on this row. */
  onRequestDelete?: (sourceId: string) => void;
}

function SourceRow({ source, onRequestDelete }: SourceRowProps) {
  const chunkDisplay = source.chunk_count > 0 ? String(source.chunk_count) : "—";
  const isFailed = source.status === "failed";

  return (
    <li className="flex items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-3">
      {/* Name (+ failure reason/correlation id — only on a failed row) */}
      <div className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium text-foreground">
          {source.name}
        </span>
        {isFailed && (
          <span
            data-testid="failure-reason"
            className="block truncate text-xs text-danger"
          >
            {failureReasonFor(source.failure_code)}{" "}
            <span title={source.id} className="font-mono">
              Código: {source.id.slice(0, 8)}
            </span>
          </span>
        )}
      </div>

      {/* Type badge */}
      <TypeBadge type={source.type} />

      {/* Status badge */}
      <StatusBadge status={source.status} />

      {/* Chunk count */}
      <span
        data-testid="chunk-count"
        className="w-8 text-right text-sm tabular-nums text-muted-foreground"
        title="Fragmentos indexados"
      >
        {chunkDisplay}
      </span>

      {/* Delete control — renders ONLY when the caller supplies onRequestDelete */}
      {onRequestDelete && (
        <button
          type="button"
          aria-label={`Eliminar ${source.name}`}
          onClick={() => onRequestDelete(source.id)}
          className="rounded-md p-1.5 text-muted-foreground hover:bg-danger/10 hover:text-danger focus:outline-none focus:ring-2 focus:ring-ring"
        >
          Eliminar
        </button>
      )}
    </li>
  );
}

// ---------------------------------------------------------------------------
// SourceList — exported pure molecule
// ---------------------------------------------------------------------------

interface SourceListProps {
  sources: SourceSummary[];
  /**
   * Optional. When supplied, each row renders a delete button that calls
   * this with the row's `id`. Omit it to keep the component exactly as
   * before (no delete control at all) — this is how every existing caller
   * that doesn't need delete stays unaffected.
   */
  onRequestDelete?: (sourceId: string) => void;
}

/**
 * SourceList — pure molecule.
 * No store reads, no hooks, no HTTP calls.
 * Renders a list of source rows. Read-only unless `onRequestDelete` is
 * supplied, in which case each row also renders a delete button.
 */
export function SourceList({ sources, onRequestDelete }: SourceListProps) {
  if (sources.length === 0) {
    return null;
  }

  return (
    <ul className="flex flex-col gap-2" role="list">
      {sources.map((source) => (
        <SourceRow key={source.id} source={source} onRequestDelete={onRequestDelete} />
      ))}
    </ul>
  );
}
