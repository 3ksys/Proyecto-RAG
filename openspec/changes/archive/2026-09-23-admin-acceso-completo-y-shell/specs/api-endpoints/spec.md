# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`.

- **ADDED** `la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`: la regla única de
  autorización de las dos pantallas, con su guard estructural.
- **MODIFIED** (bloques copiados **enteros**):
  - `post-collections-sources` y `multipart-upload-manual-source`: crear y subir pasan del permiso
    de plataforma `gestionar_fuentes_propias` al **sujeto Admin**;
  - `supported-formats-endpoint` y `markdown-uploads-accepted`: `/formats` deja de ser `require()`
    sin permiso;
  - `get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset`: su párrafo de
    **Autorización** y su nota del bucket sin colección quedaban colgados;
  - `post-areas-crea-area-con-tres-carpetas-y-tres-niveles`: siembra los grants del Admin.

**No cambian, y por qué:** `delete-source-action-delete-tier` ya exige el sujeto Admin.
`GET /collections` **no** se gatea: es la fuente del selector del chat, y los demás roles siguen
consultando según su alcance. `dependency-require-action` usa `gestionar_fuentes_propias` sólo
como **ejemplo** de permiso nombrado; si `design` retira la clave del catálogo, esos dos scenarios
MUST reescribirse en el mismo commit (ver el reporte de la fase).

## ADDED Requirements

### Requirement: la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin

Toda ruta de la superficie de **Gestión de fuentes** y de **Sincronización de documentos** MUST
autorizar con el control de **sujeto Admin** que ya existe (`require_admin_subject()`,
`api/dependencies/rbac.py:459`):

| Ruta | Antes |
|---|---|
| `GET /collections/{collection_id}/sources` | `require()` sin permiso |
| `POST /collections/{collection_id}/sources` | `require("gestionar_fuentes_propias")` |
| `POST /collections/{collection_id}/sources/upload` | `require("gestionar_fuentes_propias")` |
| `GET /collections/{collection_id}/sources/formats` | `require()` sin permiso |
| `DELETE /collections/{collection_id}/sources/{source_id}` | ya era sujeto Admin, sin cambio |
| `GET /collections/{collection_id}/drive-sync-events` | `require()` sin permiso |

El control es **conjuntivo**: la colección del path MUST estar en el conjunto resuelto del llamante
**y** el llamante MUST ser el sujeto Admin. **No es un atajo por condición de administrador** en el
sentido que prohíbe `rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado`: no concede
nada por ser Admin, sólo restringe. Un Admin sin la colección en su conjunto resuelto recibe 403
igual que cualquiera.

**MUST NOT** introducirse ninguna clave de permiso nueva, ni reusarse una de las 6 de
administración. **Tener `gestionar_fuentes_propias` MUST NOT habilitar a un sujeto Área+Nivel en
ninguna de estas rutas.** Qué pasa con esa clave en el catálogo —retirarla o dejarla sin efecto—
lo decide `design`; los dos mecanismos cumplen este requirement.

Esto **cierra la exposición del bucket sin colección** de la bitácora: `unattributed=true` devuelve
eventos de alcance organización, y hasta este cambio los leía cualquiera con **una** colección en su
alcance. Ahora los lee sólo el Admin.

Las rutas MUST seguir siendo colección-scopeadas, que es lo que mantiene su cobertura por el
guardrail de rutas protegidas.

#### Scenario: un Miembro con los 5 permisos de plataforma es rechazado en cada ruta

- **GIVEN** un sujeto Área+Nivel con la colección en su conjunto resuelto y los 5 permisos de
  plataforma concedidos, incluido `gestionar_fuentes_propias`
- **WHEN** llama a cada una de las seis rutas de la tabla
- **THEN** las seis responden 403 en `application/problem+json`
- _Verificación pytest:_ `test_a_member_is_refused_on_every_sources_and_drive_sync_route` — **a crear**
  (parametrizado sobre las seis; con los 5 permisos concedidos, porque sin ellos el test no distingue
  el gate de sujeto del gate de permiso)

#### Scenario: el Admin llega a cada ruta, incluida la subida manual

