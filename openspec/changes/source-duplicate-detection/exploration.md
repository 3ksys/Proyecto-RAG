# Exploration: source-duplicate-detection

| Campo | Valor |
|---|---|
| Cambio | `source-duplicate-detection` |
| Fase | exploración (read-only) |
| Fecha | 2026-08-12 |
| Artifact store | hybrid — espejo de Engram `sdd/source-duplicate-detection/explore` |
| Decisión previa del usuario | Un duplicado es **coincidencia de `name` dentro del mismo `project_id`**. No filename, no hash de contenido (el hash se consideró y se difirió: necesita columna nueva y no puede chequearse antes de subir los bytes) |

## Estado actual

### Tabla `sources` (verificado)

`apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/20260605_0001_b3c4d5e6f7a8_create_sources_chunks.py:53-72`: `id uuid PK`, `org_id`, `project_id`, `name text NOT NULL`, `source_type text CHECK(...)`, `config jsonb`, `status text CHECK(...)`, `version integer NOT NULL DEFAULT 1`, `created_at`, `deleted_at`.

La única constraint es `UNIQUE(id, org_id)` (`:68`), y existe **solo** para soportar la FK compuesta desde `chunks` (comentario `:47-50`) — **no hay constraint única sobre `name` en ninguna parte**. `storage_key` se agregó después, nullable, puramente aditivo (`versions/20260811_0001_d5e6f7a8b9c0_add_sources_storage_key.py:59`). Se grepearon todas las migraciones por `hash|checksum`: cero coincidencias, **no existe columna de hash de contenido**.

### Puntos de entrada de creación — `apps/backend/src/mobeats_kb/api/routers/sources.py`

Solo existen **5 rutas** en el router (verificado grepeando todos los decoradores `@router.*`).

- **`POST /projects/{project_id}/sources`** (JSON, `create_source`, `:114-195`): valida body → `source_id = uuid.uuid4()` (`:148`) → entidad `Source` (`:157-165`) → `SQLASourceRepository.insert()` en su propia txn commiteada (`:171-176`) → `queue.enqueue("ingest_source", ...)` (`:183-193`). **No escribe nada en S3.** Un chequeo de duplicado puede ir en cualquier punto entre la recepción del body (`:116`) y la txn del INSERT (`:171`), sin restricción de orden de bytes.
- **`POST /projects/{project_id}/sources/upload`** (multipart, `upload_source`, `:449-668`): drain acotado a `body_bytes` (`:523-541`) → `MultiPartParser.parse()` (`:545`) → extrae `name`/`content_type`/`file` (`:557-571`) → valida `content_type` contra el registry (`:576-577`) → **`raw_bytes = await file_value.read()`** (`:579`) → `source_id = uuid.uuid4()` (`:581`) → construye `storage_key` (`:582`) → `storage.put_object(...)` (`:606-618`, **primer byte a S3**) → `insert()` (`:627-633`) → `enqueue(...)` (`:635-646`).
  El docstring (`:466-469`) declara el orden como no negociable: *validate → bounded read → parse → put_object → INSERT → enqueue*, y que el modo de falla aceptado es un objeto S3 huérfano, **nunca** una fila huérfana.
  **El chequeo de duplicado debe ir entre `name = str(name_value)` (`:570`) y `raw_bytes = await file_value.read()` (`:579`)** para cumplir "antes de que se escriba un byte en S3".
- `GET .../sources` (listado, `:284-331`) y `GET .../sources/formats` (`:369-391`) son read-only.
- `DELETE .../sources/{source_id}` (`:695-851`) hace soft-delete y después purga OpenSearch + S3.

### HALLAZGO CRÍTICO: la re-ingesta es código muerto desde la API

`IngestDocumentUseCase.execute()` (`apps/backend/src/mobeats_kb/application/use_cases/ingest_document.py`) tiene una rama de re-ingesta **completa y testeada**: chequeo `has_active_chunks` (`:326`), `soft_delete_active_chunks` + `bump_source_version` (`:327-329`), `get_source_version` (`:334`), `persist_chunks(version=chunk_version)` (`:336`).

**Pero nada en la superficie de API la dispara nunca.** Los dos caminos de creación siempre generan un `source_id` nuevo (`sources.py:148`, `:581`); `CreateSourceRequest` no tiene campo `source_id` (`api/schemas/sources.py:25-37`); no existe ninguna ruta de retry/reprocess/PUT/PATCH; ningún job programado re-encola `ingest_source` con un id existente (`google_drive`/`openproject` aparecen solo en enums y schemas de config — no hay downloader implementado; `transcript`/`video` quedan en `pending_transcription` sin parsear).

