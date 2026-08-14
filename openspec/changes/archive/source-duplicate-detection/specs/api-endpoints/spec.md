# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`. Ambos requirements de abajo se copian
COMPLETOS desde esa spec merge (incluyendo su blockquote de reconciliación y todos sus
scenarios originales) y luego se editan — ninguna scenario ni cláusula original se elimina.

## MODIFIED Requirements

### Requirement: post-projects-sources

`POST /projects/{project_id}/sources` MUST validar el payload (nombre, `config`), autorizar
con `Action.WRITE`, persistir la `Source`, encolar el job de ingesta, y retornar HTTP 201 con
`{"source_id": "...", "job_id": "...", "status": "queued"}`. El endpoint es el **entregable
central de B3**.

> **Reconciliado con design §2.1 (B3.2):** el código devuelve **201** (no 202) con
> `{source_id, job_id, status}` (no `status_url`). El planning original decía 202/status_url;
> la decisión-gate G materializada en el design fija 201/status. La persistencia real de la
> `Source` y el encolado real se cablean en Fase 6 (cola) y Fase 9/10 (tabla); en B3.2 el
> endpoint fija el contrato con `QueuePort` (stub) inyectado.

Antes de persistir, el endpoint MUST ejecutar el chequeo de duplicado (capability
`source-duplicate-detection`) sobre `(project_id, name)`. Si hay conflicto y la solicitud no
trae una confirmación de resolución, MUST responder HTTP 409 con el contrato de conflicto
(`id`, `name`, `source_type` y disponibilidad de overwrite de la fuente en conflicto) en lugar
de persistir. La disponibilidad de sobrescritura MUST ser `false` en este endpoint para todos los
tipos, **incluido `manual`** — este camino no transporta bytes, así que no hay contenido nuevo con
el que sobrescribir (design.md D6, decisión 4). Una confirmación de sobrescritura recibida acá MUST NOT tener efecto — el campo se descarta en silencio (`CreateSourceRequest` no declara `model_config`, así que rige el `extra="ignore"` por defecto de Pydantic). MUST
ser rechazada. Si la solicitud confirma sufijo, MUST persistir con el nombre sufijado ya validado
como libre. La sobrescritura vive únicamente en `multipart-upload-manual-source`.

(Previously: el endpoint no chequeaba colisiones de `name` — dos fuentes con el mismo nombre
en el mismo proyecto se creaban en silencio.)

#### Scenario: POST /projects/{id}/sources con payload válido retorna 201

- **GIVEN** un JWT válido con rol `analyst` en `proj-1`
- **AND** body `{"name": "Test Doc", "config": {...}}`
- **WHEN** se hace `POST /projects/proj-1/sources`
- **THEN** la response es HTTP 201
- **AND** el body contiene `source_id` (UUID), `job_id` (str), `status` (str)
- _Verificación pytest:_ `test_post_sources_valid_returns_201` — assert `status_code == 201`; assert `"source_id" in body`

#### Scenario: POST /projects/{id}/sources sin auth retorna 401

- **GIVEN** una request sin header `Authorization`
- **WHEN** se hace `POST /projects/proj-1/sources`
- **THEN** la response es HTTP 401 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_sources_no_auth_returns_401`

#### Scenario: POST /projects/{id}/sources con viewer retorna 403

- **GIVEN** un JWT con rol `viewer` en `proj-1`
- **WHEN** se hace `POST /projects/proj-1/sources`
- **THEN** la response es HTTP 403 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_sources_viewer_returns_403`

#### Scenario: POST /projects/{id}/sources con config inválida retorna 422