- **GIVEN** el sujeto Admin con la colección en su conjunto resuelto
- **WHEN** lista fuentes, pide `/formats`, sube un archivo `manual` y pide la bitácora
- **THEN** responde 200, 200, 201 y 200
- _Verificación pytest:_ `test_the_admin_subject_reaches_every_sources_and_drive_sync_route` — **a crear**
  (la subida es el caso que hoy da 403 al Admin: nunca ejerce claves de plataforma,
  `access_resolution.py:295-296`)

#### Scenario: el Admin fuera de su conjunto resuelto es rechazado

- **GIVEN** el sujeto Admin y una colección que **no** está en su conjunto resuelto (por ejemplo,
  una sin sensibilidad)
- **WHEN** llama a `GET /collections/{id}/sources`
- **THEN** responde 403
- _Verificación pytest:_ `test_the_admin_subject_is_refused_on_a_collection_outside_its_resolved_set` — **a crear**

#### Scenario: el bucket sin colección ya no se le entrega a un Miembro

- **GIVEN** un sujeto Área+Nivel con una colección en su alcance, y eventos sin colección en su org
- **WHEN** pide la bitácora con `unattributed=true`
- **THEN** responde 403 y no recibe ningún evento
- _Verificación pytest:_ `test_the_unattributed_bucket_is_refused_to_a_member` — **a crear**

#### Scenario: ninguna ruta de las dos superficies queda sin el control de sujeto Admin

- **GIVEN** las rutas registradas en la app bajo `/collections/{collection_id}/sources` y
  `/collections/{collection_id}/drive-sync-events`
- **WHEN** se inspecciona su dependencia de autorización
- **THEN** todas usan el control de sujeto Admin, y ninguna usa `require()`
- _Verificación pytest:_ `test_every_sources_and_drive_sync_route_requires_the_admin_subject` — **a crear**
  (guard estructural; MUST llevar aserción anti-vacuidad —que encuentra al menos las seis rutas—,
  porque un filtro de ruta que no matchea nada pasa siempre)

## MODIFIED Requirements

### Requirement: post-collections-sources

(Renamed from `post-projects-sources` — ADR-040 rename-restante, task 3.5. Reason and migration:
see `openspec/changes/adr-040-rename-restante/specs/api-endpoints/spec.md`.)

`POST /collections/{collection_id}/sources` MUST validar el payload (nombre, `config`), autorizar con
el control de **sujeto Admin** (`la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`),
persistir la `Source`, encolar el job de ingesta, y retornar HTTP 201 con
`{"source_id": "...", "job_id": "...", "status": "queued"}`. El endpoint es el **entregable central
de B3**.
(Previously: autorizaba con `require("gestionar_fuentes_propias")` (`api/routers/sources.py:148`),
un permiso de plataforma que el Admin nunca ejerce; previamente `Action.WRITE`.)

> **Reconciliado con design §2.1 (B3.2):** el código devuelve **201** (no 202) con `{source_id, job_id, status}` (no `status_url`). El planning original decía 202/status_url; la decisión-gate G materializada en el design fija 201/status. La persistencia real de la `Source` y el encolado real se cablean en Fase 6 (cola) y Fase 9/10 (tabla); en B3.2 el endpoint fija el contrato con `QueuePort` (stub) inyectado.

#### Scenario: POST /collections/{id}/sources con payload válido retorna 201

- **GIVEN** un JWT válido del **sujeto Admin** con `proj-1` en su conjunto resuelto
- **AND** body `{"name": "Test Doc", "config": {...}}`
- **WHEN** se hace `POST /collections/proj-1/sources`
- **THEN** la response es HTTP 201
- **AND** el body contiene `source_id` (UUID), `job_id` (str), `status` (str)
- _Verificación pytest:_ `test_post_sources_admin_returns_201` (`tests/integration/test_api_endpoints.py`) —
  **renombrado** desde `test_post_sources_analyst_returns_201`, que con este cambio cambia de conducta:
  su sujeto no es Admin y pasa a recibir 403. Assert `status_code == 201`; assert `"source_id" in body`.

#### Scenario: POST /collections/{id}/sources sin auth retorna 401

- **GIVEN** una request sin header `Authorization`
- **WHEN** se hace `POST /collections/proj-1/sources`
- **THEN** la response es HTTP 401 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_sources_no_auth_returns_401`

#### Scenario: POST /collections/{id}/sources con un sujeto que no es Admin retorna 403

- **GIVEN** un JWT de un sujeto Área+Nivel con `proj-1` en su conjunto resuelto y
  `gestionar_fuentes_propias` concedido
- **WHEN** se hace `POST /collections/proj-1/sources`
- **THEN** la response es HTTP 403 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_sources_viewer_returns_403` — **EXISTENTE**; sigue en 403, y
  MUST declarar un sujeto **con** el permiso concedido, o no distingue el gate nuevo del viejo
  (Previously: el GIVEN era *"un JWT con rol `viewer` en `proj-1`"*.)

