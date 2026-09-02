# Spec: api-endpoints

> **Producido al archivar.** Esta spec es el resultado del merge de los deltas de tres cambios,
> aplicados en este orden (no negociable):
>
> ```
> bloque-3-api-ingesta  →  web-source-upload-and-delete  →  sources-debt-paydown
> ```
>
> Los tres deltas son **puramente aditivos** (`ADDED`) para esta capability: no hay bloques
> `MODIFIED` ni `REMOVED`, por lo que no hubo ninguna resolución destructiva. El texto de cada
> requirement se transcribe **verbatim** desde su delta de origen, incluidos los blockquotes de
> reconciliación y todas las líneas `_Verificación pytest:_`.
>
> **Cuarto change, agregado al archivar 2026-08-22 — este ya NO es puramente aditivo:**
> `query-project-existence-check` aportó un bloque `MODIFIED` sobre `post-query` (fix W8 — 403 para
> `project_id` fantasma, ANTES de invocar retrieval/generación). El delta llegó completo y sin
> degradación: los 8 scenarios pre-existentes se conservan + 1 nuevo (9 total). Ver fila 3 del mapa
> de abajo y la sección `RESTAURADO AL ARCHIVAR` para el detalle de esta única excepción a "nada
> restaurado".
>
> Los deltas de `bloque-3-api-ingesta` están redactados en español; los de agosto
> (`web-source-upload-and-delete`, `sources-debt-paydown`) en inglés. Se preserva el idioma
> original de cada uno — no se traduce nada al mergear.
>
> **Convención de encabezados:** una spec principal no es un delta, así que la distinción
> `ADDED` / `MODIFIED` deja de tener sentido una vez mergeado — todo requirement que sobrevive es
> simplemente un requirement. Los encabezados `## ADDED Requirements` de los deltas se renombran por
> lo tanto a un único **`## Requirements`**, y no se arrastra ningún `## MODIFIED Requirements`. El
> origen de cada requirement queda registrado en el mapa de procedencia de abajo.

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad | Requirements aportados |
|---|---|---|---|
| `bloque-3-api-ingesta` | base | §What Changes §2; §Decisiones G6 | 6 (`ADDED`) |
| `web-source-upload-and-delete` | 2.º | PRD §4.1, §4.2 step 2, §11.3 | 5 (`ADDED`) |
| `sources-debt-paydown` | 3.º | `design.md` — D7, D8 | 1 (`ADDED`) |
| | | **Total** | **12 requirements** |

### Mapa requirement → origen

| # | Requirement | Aportado por | Origen (`file:line`) |
|---|---|---|---|
| 1 | `dependency-require-action` | `bloque-3-api-ingesta` | `openspec/changes/bloque-3-api-ingesta/specs/api-endpoints/spec.md:32` |
| 2 | `post-projects-sources` | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/api-endpoints/spec.md:68` |
| 3 | `post-query` | `bloque-3-api-ingesta` → `MODIFIED` por `query-project-existence-check` | `.../bloque-3-api-ingesta/specs/api-endpoints/spec.md:106` → `openspec/changes/query-project-existence-check/specs/api-endpoints/spec.md:25` (403 para `project_id` fantasma; 8 scenarios base conservados + 1 nuevo, 9 total) |
| 4 | `post-documents-generate` | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/api-endpoints/spec.md:130` |
| 5 | `post-validate-test-case` | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/api-endpoints/spec.md:152` |
| 6 | `proyecto-invisible-retorna-403` | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/api-endpoints/spec.md:176` |
| 7 | `multipart-upload-manual-source` | `web-source-upload-and-delete` | `.../web-source-upload-and-delete/specs/api-endpoints/spec.md:13` |
| 8 | `uploaded-filename-sanitization` | `web-source-upload-and-delete` | `.../web-source-upload-and-delete/specs/api-endpoints/spec.md:61` |
| 9 | `delete-source-action-delete-tier` | `web-source-upload-and-delete` | `.../web-source-upload-and-delete/specs/api-endpoints/spec.md:79` |
| 10 | `supported-formats-endpoint` | `web-source-upload-and-delete` | `.../web-source-upload-and-delete/specs/api-endpoints/spec.md:115` |
| 11 | `list-sources-response-exposes-id` | `web-source-upload-and-delete` | `.../web-source-upload-and-delete/specs/api-endpoints/spec.md:133` |
| 12 | `list-sources-response-exposes-failure-code` | `sources-debt-paydown` | `.../sources-debt-paydown/specs/api-endpoints/spec.md:12` |

### Metadatos heredados de `bloque-3-api-ingesta`