**Consecuencia: la re-ingesta se ejercita únicamente desde `tests/integration/test_reingestion.py`.** "Sobreescribir" NO es cablear una feature viva: es **cableado nuevo sobre maquinaria probada**. Este es el hallazgo más determinante para `sdd-propose`/`sdd-design`.

### Vallas borrado-vs-ingesta

Fence A (`ingest_document.py:166-173`, `is_source_deleted` sin lock) corre antes de todo, incluso del atajo de transcript/video. Fence B (`:288-319`, `is_source_deleted(lock=True)` = `SELECT ... FOR UPDATE`) está **arriba** de la rama de re-ingesta precisamente para que una re-ingesta corriendo contra un delete commiteado no alcance a meter `soft_delete_active_chunks` + `bump_source_version` antes de abortar (el comentario `:291-311` lo explica — fue el defecto real del cambio anterior).

**Las dos vallas cierran solo sobre `source_id`**, no sobre "primera vs N-ésima ingesta". Así que si el overwrite se cablea encolando `ingest_source` con el id existente y **el router no muta `sources`/`chunks` por su cuenta**, hereda la protección de las vallas gratis.

Nota de latencia: el `SELECT ... FOR UPDATE` de Fence B **no tiene lock timeout** del lado de la ingesta (a diferencia del DELETE, que sí lo acota — `el set_config('lock_timeout') de soft_delete() en source_repository.py`, mapeado a 409 en `sources.py:770-774`). Dos overwrites simultáneos del mismo source **bloquean**, no fallan.

### Postgres vs OpenSearch tras una re-ingesta — están desalineados por diseño

- **Postgres**: los chunks viejos se **soft-deletean** (`UPDATE deleted_at=now()`, **nunca** `DELETE FROM chunks` — probado por un test que captura las sentencias SQL, `tests/integration/test_reingestion.py:731-841`). Las filas persisten físicamente para siempre, solo excluidas por los read paths con `deleted_at IS NULL`.
- **OpenSearch**: `ingest_document.py:354-355` llama `search.delete_by_term(DEFAULT_INDEX, "source_id", source_id)` y **reindexa completo**. Cero historia se conserva.

Efecto neto: después de una re-ingesta el contenido viejo **no** es recuperable por ningún camino normal de servicio (query RAG, listado), pero las filas viejas de chunks siguen físicamente en Postgres.

### Hueco de S3 para el overwrite (riesgo nuevo, no documentado antes)

`ingest_document.py:184-204` (guarda D9) solo escribe una copia raw canónica nueva cuando `canonical_key != storage_key` — **nunca borra la anterior**. El único código que purga un objeto raw de S3 es la ruta DELETE (`sources.py:822-849`).

Si el overwrite permite que cambie el filename (y por lo tanto el `storage_key`, construido por `build_raw_storage_key(org_id, source_id, filename)`, `upload_policy.py:131-148`), el objeto raw viejo queda **huérfano sin nada en este repo que lo limpie**.

### Interacción con el soft delete

El listado filtra `WHERE s.project_id = :pid AND s.deleted_at IS NULL` (`sources.py:213-214`). `soft_delete()` (`source_repository.py:100-133`) **no toca `name`** — solo setea `deleted_at`.

Entonces **el `name` de una fuente soft-deleteada sigue físicamente en la tabla y matchearía un lookup naive** `WHERE name = :name AND project_id = :pid`. Si eso cuenta como "ya existe" es pregunta de producto abierta.

### Flujo de creación en el frontend

`apps/frontend/components/organisms/CreateSourceForm.tsx` es dueño de todo el estado de submit y llama `useCreateSource`/`useUploadSource` (`:159-315`). `handleFileChange` (`:321-348`) auto-completa `name` desde el filename vía `deriveDisplayName` (`:121-127`) **solo cuando `name` está vacío** (`:345-347`) — confirma D14.

`apps/frontend/lib/api/useSources.ts:24-36` **ya trae y cachea el `name` de cada fuente del proyecto** (`["sources", projectId]`, staleTime 5 min) → sirve para un pre-chequeo instantáneo del lado del cliente, **no autoritativo**.

`DeleteConfirmDialog.tsx` es una molécula pura totalmente controlada (`open, sourceName, onConfirm, onOpenChange, isPending, hasError, errorStatus, isTimeout`, `:40-83`); `SourcesPanel.tsx` es dueño de la mutación y de un `pendingDelete` snapshoteado (`:72-115`) y renderiza el diálogo (`:171-180`). Es un **patrón reusable** (molécula pura controlada + organismo dueño del estado), **no un componente reusable**: su copy y su única acción "Eliminar" son específicas del borrado. Una molécula nueva (`DuplicateNameDialog.tsx`) con esa misma forma, propiedad de `CreateSourceForm`, es el encaje natural.

