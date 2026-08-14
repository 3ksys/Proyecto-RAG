# Delta for sources-management

## MODIFIED Requirements

### Requirement: failed-source-shows-reason-and-correlation-id

A source row in status `failed` MUST show a failure reason drawn from a closed, predefined set of user-facing messages, plus a correlation identifier the user can reference when asking for help. The row MUST NOT display an exception string, an HTTP-like status code, a file path, or any other server-internal detail. A failure that does not match any known reason MUST degrade to a generic message rather than showing nothing or raw data.

The closed set of failure codes MUST include **two** new sentinels, distinct from each other and
from `parse_failed`, `no_text_extracted`, `enqueue_failed`, and `invalid_job_payload`, split by
**whether the file was actually read**:

1. **`persistence_failed`** — a failure raised **after a successful parse**: `persist_chunks` (e.g.
   a Postgres `INSERT` rejection not caused by `U+0000`, since that cause is closed by the
   `text-sanitization` capability), embedding generation, or the best-effort OpenSearch index call.
   Its copy MAY assert that the file was read and MAY instruct the user to re-upload with
   «Sobrescribir», because that recovery path is genuinely available for this class.
2. **`storage_failed`** — a failure raised **while retrieving the raw object**, i.e. any
   `StorageError` (`ports/storage_port.py`: `AccessDenied`, `NoSuchKey`, `NoSuchBucket`, endpoint
   unreachable). Its copy MUST NOT claim the file was read and MUST NOT instruct a re-upload: for
   this class nothing was read, and the re-upload fails identically because the cause is
   infrastructure, not the file. The copy MUST point at an operator/infra cause, naming the
   correlation identifier the user can report.

Neither MUST fall through to the generic `"unknown"` code. Both halves of each manual pair MUST be
updated together: the producer `_failure_code()` in `api/routers/sources.py` MUST emit the code, and
the consumer `FAILURE_REASON_COPY` in `apps/frontend/components/molecules/SourceList.tsx` MUST map
it to copy — unlike the generic fallback `"No pudimos procesar esta fuente por un error
inesperado."`, which suggests no action. Adding a sentinel on only one side of the pair MUST NOT be
treated as complete: without the frontend key, the new code silently degrades to the generic
fallback and the change accomplishes nothing user-visible.

The producer MUST distinguish the two classes **by exception type**, not by a "how far did the
pipeline get" marker: `StorageError` is a distinct type, so the worker's `except StorageError`
branch MUST sit ABOVE its generic `except Exception` branch.

> **CORRECCIÓN 2026-08-13 (RELI-001, review de confiabilidad).** El texto superado de este
> requirement decía:
>
> > "The closed set of failure codes MUST include a dedicated sentinel for a chunk-persistence
> > failure distinct from `parse_failed`, `no_text_extracted`, `enqueue_failed`, and
> > `invalid_job_payload`: a failure raised by `persist_chunks` … MUST classify to this new
> > sentinel rather than falling through to the generic `"unknown"` code."
>
> Ese texto acotaba el centinela a `persist_chunks`, pero la implementación lo aplicó a **todo** lo
> que escapa del `try` de `infrastructure/workers/ingest.py`, y ese bloque **abre antes del
> parseo**: envuelve `set_tenant_guc`, la descarga `get_object` (`ingest_document.py:200`) y el
> `put_object` canónico, mientras `parse` corre en `:230`. Resultado: un `AccessDenied` de S3
> mostraba la copy de `persistence_failed` — "Leímos el archivo … elegí «Sobrescribir» para
> reintentar" — que es **falsa** (no se leyó nada) y da una instrucción **inútil** (el re-upload
> falla igual, el defecto son los permisos del bucket). `design.md:160` había aceptado el ancho
> ("persistencia, embeddings, storage") razonando sólo sobre sitios POST-parseo, sin advertir que la
> copy que el propio diseño manda (`design.md:157`) afirma que el parseo tuvo éxito. La corrección
> divide la clase en dos por tipo de excepción, en vez de angostar el `try`.

(Previously: the closed set had four known codes — `parse_failed`, `no_text_extracted`,
`enqueue_failed`, `invalid_job_payload` — and any other raw diagnostic, including a chunk-persistence
failure and a storage-retrieval failure, degraded to the generic fallback message with no actionable
copy and no dedicated code.)

#### Scenario: a classified failure shows its mapped reason and a correlation id