| Campo | Valor |
|-------|-------|
| Capability | `api-endpoints` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.2 |
| Trazabilidad proposal | §What Changes §2 "Endpoints (contrato, sin lógica pesada)"; §Decisiones G6 (dependency de autorización parametrizada por acción) |
| Decisiones resueltas | G6: dependency `require(Action)` combina `get_current_claims` + `RbacService.authorize`; fail-closed (cualquier fallo → 401/403); matriz acción↔endpoint: `POST /sources`=WRITE, `POST /query`=READ, `POST /documents/generate`=WRITE, `POST /validate/test-case`=WRITE; `project_id` del path/body según endpoint |
| ADR relacionados | ADR-001 (FastAPI), ADR-002 (defensa en profundidad) |
| Archivos afectados | `apps/backend/src/mobeats_kb/api/routers/` (nuevo), `apps/backend/src/mobeats_kb/api/schemas/` (nuevo) |
| Depende de | B3.0 (gate GUC), B3.1 (RFC 7807), B2 (RbacService, get_current_claims) |
| Habilita | B3.4 (sources encola job), B5 (lógica RAG/generación cableada), B6 (frontend consume la API) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_rbac_endpoints.py apps/backend/tests/integration/test_api_endpoints.py -v --tb=short` |

### Metadatos heredados de `web-source-upload-and-delete`

| Field | Value |
|---|---|
| Capability | `api-endpoints` |
| Base spec | `openspec/changes/bloque-3-api-ingesta/specs/api-endpoints/spec.md` |
| Change | `web-source-upload-and-delete` |
| Design ref | `design.md` (revision 2) — D3, D4, D5, D6, D7, D10, D12, D13 |
| PRD traceability | §4.1, §4.2 step 2, §11.3 |

### Metadatos heredados de `sources-debt-paydown`

| Field | Value |
|---|---|
| Capability | `api-endpoints` |
| Base spec | `openspec/changes/web-source-upload-and-delete/specs/api-endpoints/spec.md` |
| Change | `sources-debt-paydown` |
| Design ref | `design.md` — D7, D8 |

---

## Nota de testing (Strict TDD) — heredada de `bloque-3-api-ingesta`

Tests en dos capas:
- **Unit tests** (`test_rbac_endpoints.py`): verifican la lógica de `require(Action)` con mocks de `RbacService` y `Claims` — sin HTTP, solo la dependency.
- **Integration tests** (`test_api_endpoints.py`): TestClient con JWT real (fixture de B2) + app completa; verifican que los 4 endpoints responden el contrato correcto y que RBAC opera en el path HTTP real.

El test MUST escribirse ANTES de crear el router. El test de `POST /projects/{id}/sources` sin auth MUST fallar (RED) porque el endpoint no existe aún; luego el router lo hace pasar (GREEN).

Runner: `uv run pytest apps/backend/tests/ -k "endpoint" -v --tb=short`

---

## Requirements

### Requirement: dependency-require-action

MUST existir una dependency de autorización parametrizada `require(action: Action)` que:
1. Extrae los `Claims` via `Depends(get_current_claims)`.
2. Extrae `project_id` del path o body de la request.
3. Llama `RbacService.authorize(claims, action, project_id)` (puro).
4. Si autorizado: retorna los `Claims` al handler.
5. Si no autenticado: propaga `AuthError` → 401.
6. Si no autorizado: propaga `ForbiddenError` → 403.

**`project_id is None` MUST lanzar `ForbiddenError` incondicionalmente (Previamente: un
`project_id` ausente hacía que `require()` devolviera los claims sin autorizar — fail-open
alcanzable en teoría, cerrado hoy solo por el guardián de endpoints). Esta rama era inalcanzable
antes de este cambio, así que cerrarla no altera el comportamiento de ningún endpoint existente.**

La dependency MUST ser fail-closed: cualquier excepción interna también resulta en 401 (nunca 200
por defecto).

#### Scenario: dependency require(WRITE) con rol suficiente retorna claims

- **GIVEN** `Claims` con `roles = {"proj-1": "analyst"}` y `project_id = "proj-1"`
- **WHEN** se invoca `require(Action.WRITE)` con esos claims
- **THEN** la dependency retorna los `Claims` sin lanzar excepción
- _Verificación pytest:_ `test_require_write_with_sufficient_role_returns_claims`

#### Scenario: dependency require(WRITE) con rol insuficiente lanza ForbiddenError

- **GIVEN** `Claims` con `roles = {"proj-1": "viewer"}`
- **WHEN** se invoca `require(Action.WRITE)` para `proj-1`
- **THEN** se lanza `ForbiddenError`
- _Verificación pytest:_ `test_require_write_viewer_role_raises_403`

#### Scenario: dependency require sin Claims lanza AuthError

- **GIVEN** una request sin header `Authorization`
- **WHEN** `get_current_claims` no puede extraer un token
- **THEN** se lanza `AuthError`
- _Verificación pytest:_ `test_require_no_auth_header_returns_401`

#### Scenario: require con project_id ausente rechaza incondicionalmente

- **GIVEN** un `project_id` que resuelve a `None` (path ausente y sin campo requerido en el body)
- **WHEN** se invoca `require(Action.READ)`
- **THEN** se lanza `ForbiddenError`, nunca los claims sin autorizar
- _Verificación pytest:_ `test_require_with_project_id_none_raises_forbidden_unconditionally`

---

### Requirement: post-projects-sources

`POST /projects/{project_id}/sources` MUST validar el payload (nombre, `config`), autorizar con `Action.WRITE`, persistir la `Source`, encolar el job de ingesta, y retornar HTTP 201 con `{"source_id": "...", "job_id": "...", "status": "queued"}`. El endpoint es el **entregable central de B3**.

> **Reconciliado con design §2.1 (B3.2):** el código devuelve **201** (no 202) con `{source_id, job_id, status}` (no `status_url`). El planning original decía 202/status_url; la decisión-gate G materializada en el design fija 201/status. La persistencia real de la `Source` y el encolado real se cablean en Fase 6 (cola) y Fase 9/10 (tabla); en B3.2 el endpoint fija el contrato con `QueuePort` (stub) inyectado.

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

---

### Requirement: post-query

`POST /query` MUST validar el payload (`question`, `project_id`, `top_k`, y ahora
`conversation_id` **opcional**), autorizar con `Action.READ`, y retornar HTTP 200 con
`QueryResponse`.

**Entrada.** `conversation_id` MUST ser opcional y, cuando viene, MUST ser un UUID válido; un valor
mal formado MUST responder 422 en `application/problem+json`. Ausente ⇒ la conversación **nace con
esta pregunta** y el endpoint devuelve su id (D2: **no hay `POST /conversations`**, para no elegir
entre un endpoint `Action.WRITE` que dejaría al `viewer` sin conversaciones y un segundo
endpoint READ-que-escribe, y para no producir conversaciones fantasma sin turnos). Presente ⇒ el
turno se agrega a esa conversación. Un `conversation_id` invisible bajo RLS —de otro dueño o
inexistente— MUST responder **404, no 403** (ver `conversacion-invisible-por-rls-responde-404-no-403`
en `conversation-endpoints`); un `project_id` fuera de `claims.project_ids` sigue respondiendo **403**
por `proyecto-invisible-retorna-403`, sin cambio. Un `project_id` presente en `claims.project_ids`
**pero AUSENTE como fila real en `projects`** MUST responder también **403**, en
`application/problem+json`, ANTES de invocar retrieval o generación (fix de W8; ver capacidad
`query-answering`, requirement `router-composition-root-set-tenant-guc-antes-de-retrieval`, paso 6)
— mismo código de estado que `proyecto-invisible-retorna-403`, mecanismo distinto (existencia en
base, no membresía en el token) y misma razón: no crear un oráculo de existencia distinguible entre
"no sos miembro" y "el proyecto no existe".

**Salida.** `QueryResponse` MUST agregar `conversation_id` y `message_id`, los dos UUID en formato
string generados por el servidor. MUST seguir emitiendo `answer`, `sources`, `status`, `usage` y
**los dos** campos de confianza: `confidence` **y** `retrieval_agreement`. `confidence` está
deprecado pero **no se puede dejar de emitir** — `api/schemas/query.py:84-103` documenta la cadena
de fallo exacta (el campo ausente llega como `undefined` a una pestaña ya abierta, la guarda
`confidence !== null` es verdadera y `confidence.toFixed(2)` revienta) y
`apps/frontend/tests/unit/ChatPanel.test.tsx` la fija.

**El endpoint conserva `Action.READ` aunque ahora escriba (D3), y eso es una decisión declarada, no
una omisión.** La fila que se escribe es el turno propio de quien pregunta: un efecto colateral de
una acción que ya está autorizado a ejecutar. Promoverlo a `Action.WRITE` le negaría al `viewer` la
posibilidad de consultar, una regresión real de producto fijada por escenario en
`query-answering` (`POST /query con rol viewer retorna 200`). La frontera real de la escritura la
impone RLS por `owner_user_id`, no el código de aplicación. MUST evaluarse como decisión por la lente de
review.

(Previamente: un `project_id` presente en `claims.project_ids` pero ausente de `projects` no tenía
ningún control declarado en este contrato — llegaba hasta el `INSERT` en `conversations`, violaba la
foreign key compuesta `(project_id, org_id)`, y la respuesta era un 500 genérico emitido después de
pagar la generación completa del LLM.)

> **Reconciliado con design §2.1 (B3.2) — nota histórica, se conserva:** campo `question` (no
> `query_text`); respuesta con `status: "not_implemented_until_b5"` (no `job_id: null`). El status
> explícito le dio a B6 una forma estable contra la cual desarrollar.
>
> **Reconciliación con el árbol vigente (este cambio):** la forma stub de B3 ya **no** es lo que el
> endpoint responde — `query-answering` la reemplazó por completo
> (`stub-not-implemented-reemplazado`, `contrato-completo-post-query-json-schema`) y el handler real
> devuelve `status: "ok"`. `not_implemented_until_b5` sobrevive únicamente como **default del modelo
> Pydantic** (`test_endpoint_schemas.py:113-119`, `test_query_schema.py:41-44`), nunca como
> respuesta del endpoint. Este delta no podía agregar campos a una forma que el requirement
> describía mal sin arrastrar la contradicción, así que la corrige explícitamente en vez de
> heredarla en silencio.


(Previamente: la columna se llamaba `owner_sub` y el GUC `app.current_user_sub`. El reset total de
datos de D1 hace el rename gratuito ahora: sin backfill y sin migracion de datos previos. La
conducta que este requirement fija no cambia; cambia el nombre de la columna y del GUC que nombra.)

#### Scenario: POST /query con rol READ retorna 200 con el contrato ampliado

- **GIVEN** un JWT con rol `viewer` en `proj-1` (viewer puede leer)
- **AND** body `{"question": "¿qué es X?", "project_id": "proj-1"}` sin `conversation_id`
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 200 con `status: "ok"`
- **AND** el body contiene `answer`, `sources`, `confidence`, `retrieval_agreement`,
  `conversation_id` y `message_id`
- **AND** `conversation_id` y `message_id` son UUID en formato string
- _Verificación pytest:_ `test_post_query_returns_200_with_conversation_and_message_ids`

#### Scenario: POST /query sin auth retorna 401

- **GIVEN** una request sin token
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 401 problem+json
- _Verificación pytest (existente, sin renombrar):_ `test_post_query_no_auth_returns_401`

#### Scenario: POST /query sin conversation_id crea la conversación y devuelve su id

- **GIVEN** un JWT válido y ninguna conversación previa del solicitante en `proj-1`
- **WHEN** se hace `POST /query` sin `conversation_id`
- **THEN** HTTP 200 con `conversation_id` y `message_id`
- **AND** `GET /projects/proj-1/conversations` devuelve exactamente una conversación, con ese `id`,
  `message_count == 1` y el título derivado de la pregunta
- _Verificación pytest:_ `test_post_query_without_conversation_id_creates_one_and_returns_ids`

#### Scenario: POST /query con conversation_id agrega el turno a la misma conversación

- **GIVEN** una conversación propia creada por un `POST /query` anterior
- **WHEN** se hace un segundo `POST /query` con ese `conversation_id`
- **THEN** HTTP 200 y el `conversation_id` devuelto es el mismo
- **AND** el `message_id` devuelto es distinto del anterior
- **AND** el detalle de la conversación devuelve dos turnos con `turn_index` 0 y 1
- _Verificación pytest:_ `test_post_query_with_conversation_id_appends_turn_to_same_conversation`

#### Scenario: POST /query con conversation_id de otro dueño retorna 404 y no escribe nada

- **GIVEN** dos personas de la misma organización y una conversación del dueño B
- **WHEN** el dueño A hace `POST /query` con el `conversation_id` de B
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** no se creó ninguna conversación nueva para A
- **AND** la conversación de B no ganó ningún turno
- _Verificación pytest:_ `test_post_query_with_foreign_conversation_id_returns_404_and_writes_nothing`

#### Scenario: POST /query con conversation_id mal formado retorna 422

- **GIVEN** un JWT válido
- **WHEN** se hace `POST /query` con `conversation_id` que no es un UUID
- **THEN** HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_query_with_malformed_conversation_id_returns_422`