`ApiError` ya carga `.status` (`client.ts:67-74`) y tanto `CreateSourceForm` (`:191-193`) como `SourcesPanel` (`:84-86`) lo leen con el mismo cast estructural — un 409 nuevo fluiría sin cambios. Pero `submitErrorMessageFor` (`CreateSourceForm.tsx:129-153`) no tiene rama 409, y más importante: **un conflicto de duplicado es un punto de decisión con dos acciones, no copy de error nueva**.

### Lo que NO existe hoy

- **Comportamiento ante colisión de nombres: ninguno.** Se grepeó todo el repo (backend + frontend); todas las coincidencias son falsos positivos. Nada —DB, API ni UI— reacciona a dos fuentes con el mismo nombre en un proyecto.
- **Convención de sufijo de versión: ninguna.** `sanitize_filename` (`upload_policy.py:98-128`) solo normaliza NFD, quita diacríticos, reemplaza caracteres inseguros y trunca — no tiene conciencia de colisiones ni agrega sufijos. No hay lógica de renombrado en ninguna parte.
- **Normalización de `name`: ninguna.** Se guarda byte-exacto, sin `.strip()` ni `.lower()` en ninguno de los dos caminos (`api/schemas/sources.py:36`, `sources.py:570`).

### Restricciones a respetar

**Columna sensible.** `_LIST_SOURCES_SQL` (`sources.py:202-218`) selecciona solo `s.config->>'error'`, nunca el blob `config`, porque `config` puede guardar `api_key` para fuentes `openproject` (comentario `:219-229`, citando PRD §11.3). Matiz verificado: el modelo `OpenProjectConfig` actual (`api/schemas/source_config.py:49-63`) **todavía no declara** un campo `api_key` (solo `project_identifier` + `api_url`), así que el vector concreto es forward-looking/PRD-driven más que reproducible hoy — pero la invariante establecida del repo (nunca `SELECT config`, solo claves JSONB nombradas) debe seguirse igual.

**Frontera hexagonal.** `apps/backend/pyproject.toml:180-260` — 3 contratos import-linter: capas `api > application > rag > ports > domain` (`:181-189`); `domain/application/ports/rag` no pueden importar SDKs de vendor incluido `sqlalchemy` (`:191-232`); solo `infrastructure` puede importarse para acceso a SDKs de infra (`:247-260`). Una query nueva de lookup toca `sqlalchemy` y **debe** vivir en `infrastructure/persistence/postgres/source_repository.py` como método nuevo de `SQLASourceRepository`, detrás de un método abstracto nuevo en `SourceRepositoryPort` — espejando el split `insert`/`soft_delete` existente.

**Strict TDD activo.**

## Enfoques

### A. Dónde vive el chequeo de duplicado

**A.1 — Método nuevo en el port** (`SourceRepositoryPort.find_active_by_name` + impl en `SQLASourceRepository`), llamado desde ambos caminos antes de cualquier escritura a S3 o INSERT.
- **Pro**: consistente con el split repo/port ya establecido; selección estrecha de columnas (id, name, status — nunca `config`) impuesta en un solo lugar; testeable en aislamiento.
- **Contra**: dos call sites tienen que acordarse de llamarlo; solo a nivel aplicación, no cierra la carrera de inserts concurrentes.
- **Esfuerzo**: bajo-medio.

**A.2 — Constraint única parcial en DB** (`UNIQUE (project_id, name) WHERE deleted_at IS NULL`, o sobre `lower(name)` si se quiere case-insensitive) + capturar el `IntegrityError` y traducirlo a 409.
- **Pro**: cierra el TOCTOU que A.1 deja abierto; única fuente de verdad.
- **Contra**: para `upload_source`, una falla en el INSERT recién aparece **después** de haber leído el archivo completo y (con el orden actual) haberlo escrito en S3 — reintroduce exactamente el problema de "enterarse tarde" que el pre-chequeo existe para evitar, salvo que se use solo como backstop detrás de A.1. Además hornea las decisiones de alcance (case sensitivity, soft-delete) en DDL, más difícil de iterar que código.
- **Esfuerzo**: medio.

**Recomendación de la exploración**: A.1 como mecanismo primario visible al usuario (preserva la invariante de validar antes de escribir bytes); A.2 opcionalmente como backstop silencioso — decisión de producto/performance para `sdd-propose`.

### B. Mecanismo de overwrite

**B.1 — Reusar la rama de re-ingesta (hoy sin cablear).** Al confirmar overwrite: si es manual, subir los bytes nuevos; después encolar `ingest_source` con el `source_id` **existente** (sin insertar fila nueva). La rama `has_active_chunks` del worker hace el baile probado de soft-delete de chunks + bump de versión, y re-atraviesa Fence A/B.
- **Pro**: reusa maquinaria probada; mantiene `sources.version` significativo; **mantiene estable el `source_id`** (cualquier cita o referencia de auditoría a ese id sobrevive); obtiene seguridad ante la carrera de borrado gratis, siempre que el router no mute `sources`/`chunks` antes de las vallas.
- **Contra**: hay que **agregar limpieza explícita del objeto S3 viejo** cuando cambia el filename (nada lo hace hoy fuera de DELETE); la rama de re-ingesta **no toca** `source_type`/`config`/`name` — si el overwrite además debe permitir cambiar el tipo o la config, eso es código completamente nuevo.
- **Esfuerzo**: medio.