#### Scenario: POST /collections/{id}/sources con config inválida retorna 422

- **GIVEN** un JWT del sujeto Admin y body con `config` inválido para el `source_type` (ver spec `source-config-schema`)
- **WHEN** se hace el POST
- **THEN** la response es HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_sources_invalid_config_returns_422` — **EXISTENTE**; MUST usar
  el sujeto Admin, o el 403 llega antes que la validación
  (Previously: el GIVEN era *"un JWT con rol `analyst`"*.)

---

### Requirement: multipart-upload-manual-source

`POST /collections/{collection_id}/sources/upload` MUST accept a `multipart/form-data` body (`name`, `content_type`, `file`) for the `manual` source type, authorizing with the **Admin subject** check (`la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`). The Admin subject is the **only** caller that can upload a document by hand. Body size MUST be capped at `upload_max_bytes` (env-configurable, default 26,214,400 bytes), enforced by bounded reading of the request body — a declared `Content-Length` MUST NOT be trusted as authority over the bytes actually consumed. On success it MUST store the file, create the source (`status: "queued"`), enqueue ingestion, and return HTTP 201 `{source_id, job_id, status}`. `content_type` MUST be validated against the parser registry, never a hardcoded list.
(Previously: authorized with `require("gestionar_fuentes_propias")` (`api/routers/sources.py:702`), a platform permission the Admin subject never exercises, so nobody but a Member could upload; previously `Action.WRITE`.)

#### Scenario: supported file type uploads and enqueues successfully

- GIVEN a request from the **Admin subject** with the collection in its resolved set, with a PDF/DOCX/TXT part and a matching `content_type`
- WHEN `POST .../sources/upload` is called
- THEN the response is 201 with `source_id`, `job_id`, `status: "queued"`
- _Verificación pytest:_ `test_the_admin_subject_reaches_every_sources_and_drive_sync_route` (see the ADDED requirement)

#### Scenario: oversize body is rejected without buffering it whole

- GIVEN a body larger than `upload_max_bytes`, sent with a `Content-Length` that under-reports the true size
- WHEN the upload is submitted
- THEN the response is 413 before the full body is read or spooled to disk

#### Scenario: unsupported content_type is rejected against the registry

- GIVEN a `content_type` not present in the parser registry (e.g. `audio/mpeg`)
- WHEN the upload is submitted
- THEN the response is 415

#### Scenario: no auth returns 401, a caller that is not the Admin subject returns 403

- GIVEN a request without a token, or from an Área+Nivel subject holding `gestionar_fuentes_propias`
- WHEN the upload is submitted
- THEN the response is 401 (no token) or 403 (not the Admin subject)
- (Previously: *"or with a `viewer` role … 403 (viewer)"*.)

#### Scenario: storage failure leaves no partial source

- GIVEN the storage backend raises during upload
- WHEN the upload is submitted
- THEN no source row is created for that attempt

#### Scenario: enqueue failure after commit marks the source failed

- GIVEN storage succeeded and the source row committed, but enqueue then raises
- WHEN the upload completes
- THEN the source is marked `failed` and the response is 500

#### Scenario: the 4 JSON source types and JSON manual remain unaffected

- GIVEN `POST /collections/{collection_id}/sources` with a JSON body for `google_drive`, `openproject`, `transcript`, `video`, or `manual`
- WHEN the request is submitted exactly as before this change, by the Admin subject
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

> **Los verificadores de este bloque que hoy usan un sujeto Miembro con permisos de plataforma
> MUST pasar al sujeto Admin** (`tests/integration/test_upload_source_endpoint.py`): con el gate
> nuevo, un Miembro recibe 403 antes de llegar a la conducta que el test afirma, y el test pasaría a
> probar el gate en vez de su propio contrato.

---

### Requirement: markdown-uploads-accepted

Once `text/markdown` is registered in the parser registry, `POST /collections/{collection_id}/sources/upload` MUST accept it like any other registered content type (previously returned 415), and `GET /collections/{collection_id}/sources/formats` MUST list it with its label and extension — with zero code changes to either endpoint, per the existing registry-driven requirements.

#### Scenario: a markdown upload is now accepted instead of rejected

- GIVEN a request from the Admin subject with a `.md` file and `content_type: text/markdown`
- WHEN `POST .../sources/upload` is called
- THEN the response is 201 with `source_id`, `job_id`, `status: "queued"` (previously 415)
- (Previously: the GIVEN was *"an analyst-authorized request"*.)

#### Scenario: /formats lists the new entry

- GIVEN the Admin subject with the collection in its resolved set
- WHEN `GET .../sources/formats` is called
- THEN the response includes an entry for `text/markdown`, with a label and extensions
- (Previously: the GIVEN was *"a caller whose resolved set contains the collection (plain `require()`, no named permission)"*.)

---

### Requirement: supported-formats-endpoint

`GET /collections/{collection_id}/sources/formats` MUST authorize with the **Admin subject** check (`la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`) and return `200 {formats: [{content_type, label, extensions}], max_bytes}`. The `formats` list MUST be derived from the parser registry — it MUST NOT be hardcoded in this endpoint or duplicated from any other list, so adding a supported format elsewhere requires no change here.
(Previously: authorized with plain `require()` — collection membership and no named permission. The endpoint reveals no collection content, but its only consumer is the upload flow, which is Admin-only now, and one uniform rule for the whole surface is what makes the structural guard of the ADDED requirement possible. Earlier: `Action.READ`.)

#### Scenario: an Admin read returns the current registry-backed list

- GIVEN the Admin subject with the collection in its resolved set
- WHEN `GET .../sources/formats` is called
- THEN the response is 200 with one entry per currently supported registry format, plus `max_bytes`

#### Scenario: unauthenticated request is rejected

- GIVEN a request without a token
- WHEN `GET .../sources/formats` is called
- THEN the response is 401

#### Scenario: a caller that is not the Admin subject is rejected

- GIVEN an Área+Nivel subject with the collection in its resolved set
- WHEN `GET .../sources/formats` is called
- THEN the response is 403
- _Verificación pytest:_ `test_a_member_is_refused_on_every_sources_and_drive_sync_route`

---

### Requirement: post-areas-crea-area-con-tres-carpetas-y-tres-niveles

> **Agregado en la pasada de PR6.** Es el endpoint que `area-con-tres-carpetas-y-tres-niveles-creados-automaticamente`
> (`areas-folders-levels`) da por existente sin nombrarlo.

`POST /areas` MUST autorizar con `require_org(crear_editar_eliminar_areas)`, aceptar únicamente
`{name: string}`, y en éxito crear el Área más sus 3 carpetas sin vincular y sus 3 Niveles sin
grants de contenido, **más los 3 grants de contenido del sujeto Admin** sobre el área nueva, en una
sola transacción, tal como `areas-folders-levels` y
`level-access-grants §el-alta-de-un-area-siembra-los-grants-del-admin-en-las-tres-sensibilidades` lo
definen. Un nombre repetido dentro de la organización MUST responder 409, no 500, y no dejar ninguna
fila huérfana del intento, incluidas las de sujeto Admin.
(Previously: no sembraba ningún grant del Admin, así que toda área creada por la UI quedaba fuera del
conjunto resuelto de los administradores —de `GET /collections`, de la bitácora y del chat—,
violando `level-access-grants:98`.)

#### Scenario: crear un Área devuelve 201 con sus 3 carpetas y 3 niveles

- **GIVEN** un administrador con `crear_editar_eliminar_areas` y una organización sin el Área `Tecnología`
- **WHEN** `POST /areas` con `{"name": "Tecnología"}`
- **THEN** HTTP 201, y el cuerpo trae el Área con exactamente 3 carpetas (sin `drive_link`) y 3 Niveles
- _Verificación pytest:_ `test_post_areas_creates_area_with_three_folders_and_three_levels` —
  comparte propiedad con `test_create_area_creates_three_folders_and_three_levels` de
  `areas-folders-levels`, que verifica el modelo; éste verifica el contrato HTTP

#### Scenario: el Área creada entra en el conjunto resuelto del Admin

- **GIVEN** un Área recién creada por `POST /areas`
- **WHEN** un administrador llama a `GET /collections`
- **THEN** el listado incluye sus 3 carpetas
- _Verificación pytest:_ `test_post_areas_seeds_the_admin_grants_in_the_three_sensitivities` — **a crear**

#### Scenario: sin el permiso, 403

- **GIVEN** un administrador sin `crear_editar_eliminar_areas`
- **WHEN** `POST /areas`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_post_areas_without_permission_returns_403`