#### Scenario: un viewer conserva la consulta y por lo tanto puede tener conversaciones

- **GIVEN** un JWT con rol `viewer` en `proj-1`
- **WHEN** se hace `POST /query` sin `conversation_id`
- **THEN** HTTP 200 (D3: el endpoint escribe pero sigue autorizando con `Action.READ`)
- **AND** la conversación creada le pertenece y aparece en su listado
- _Verificación pytest:_ `test_post_query_with_viewer_role_persists_its_own_turn`

#### Scenario: la respuesta conserva los dos campos de confianza junto a los ids nuevos

- **GIVEN** un pipeline RAG que produce `confidence = 0.78`
- **WHEN** se hace `POST /query`
- **THEN** el body trae `confidence == 0.78` y `retrieval_agreement == 0.78`
- **AND** además `conversation_id` y `message_id`
- _Verificación pytest:_ `test_post_query_keeps_confidence_and_retrieval_agreement_with_conversation_ids`

#### Scenario: POST /query con project_id fantasma en projects responde 403 y no escribe nada (new)

- **GIVEN** un JWT válido cuyo `project_ids` incluye un `project_id` ausente de `projects`
- **WHEN** `POST /query` con ese `project_id` y sin `conversation_id`
- **THEN** HTTP 403 en `application/problem+json`
- **AND** no se creó ninguna fila en `conversations` ni en `conversation_messages`
- _Verificación pytest:_ `test_post_query_with_phantom_project_id_returns_403_and_writes_nothing`