**B.2 — Modelar overwrite como DELETE + CREATE** contra el duplicado, y después correr el camino normal con id nuevo.
- **Pro**: cero lógica backend nueva; `version` vuelve naturalmente a 1 (modelo mental más simple).
- **Contra**: **tira la estabilidad de identidad** (un `source_id` nuevo rompe cualquier referencia al anterior); DELETE exige `Action.DELETE` (solo org_admin/project_manager, `sources.py:698`) mientras create/upload exigen solo `Action.WRITE` (tier analyst) — **un overwrite disparado por un usuario con solo WRITE necesitaría silenciosamente un bump de permisos**.
- **Esfuerzo**: bajo, con ese trade-off de RBAC e identidad.

**B.3 — Camino de sufijo de versión** (independiente de B.1/B.2): no es un overwrite. Transformar el nombre y caer por el camino de creación normal, re-corriendo el chequeo de A contra cada candidato hasta encontrar uno libre. **No hay convención previa que reusar** — el diseño tiene que inventar el formato.
- **Esfuerzo**: bajo.

## Preguntas de producto abiertas

No resolubles desde el código. Van al usuario antes de `sdd-propose`.

1. **Duplicados soft-deleteados**: ¿una fuente con `deleted_at IS NOT NULL` y el mismo nombre cuenta como "ya existe"? Su nombre sigue físicamente en la tabla; nada en el código lo decide.
2. **Normalización del nombre**: hoy se guarda byte-exacto sin normalización. ¿El match es byte-exacto, con trim, y/o case-insensitive? Esto también determina si una constraint en DB necesitaría `lower(name)`.
3. **Formato del sufijo de versión**: no hay precedente. ¿Qué formato, y el candidato con sufijo se chequea también por colisión?
4. **Alcance del overwrite para tipos sin archivo**: `google_drive`/`openproject`/`transcript`/`video` no tienen ingesta funcional (transcript/video quedan en `pending_transcription` sin parsear; los otros dos no tienen downloader). ¿La detección y el overwrite aplican a los 5 tipos, o se acotan a `manual` — el único con una historia real de reemplazar bytes y re-ingestar?
5. **Colisiones entre tipos distintos**: ¿un upload `manual` nuevo puede "sobreescribir" una fuente de **otro** `source_type` que comparte el nombre, o la detección se restringe a coincidencias del mismo tipo? El dominio no modela esa relación — las fuentes solo se vinculan por `(project_id, name)`.
6. **Tolerancia a la condición de carrera**: ¿alcanza un chequeo solo a nivel aplicación (A.1) para el MVP, dejando una carrera concurrente estrecha abierta, o hace falta la constraint de DB (A.2) ya ahora?

## Riesgos

- **Carrera TOCTOU**: un chequeo puramente a nivel aplicación no impide que dos creaciones concurrentes con el mismo nombre pasen las dos. Hoy no hay constraint que lo atrape.
- **Overwrite concurrente del mismo destino**: el `SELECT ... FOR UPDATE` de Fence B no tiene lock timeout del lado de la ingesta — dos confirmaciones simultáneas **bloquean** en lugar de fallar. Riesgo de latencia/UX, no de corrección.
- **Objeto S3 huérfano**: si el overwrite permite cambiar el filename, nada purga el raw viejo. Hay que agregarlo explícitamente.
- **Desalineación de RBAC**: si el overwrite se modela como delete+create, exige tier DELETE para una operación presentada al usuario como parte de "crear".
- **Disciplina de columna sensible**: toda query nueva debe seguir el patrón de seleccionar solo columnas o claves JSONB nombradas, nunca el blob `config`.
- **Sin normalización de nombre hoy**: elegir match byte-exacto para el MVP puede sorprender a usuarios que tipean nombres casi idénticos con distinta capitalización o espacios.

## ¿Listo para proposal?

Sí, con las 6 preguntas resueltas primero — cambian materialmente tanto la forma de la query (alcance del soft-delete, normalización) como el diseño del overwrite (qué tipos entran, trade-off de identidad vs RBAC).

El entendimiento corregido de que **la re-ingesta es hoy código muerto** (ningún caller de producción reusa un `source_id` existente) es el hallazgo más determinante: el overwrite es cableado nuevo sobre maquinaria probada, no una llamada a una feature ya integrada.