- GIVEN a source in status `failed` with a recognized failure class
- WHEN the row is rendered
- THEN it shows the corresponding closed-set message and a correlation identifier

#### Scenario: an unclassified failure degrades to generic copy, never raw internals

- GIVEN a source in status `failed` with a failure class outside the known set
- WHEN the row is rendered
- THEN it shows the generic fallback message and a correlation identifier, and no raw exception text, status code, or internal path appears anywhere in the DOM

#### Scenario: a chunk-persistence failure shows the new sentinel's actionable copy, not the generic fallback

> **Sitio de producción del centinela, fijado 2026-08-13 (design + verificación del orquestador).**
> El prefijo centinela MUST producirse en `apps/backend/src/mobeats_kb/infrastructure/workers/ingest.py`
> (~`:278`), **NO** en `IngestDocumentUseCase`. Razón: la transacción la abre el worker
> (`ingest.py:196-197`, `async with session.begin()`), así que un `except` dentro del use case que
> retorne **no revierte nada — commitea** (documentado en el propio repo, comentario de Fence B en
> `ingest_document.py:291-301`). Y tras un `INSERT` fallido asyncpg deja la transacción abortada, por
> lo que un `update_source_status` interno reventaría con `InFailedSQLTransaction`. `ingest.py:270-288`
> ya loguea, abre transacción independiente y re-levanta al dead-letter: es el único sitio con
> conexión limpia. Este spec describe **qué se clasifica**, y esta nota fija **dónde se produce**.

- GIVEN a source in status `failed` whose raw diagnostic was produced by a `persist_chunks` failure
- WHEN the backend classifies the failure and the row is rendered
- THEN `_failure_code()` returns the new dedicated sentinel (not `"unknown"`)
- AND the row shows the copy mapped to that sentinel in `FAILURE_REASON_COPY`, not
  `GENERIC_FAILURE_REASON`
- _Verificación pytest:_ `test_failure_code_classifies_persist_chunks_failure_as_dedicated_sentinel`
- _Verificación vitest:_ `test_failure_reason_copy_maps_persist_failure_sentinel_to_actionable_message`

#### Scenario: a storage-retrieval failure never claims the file was read

> **Agregado 2026-08-13 por la corrección RELI-001.** Este escenario es el que faltaba: el único
> test que existía (`test_failure_code_classifies_persist_chunks_failure_as_dedicated_sentinel`)
> ejercitaba el clasificador puro con un prefijo escrito a mano, así que nada fallaba si el
> centinela se aplicaba también a fallos pre-parseo. Por eso el defecto embarcó.

- GIVEN a source in status `failed` whose ingestion raised a `StorageError` from `get_object`
  (e.g. an S3 `AccessDenied` after an IRSA policy regression)
- WHEN the backend classifies the failure and the row is rendered
- THEN `_failure_code()` returns `"storage_failed"`, never `"persistence_failed"` and never `"unknown"`
- AND the rendered copy does NOT assert that the file was read
- AND the rendered copy does NOT instruct the user to re-upload with «Sobrescribir»
- _Verificación pytest:_ `test_failing_get_object_never_classifies_as_persistence_failed`
  (parametrizado sobre `StoragePermanentError` / `StorageKeyNotFoundError` /
  `StorageUnavailableError`), `test_failing_get_object_writes_storage_prefix_and_never_parses`,
  `test_failure_code_classifies_storage_retrieval_failure_as_its_own_sentinel`
- _Verificación vitest:_ `test_failure_reason_storage_failed_does_not_claim_the_file_was_read`

#### Scenario: narrowing the persistence sentinel does not empty its class

- GIVEN a source whose ingestion parsed successfully and then failed inside `persist_chunks`
- WHEN the backend classifies the failure
- THEN `_failure_code()` still returns `"persistence_failed"`, so the narrowing did not reopen the
  `"unknown"` gap this change closed
- _Verificación pytest:_ `test_post_parse_failure_still_classifies_as_persistence_failed`

#### Scenario: a persistence failure sentinel unknown to an older frontend degrades to generic copy

- GIVEN a backend that emits the new persistence-failure sentinel
- AND a frontend build whose `FAILURE_REASON_COPY` does not yet contain that key
- WHEN a failed source row with that code is rendered
- THEN the row shows `GENERIC_FAILURE_REASON`, never raw code text or `undefined`
- _Verificación vitest:_ `test_unrecognized_failure_code_still_degrades_to_generic_message`