### Requirement: post-documents-generate

`POST /documents/generate` MUST validar el payload, autorizar con `Action.WRITE`, encolar el job de generación, y retornar HTTP 202 con `{"job_id": "...", "status_url": "/jobs/{job_id}"}`. La generación real de DOCX/PDF es B5.

#### Scenario: POST /documents/generate con WRITE retorna 202 con job_id

- **GIVEN** un JWT con rol `project_manager` en `proj-1`
- **AND** body `{"project_id": "proj-1", "template": "report", "parameters": {}}`
- **WHEN** se hace `POST /documents/generate`
- **THEN** la response es HTTP 202
- **AND** el body contiene `job_id` y `status_url`
- _Verificación pytest:_ `test_post_documents_generate_returns_202`

#### Scenario: POST /documents/generate sin permiso WRITE retorna 403

- **GIVEN** un JWT con rol `viewer`
- **WHEN** se hace `POST /documents/generate`
- **THEN** la response es HTTP 403 problem+json
- _Verificación pytest:_ `test_post_documents_generate_viewer_returns_403`

---

### Requirement: post-validate-test-case

`POST /validate/test-case` MUST validar el payload, autorizar con `Action.WRITE`, y retornar HTTP 200 con el contrato (`{"is_valid": null, "issues": [], "status": "not_implemented_until_b5"}`). El validador real es B5.