#### Scenario: nombre repetido responde 409 y no deja fila huérfana

- **GIVEN** una organización con el Área `Tecnología` ya creada
- **WHEN** `POST /areas` con `{"name": "Tecnología"}`
- **THEN** HTTP 409, y el conteo de Áreas, carpetas, Niveles y grants de sujeto Admin de la organización no cambió
- _Verificación pytest:_ `test_post_areas_duplicate_name_returns_409_without_orphan_rows` —
  **EXISTENTE, se amplía**; comparte propiedad con `test_duplicate_area_name_rejected_without_partial_rows`

---

### Requirement: get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset

MUST existir `GET /collections/{collection_id}/drive-sync-events`, de **sólo lectura**, que devuelva
la bitácora de sincronización de Drive de esa colección, más recientes primero.

**Autorización.** MUST autorizar con el control de **sujeto Admin**
(`la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`), igual que el listado de fuentes.
**MUST NOT** introducirse ninguna clave de permiso nueva. La ruta MUST ser colección-scopeada y
**MUST NOT** ser bare, que es la condición bajo la cual el guardrail de rutas protegidas del repo la
cubre.
(Previously: *"MUST usar el **mismo alcance que el listado de fuentes**: alcance por colección **sin
permiso nombrado** … **MUST NOT** gatearse con un requisito más estricto que la pantalla de
fuentes"*. La premisa —que la pantalla de fuentes era de cualquier rol— dejó de ser cierta: las dos
pantallas son ahora sólo del Admin, por decisión del usuario, y el requisito sigue siendo "el mismo
que fuentes".)

> **El bucket sin colección.** Con `unattributed=true` la respuesta incluye los eventos cuyo
> `collection_id` es nulo, y esos son de **alcance ORGANIZACIÓN**, no de la colección del path:
> quedan acotados sólo por RLS. Hasta este cambio, cualquiera con acceso a **una** colección leía
> nombres de archivo de toda la unidad de Drive de su organización, más el `drive_id` de los eventos
> de cursor retenido. **Con el control de sujeto Admin esa exposición queda cerrada**: el
> ensanchamiento sigue existiendo, pero sólo lo ve el Admin, que ya alcanza toda la organización por
> sus grants.
> (Previously: la nota declaraba el ensanchamiento como aceptado para cualquier sujeto con una
> colección en su alcance.)

**Paginación.** MUST nacer paginada, y la paginación MUST ser **por keyset**, no por `OFFSET`. El
motivo es normativo porque distingue dos implementaciones que se ven iguales: bajo inserciones
concurrentes —que es el estado normal de esta tabla— `OFFSET` **saltea y duplica filas entre
páginas**, mientras que el keyset ordena por la misma clave compuesta del índice y no puede. El
orden MUST incluir un **desempate monótono por fila**, porque un lote multi-fila comparte el mismo
instante y sin desempate el borde de página es ambiguo.

El cursor MUST ser **opaco** y MUST validarse: un cursor malformado MUST responder 422 y
**MUST NOT** degradarse a "desde el principio" —degradar devuelve resultados plausibles y falsos—.
El cursor MUST viajar a SQL como parámetro decodificado, nunca interpolado.

El tamaño de página MUST tener default y **techo duro** validados por el esquema.

**Sin total.** La respuesta **MUST NOT** incluir un conteo total ni un estimado: un `COUNT(*)` sobre
la tabla más grande del sistema es justamente la consulta que se degrada, y un total estimado es un
número que miente. La respuesta lleva la página y un cursor de continuación, que es `null` cuando no
hay más.

**Filtro por archivo.** MUST aceptar un filtro opcional por identificador de archivo de Drive, que
devuelve **la historia de ese archivo** con la misma forma de respuesta y la misma paginación. Es la
pregunta natural desde la pantalla de fuentes y el índice del diseño ya la habilita.

La respuesta **MUST NOT** incluir identificadores de credencial ni valores de configuración de la
service account, con el mismo criterio que el listado de fuentes.

#### Scenario: la primera página devuelve el tope pedido y un cursor de continuación

- **GIVEN** una colección con más eventos que el tamaño de página pedido
- **WHEN** `GET /collections/{id}/drive-sync-events?limit=50`
- **THEN** devuelve 50 eventos, más recientes primero, y un cursor de continuación no nulo
- _Verificación pytest:_ `test_list_drive_sync_events_returns_the_first_keyset_page` — **EXISTENTE**

#### Scenario: el borde de página no duplica ni pierde filas con el mismo instante

- **GIVEN** tres eventos escritos en un mismo lote, con idéntico instante
- **WHEN** se piden dos páginas de a dos usando el cursor devuelto
- **THEN** las dos páginas contienen los tres eventos, cada uno exactamente una vez
- _Verificación pytest:_ `test_keyset_page_boundary_neither_duplicates_nor_drops_rows_sharing_a_timestamp` — **EXISTENTE**
  (mata al mutante que saca el desempate del `ORDER BY` o del predicado)

#### Scenario: un cursor malformado es 422, nunca "desde el principio"

- **GIVEN** un valor de cursor que no decodifica
- **WHEN** se pide la bitácora con él
- **THEN** responde 422
- **AND** no devuelve la primera página
- _Verificación pytest:_ `test_malformed_cursor_returns_422_instead_of_restarting_the_listing` — **EXISTENTE**

#### Scenario: el tamaño de página tiene techo duro

- **GIVEN** una petición con un tamaño de página por encima del máximo
- **WHEN** se llama al endpoint
- **THEN** responde 422
- _Verificación pytest:_ `test_drive_sync_events_page_size_is_capped` — **EXISTENTE**

#### Scenario: una colección fuera del alcance del sujeto no devuelve eventos

- **GIVEN** un sujeto sin alcance sobre la colección pedida
- **WHEN** llama al endpoint para esa colección
- **THEN** no recibe ningún evento de esa colección
- _Verificación pytest:_ `test_drive_sync_events_are_scoped_to_the_callers_collection` — **EXISTENTE**
  (mata al mutante que quita el filtro por colección y al que quita la dependencia de autorización;
  sus sujetos MUST ser Admin, o el 403 del gate nuevo tapa el filtro por colección que el test mide)

#### Scenario: un sujeto que no es Admin no recibe eventos

- **GIVEN** un sujeto Área+Nivel con la colección pedida en su conjunto resuelto
- **WHEN** llama al endpoint, con y sin `unattributed=true`
- **THEN** responde 403 las dos veces
- _Verificación pytest:_ `test_the_unattributed_bucket_is_refused_to_a_member` — **a crear**

#### Scenario: el filtro por archivo devuelve sólo la historia de ese archivo

- **GIVEN** eventos de dos archivos distintos en la misma colección
- **WHEN** se pide la bitácora filtrando por el identificador de uno de ellos
- **THEN** todos los eventos devueltos son de ese archivo, en orden cronológico descendente
- _Verificación pytest:_ `test_drive_sync_events_can_be_filtered_by_file_id` — **EXISTENTE**

#### Scenario: el bucket sin colección se pide explícitamente y no viene por default

- **GIVEN** la misma ruta de colección, pedida por el sujeto Admin
- **WHEN** se llama con `unattributed=true`
- **THEN** el listado responde con los eventos **sin colección** de esa org, y la colección del path
  sigue siendo el alcance de autorización
- **AND** sin el parámetro la respuesta es la de la colección, exactamente como antes
- _Verificación pytest:_ `test_the_unattributed_bucket_reaches_the_port_and_is_off_by_default`
  (mata al mutante que deja de reenviar el parámetro al puerto)

#### Scenario: la respuesta no trae total

- **GIVEN** una colección con eventos
- **WHEN** se pide cualquier página
- **THEN** el cuerpo no contiene ningún campo de conteo total ni estimado
- _Verificación pytest:_ `test_drive_sync_events_response_carries_no_total_count` — **EXISTENTE**

#### Scenario: el endpoint no filtra configuración de la credencial

- **GIVEN** eventos de fallo con diagnóstico almacenado
- **WHEN** se pide la bitácora
- **THEN** el cuerpo no contiene el email de la service account ni ningún valor de configuración de la credencial
- _Verificación pytest:_ `test_drive_sync_events_never_leak_credential_config` — **EXISTENTE**