- **GIVEN** un JWT con rol `analyst` y body con `config` inválido para el `source_type` (ver spec `source-config-schema`)
- **WHEN** se hace el POST
- **THEN** la response es HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_sources_invalid_config_returns_422`

#### Scenario: POST /projects/{id}/sources con name duplicado retorna 409 con el contrato de conflicto

- GIVEN una fuente activa "Informe" en `proj-1`
- WHEN se hace `POST /projects/proj-1/sources` con `name="informe"` (mismo nombre normalizado) sin confirmación de resolución
- THEN la respuesta es HTTP 409 con `id`, `name`, `source_type` y la disponibilidad de overwrite de la fuente en conflicto, y no se persiste ninguna fila nueva
- _Verificación pytest:_ `test_post_sources_duplicate_name_returns_409_conflict_contract`

#### Scenario: POST /projects/{id}/sources NUNCA ofrece sobrescritura

- GIVEN un conflicto de nombre detectado en el camino JSON, con cualquier `source_type` — incluido `manual`
- WHEN el servidor responde el 409
- THEN la disponibilidad de sobrescritura MUST ser `false`, y el sufijo MUST ser la única resolución ofrecida
- AND una confirmación de sobrescritura recibida por este endpoint MUST NOT tener efecto: nunca reutilizar un `source_id` existente ni encolar `ingest_source` contra él. El mecanismo es **descarte silencioso**, no rechazo con 422 — `CreateSourceRequest` no declara `model_config` y rige el `extra="ignore"` por defecto de Pydantic. Decir «rechazada» describiría un `extra="forbid"` que el código no tiene; el efecto observable exigido (409, `overwrite_available: false`, cero encolados, ninguna fila nueva) sí se cumple y está verificado en `test_api_endpoints.py`
- _Verificación pytest:_ `test_post_sources_conflict_never_offers_overwrite`

> **Por qué el camino JSON no sobrescribe** (design.md D6, decisión 4). Este endpoint no transporta
> bytes: no hay contenido nuevo con el que sobrescribir. Una "sobrescritura" acá sólo podría
> reencolar una ingesta sin material nuevo — y para `manual` por JSON el spec base ya documenta
> ese camino como conocidamente fallido (`still predictably ends failed, knowingly retained`).
> Ofrecerla sería prometer una operación que el pipeline no puede cumplir.
>
> **Corregido al pasar por `sdd-tasks`.** Una versión anterior de este bloque tenía un escenario
> (`test_post_sources_overwrite_confirmation_reuses_existing_source_id`) que afirmaba lo contrario:
> que confirmar sobrescritura en el POST reutilizaba el `source_id`. Contradecía la tabla de
> política del spec `source-duplicate-detection`, el D6 del design y la decisión 4. El escenario
> equivalente correcto vive en `multipart-upload-manual-source`
> (`test_upload_source_overwrite_confirmation_reuses_existing_source_id`). Se reemplaza por la
> afirmación inversa —y testeada— en lugar de borrarse, para que la ausencia de sobrescritura en
> este camino sea una garantía verificada y no un hueco que un cambio futuro reintroduzca sin que
> nadie lo note.

#### Scenario: POST /projects/{id}/sources confirmando sufijo crea con el nombre transformado

- GIVEN un conflicto con "Informe" y sufijo confirmado
- WHEN se reenvía la creación
- THEN la fuente se crea con `name = "Informe (2)"` (o el primer sufijo libre) y `status: "queued"`
- _Verificación pytest:_ `test_post_sources_suffix_confirmation_creates_with_transformed_name`

---

### Requirement: multipart-upload-manual-source

`POST /projects/{project_id}/sources/upload` MUST accept a `multipart/form-data` body
(`name`, `content_type`, `file`) for the `manual` source type, requiring `Action.WRITE`. Body
size MUST be capped at `upload_max_bytes` (env-configurable, default 26,214,400 bytes),
enforced by bounded reading of the request body — a declared `Content-Length` MUST NOT be
trusted as authority over the bytes actually consumed. On success it MUST store the file,
create the source (`status: "queued"`), enqueue ingestion, and return HTTP 201
`{source_id, job_id, status}`. `content_type` MUST be validated against the parser registry,
never a hardcoded list.

Before reading the file's bytes (`raw_bytes = await file_value.read()`), the endpoint MUST run
the duplicate check (capability `source-duplicate-detection`) over `(project_id, name)`. A
conflict without a resolution confirmation MUST respond HTTP 409 without having read any byte
of the file. An overwrite confirmation MUST upload the new bytes and enqueue `ingest_source`
reusing the `source_id` of the conflicting `manual` source (same `source_type`), inserting no
new row. A suffix confirmation MUST continue through this same path with the transformed name.

(Previously: the endpoint had no name-collision check — the file was always read and stored
under a fresh `source_id` regardless of an existing source sharing the name.)

#### Scenario: supported file type uploads and enqueues successfully

- GIVEN an analyst-authorized request with a PDF/DOCX/TXT part and a matching `content_type`
- WHEN `POST .../sources/upload` is called
- THEN the response is 201 with `source_id`, `job_id`, `status: "queued"`

#### Scenario: oversize body is rejected without buffering it whole

- GIVEN a body larger than `upload_max_bytes`, sent with a `Content-Length` that under-reports the true size
- WHEN the upload is submitted
- THEN the response is 413 before the full body is read or spooled to disk

#### Scenario: unsupported content_type is rejected against the registry

- GIVEN a `content_type` not present in the parser registry (e.g. `audio/mpeg`)
- WHEN the upload is submitted
- THEN the response is 415

#### Scenario: no auth returns 401, WRITE-insufficient role returns 403

- GIVEN a request without a token, or with a `viewer` role
- WHEN the upload is submitted
- THEN the response is 401 (no token) or 403 (viewer)

#### Scenario: storage failure leaves no partial source

- GIVEN the storage backend raises during upload
- WHEN the upload is submitted
- THEN no source row is created for that attempt

#### Scenario: enqueue failure after commit marks the source failed

- GIVEN storage succeeded and the source row committed, but enqueue then raises
- WHEN the upload completes
- THEN the source is marked `failed` and the response is 500

#### Scenario: the 4 JSON source types and JSON manual remain unaffected

- GIVEN `POST /projects/{project_id}/sources` with a JSON body for `google_drive`, `openproject`, `transcript`, `video`, or `manual`
- WHEN the request is submitted exactly as before this change
- THEN behavior is unchanged, including that a JSON `manual` source still predictably ends `failed` (knowingly retained, not addressed by this change)

#### Scenario: a name conflict is detected before any file byte is read

- GIVEN an existing `manual` source "Informe.pdf"
- WHEN a file "informe.pdf" is uploaded without a resolution confirmation
- THEN the response is 409 and no byte of the file was read or written to S3
- _Verificación pytest:_ `test_upload_source_duplicate_conflict_detected_before_reading_bytes`

#### Scenario: confirming overwrite uploads the new bytes reusing the existing source_id

- GIVEN a conflicting `manual` source with `source_id = S`
- WHEN overwrite is confirmed with a new file
- THEN the bytes are uploaded, `ingest_source` is enqueued with `source_id = S`, and no new row is inserted
- _Verificación pytest:_ `test_upload_source_overwrite_confirmation_reuses_existing_source_id`

#### Scenario: confirming suffix uploads the file under the transformed name

- GIVEN a conflict with a suffix confirmation
- WHEN the upload is resubmitted
- THEN the file is uploaded and the source is created with the suffixed name
- _Verificación pytest:_ `test_upload_source_suffix_confirmation_creates_with_transformed_name`