> **Reconciliado con design §2.1 (B3.2):** campo `is_valid` (no `valid`) y valor `null` con `status: "not_implemented_until_b5"` — el validador real es B5; en B3 el endpoint solo fija el contrato.

#### Scenario: POST /validate/test-case con WRITE retorna 200 con contrato

- **GIVEN** un JWT con rol `qa` en `proj-1`
- **AND** body `{"project_id": "proj-1", "test_case": {"steps": []}}`
- **WHEN** se hace `POST /validate/test-case`
- **THEN** la response es HTTP 200
- **AND** el body tiene la forma `{"is_valid": null, "issues": [], "status": "not_implemented_until_b5"}`
- _Verificación pytest:_ `test_post_validate_test_case_returns_200_contract`

#### Scenario: POST /validate/test-case sin auth retorna 401

- **GIVEN** una request sin token
- **WHEN** se hace `POST /validate/test-case`
- **THEN** la response es HTTP 401 problem+json
- _Verificación pytest:_ `test_post_validate_no_auth_returns_401`

---

### Requirement: proyecto-invisible-retorna-403

Un `project_id` que no corresponde a ningún proyecto del que el usuario sea miembro MUST retornar HTTP 403 en formato problem+json. **Decisión de seguridad confirmada en B3.2 (no existence oracle):** se unifica en 403 — NO se distingue "el proyecto no existe" de "existe pero no sos miembro". Devolver 404 para uno y 403 para otro filtraría la existencia de proyectos de otra org. El `RbacService.authorize` ya lanza `ForbiddenError` (→ 403) ante un `project_id` ausente de `claims.project_ids`, sin consultar si el proyecto existe.

#### Scenario: POST /projects/{id}/sources con project_id no visible retorna 403

- **GIVEN** un JWT con rol `analyst` en `proj-1`
- **AND** `proj-2` existe pero pertenece a otra org
- **WHEN** se hace `POST /projects/proj-2/sources`
- **THEN** la response es HTTP 403 en formato problem+json (sin revelar si `proj-2` existe)
- _Verificación pytest:_ `test_post_sources_invisible_project_returns_403`

---

### Requirement: multipart-upload-manual-source

`POST /projects/{project_id}/sources/upload` MUST accept a `multipart/form-data` body (`name`, `content_type`, `file`) for the `manual` source type, requiring `Action.WRITE`. Body size MUST be capped at `upload_max_bytes` (env-configurable, default 26,214,400 bytes), enforced by bounded reading of the request body — a declared `Content-Length` MUST NOT be trusted as authority over the bytes actually consumed. On success it MUST store the file, create the source (`status: "queued"`), enqueue ingestion, and return HTTP 201 `{source_id, job_id, status}`. `content_type` MUST be validated against the parser registry, never a hardcoded list.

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

---

### Requirement: uploaded-filename-sanitization

An uploaded file's name MUST be sanitized (Unicode NFD-normalized, diacritics stripped, unsafe characters replaced, path segments removed) before it is used anywhere. The sanitized name — never the raw browser-supplied name — MUST be the one embedded in the stored object's key AND the one that later appears in each resulting chunk's citation `source_url`.

#### Scenario: a real-world filename with diacritics, spaces, and parentheses is sanitized consistently

- GIVEN an uploaded file named `"3ksys - Moova - Documento BRD Técnico (BRD-DEV-006).pdf"`
- WHEN the source is created and later ingested
- THEN the sanitized name (no diacritics, no unsafe characters) appears both in the object's storage key and in the `source_url` of every resulting chunk citation

#### Scenario: a path-traversal filename is neutralized

- GIVEN an uploaded file whose declared name contains `../` or a directory separator
- WHEN the source is created
- THEN only the sanitized basename is used — no path segment escapes the source's own key prefix

---

### Requirement: delete-source-action-delete-tier

`DELETE /projects/{project_id}/sources/{source_id}` MUST require `Action.DELETE` (held only by `org_admin` and `project_manager`) — `Action.WRITE`-only roles (`analyst`, `qa`) MUST be refused. On success it soft-deletes the source row and its chunks, purges the OpenSearch documents and the raw S3 object for that source, and returns 204. Repeating the call on an already-deleted source MUST also return 204 and MUST re-run both purges (idempotent recovery path). A source id not visible to the caller's project MUST return 404. A purge failure occurring after the database commit MUST surface as a non-2xx error, never a silent 204.

#### Scenario: delete succeeds and purges every trace of the raw object

- GIVEN an existing source owned by the caller's project
- WHEN a project_manager or org_admin calls DELETE on it
- THEN the response is 204, the source's chunks are soft-deleted, its OpenSearch documents are gone, and zero raw S3 objects remain for that source

#### Scenario: repeat delete is idempotent and re-runs both purges

- GIVEN a source already soft-deleted
- WHEN DELETE is called again on the same id
- THEN the response is 204 again, the original `deleted_at` is preserved, and both purge operations run again

#### Scenario: unknown or foreign source returns 404

- GIVEN a source id that does not exist or belongs to another project
- WHEN DELETE is called
- THEN the response is 404

#### Scenario: a WRITE-only role is refused

- GIVEN a caller with only `Action.WRITE` (`analyst` or `qa`)
- WHEN DELETE is called
- THEN the response is 403

#### Scenario: a purge failure after commit surfaces as an error, not a silent success

- GIVEN the database soft-delete already committed, but the OpenSearch purge then raises
- WHEN the DELETE completes
- THEN the response is a 500-class error, not 204

---

### Requirement: markdown-uploads-accepted

Once `text/markdown` is registered in the parser registry, `POST /projects/{project_id}/sources/upload` MUST accept it like any other registered content type (previously returned 415), and `GET /projects/{project_id}/sources/formats` MUST list it with its label and extension — with zero code changes to either endpoint, per the existing registry-driven requirements.

#### Scenario: a markdown upload is now accepted instead of rejected

- GIVEN an analyst-authorized request with a `.md` file and `content_type: text/markdown`
- WHEN `POST .../sources/upload` is called
- THEN the response is 201 with `source_id`, `job_id`, `status: "queued"` (previously 415)

#### Scenario: /formats lists the new entry

- GIVEN a caller with at least `Action.READ` on the project
- WHEN `GET .../sources/formats` is called
- THEN the response includes an entry for `text/markdown`, with a label and extensions

---

### Requirement: supported-formats-endpoint

`GET /projects/{project_id}/sources/formats` MUST require `Action.READ` and return `200 {formats: [{content_type, label, extensions}], max_bytes}`. The `formats` list MUST be derived from the parser registry — it MUST NOT be hardcoded in this endpoint or duplicated from any other list, so adding a supported format elsewhere requires no change here.

#### Scenario: authenticated read returns the current registry-backed list

- GIVEN a caller with at least `Action.READ` on the project
- WHEN `GET .../sources/formats` is called
- THEN the response is 200 with one entry per currently supported registry format, plus `max_bytes`

#### Scenario: unauthenticated request is rejected

- GIVEN a request without a token
- WHEN `GET .../sources/formats` is called
- THEN the response is 401

---

### Requirement: list-sources-response-exposes-id

The response items of `GET /projects/{project_id}/sources` MUST include the source's unique identifier, so a specific row can be targeted for deletion.

#### Scenario: list item contains the source id

- GIVEN at least one source exists for the project
- WHEN `GET /projects/{project_id}/sources` is called
- THEN each item in the response includes an `id` matching the source's actual identifier

---

### Requirement: list-sources-response-exposes-failure-code

The response items of `GET /projects/{project_id}/sources` MUST include a failure classification for sources in status `failed`, drawn from a closed, predefined set of codes. A failure that does not match any known class MUST be reported under a generic fallback code within that same closed set — never as free text. The raw diagnostic string stored server-side, and any credential or configuration value stored alongside it, MUST NEVER appear anywhere in the response.

#### Scenario: a recognized failure exposes its mapped code

- GIVEN a source in status `failed` whose stored diagnostic matches a known failure class
- WHEN `GET /projects/{project_id}/sources` is called
- THEN the corresponding item carries the mapped code from the closed set

#### Scenario: an unrecognized failure exposes the generic fallback code, never the raw text

- GIVEN a source in status `failed` whose stored diagnostic matches no known class
- WHEN the list is requested
- THEN the item carries the generic fallback code, and the response body does not contain the raw diagnostic text

#### Scenario: a non-failed source carries no failure code

- GIVEN a source not in status `failed`
- WHEN the list is requested
- THEN the item's failure classification is absent or null

#### Scenario: a stored credential never reaches the response

- GIVEN a source whose stored configuration includes a credential alongside its diagnostic
- WHEN the list is requested
- THEN the credential value does not appear anywhere in the response body

---

### Requirement: require-org-para-endpoints-de-alcance-organizacion

MUST existir `require_org(action: Action)`, que autoriza contra el grant de alcance `org` del
llamante y MUST NOT resolver ni exigir `project_id`. Todo endpoint protegido de este cambio MUST
usar `require()` **o** `require_org()`; el guardián existente se generaliza a ese invariante y su
piso de sanidad (`>= 4`) sube.

#### Scenario: require_org autoriza sin mirar project_id

- **GIVEN** un usuario con grant de alcance `org` y rol `org_admin`
- **WHEN** se invoca `require_org(Action.ADMIN)`
- **THEN** retorna los claims sin exigir `project_id` en ningún lado de la request
- _Verificación pytest:_ `test_require_org_authorizes_without_project_id`

#### Scenario: el guardián acepta require_org como decisión de autorización válida

- **GIVEN** un endpoint protegido que usa `require_org()` en vez de `require()`
- **WHEN** corre el guardián generalizado
- **THEN** no lo marca como bypass, y sigue exigiendo `project_id` en los que usan `require()`
- _Verificación pytest:_ `test_guard_accepts_require_org_as_valid_authorization_decision`

---

### Requirement: get-users-gestion-de-org-admin

`GET /users` MUST autorizar con `require_org(Action.ADMIN)` y devolver, por usuario: fila completa
(email, `status`, `display_name`) + sus grants + estado.

#### Scenario: viewer no puede listar la gestión de usuarios

- **GIVEN** un token de rol `viewer`
- **WHEN** `GET /users`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_get_users_management_viewer_returns_403`

#### Scenario: org_admin lista usuarios con rol y estado

- **GIVEN** un token con grant de alcance org y rol `org_admin`
- **WHEN** `GET /users`
- **THEN** HTTP 200 y cada item incluye `role` y `status`
- _Verificación pytest:_ `test_get_users_management_admin_returns_role_and_status`

---

### Requirement: get-users-directory-solo-autenticado-sin-datos-sensibles

`GET /users/directory` MUST autorizar solo con `Depends(get_current_claims)` (sin `require()` ni
`require_org()`) y devolver `{id, display_name, email}` de usuarios `status='active'` — y **nada
más**: NUNCA `role`, `status` ni `idp_subject`.

#### Scenario: un viewer puede leer el directorio para elegir destinatario

- **GIVEN** un token de rol `viewer`
- **WHEN** `GET /users/directory`
- **THEN** HTTP 200
- _Verificación pytest:_ `test_get_users_directory_viewer_returns_200`

#### Scenario: el directorio no expone role, status ni idp_subject

- **GIVEN** un token válido cualquiera
- **WHEN** `GET /users/directory`
- **THEN** ningún item del body contiene las claves `role`, `status` ni `idp_subject`
  (aserción sobre claves ausentes, no solo sobre las presentes)
- _Verificación pytest:_ `test_get_users_directory_payload_omits_role_status_idp_subject`

---

### Requirement: post-users-crea-usuario-pending-con-rol

`POST /users` MUST autorizar con `require_org(Action.ADMIN)`, validar `{email, role}`, y crear la
fila `status='pending'` más su grant. Un email ya existente MUST responder 409, no 500.

#### Scenario: crear usuario nuevo devuelve 201 en pending

- **GIVEN** un admin y un email sin fila previa
- **WHEN** `POST /users` con `{email, role: "viewer"}`
- **THEN** HTTP 201, la fila queda `status='pending'`
- _Verificación pytest:_ `test_post_users_creates_pending_user_with_grant`

#### Scenario: crear usuario con email ya existente responde 409

- **GIVEN** un email con fila existente
- **WHEN** `POST /users` con ese email
- **THEN** HTTP 409, no 500
- _Verificación pytest:_ `test_post_users_duplicate_email_returns_409_not_500`

---

## RESTAURADO AL ARCHIVAR

**Nada, para los primeros tres deltas.** Los tres deltas originales de esta capability son
puramente aditivos (`ADDED`), no hay ningún bloque `MODIFIED` ni `REMOVED` entre ellos, y por lo
tanto ningún requirement fue sobrescrito ni condensado. Ese merge es la concatenación literal de
los 12 requirements en orden de cadena.

**Única excepción, agregada al archivar 2026-08-22:** el cuarto change, `query-project-existence-check`,
sí trae un bloque `MODIFIED` sobre `post-query` (fix W8). El delta llegó **completo y sin
degradación** — no hubo contenido de la base que perder ni restaurar: los 8 scenarios
pre-existentes de `post-query` se conservan verbatim y se agrega 1 nuevo (9 total). No aplica
ninguna restauración porque no hubo nada que el delta omitiera.

---

## Observaciones y huecos registrados al archivar

> **1. HUECO DE CONTRATO — `GET /projects/{project_id}/sources` no está especificado en ningún spec del repositorio.**
>
> Dos requirements de esta capability legislan sobre los *items de la respuesta* de ese endpoint:
> - `list-sources-response-exposes-id`, aportado por `web-source-upload-and-delete`
>   (`openspec/changes/web-source-upload-and-delete/specs/api-endpoints/spec.md:133-141`)
> - `list-sources-response-exposes-failure-code`, aportado por `sources-debt-paydown`
>   (`openspec/changes/sources-debt-paydown/specs/api-endpoints/spec.md:12-38`)
>
> Sin embargo **ningún spec define el endpoint GET de listado en sí**. `bloque-3-api-ingesta`
> especifica únicamente `dependency-require-action`, `post-projects-sources`, `post-query`,
> `post-documents-generate`, `post-validate-test-case` y `proyecto-invisible-retorna-403`; los
> deltas de agosto agregan `POST .../sources/upload`, `DELETE .../sources/{source_id}` y
> `GET .../sources/formats`, pero no el listado.
>
> Consecuencia: ambos requirements quedan anclados a un endpoint sin contrato propio — su
> autorización requerida, la forma completa del item, la paginación y los filtros no están
> normados en ninguna parte. **No se inventa el requirement faltante al archivar.** Se registra
> el hueco para que un cambio futuro especifique el endpoint de listado.

> **2. Divergencia `ManualConfig` ↔ frontend — retenida a sabiendas, NO reconciliada.**
>
> La capability `source-config-schema` congela `ManualConfig` como `{filename, content_type}`,
> mientras que el frontend eliminó el campo de texto libre `filename`. Esa divergencia está
> **explícita y conscientemente retenida**: el último scenario de
> `multipart-upload-manual-source` ("the 4 JSON source types and JSON manual remain unaffected")
> declara que un source `manual` creado por JSON *"still predictably ends `failed` (knowingly
> retained, not addressed by this change)"*. Ese texto se preserva **verbatim** en este merge y
> **no se reconcilia** al archivar.

> **3. Estilo de verificación de tests entre cadenas.**
>
> Los requirements de `bloque-3-api-ingesta` mapean cada scenario a un test nombrado mediante
> líneas `_Verificación pytest:_` (regla `openspec/config.yaml:47` — "Cada spec debe mapear a al
> menos un caso de prueba futuro"). Los deltas de agosto usan Given/When/Then sin nombrar el test:
> el mapeo a caso de prueba queda al nivel del scenario. Se preserva tal como fue redactado — **no
> se inventan nombres de test al archivar**. Ninguna línea `_Verificación_` existente fue
> eliminada en el merge.
