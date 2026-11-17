# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`. Carril **Medio**. Fuente: brief resuelto del orquestador.

**Barrido de specs normativos de la ruta.** Se grepeó `sources/{source_id}` en todo `openspec/specs/`.
Además de este archivo aparece `conversation-endpoints §radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva`,
cuyo inventario cubre **solo rutas de método `DELETE`**: la ruta nueva es `POST` y no destruye filas,
así que ese inventario no cambia. `sources-management §borrado-con-la-coleccion-de-la-fila` habla del
`DELETE` y tampoco cambia.

## ADDED Requirements

### Requirement: post-retry-reencola-una-fuente-fallida-reintentable

`POST /collections/{collection_id}/sources/{source_id}/retry` MUST existir, sin cuerpo, autorizado con
`require_admin_subject()` — el mismo sujeto que el borrado y la subida; **MUST NOT** introducir una
clave de permiso nueva. Re-encola la ingesta de una fuente `failed` cuyo código de fallo pertenece a la
lista cerrada de reintentables (`ingestion-pipeline §reintento-de-fuente-fallida-con-lista-cerrada-de-codigos`).

| Código | Cuándo |
|---|---|
| 202 | Fuente reintentable: queda `queued`, sin diagnóstico, y su job de ingesta se encoló. Cuerpo `{source_id, job_id, status: "queued"}`, la misma forma que `CreateSourceResponse` |
| 401 | Sin token o token revocado |
| 403 | El llamante no es el sujeto Admin, o la colección no está en su conjunto resuelto |
| 404 | `source_id` que no parsea como UUID (sin tocar la base, mismo criterio que el `DELETE`), fuente inexistente, borrada, de otra colección o de otra organización (RLS). El mismo 404, sin oráculo de existencia |
| 409 | La fuente no está `failed` —incluido el segundo clic sobre una ya re-encolada— o su código de fallo no es reintentable. La fuente MUST quedar exactamente como estaba y nada se encola |
| 503 | La transición se hizo pero el encolado falló: la fuente MUST volver a `failed` con su diagnóstico **previo** (mismo código de fallo que antes del pedido) |

El `source_id` de la respuesta MUST ser el id canónico leído de la fila, nunca el string del path. Por
cada reintento aceptado MUST emitirse **una** línea de log a nivel `INFO` con `org_id`,
`collection_id`, `source_id` y el código de fallo previo; MUST NOT incluir el diagnóstico crudo, el
nombre del documento ni contenido del cliente. No se persiste auditoría en base. Un borrado que llegue
después del encolado lo cubren los cercos de borrado del worker
(`ingestion-pipeline §pipeline-descarga-raw-parsea-chunk-persiste`, pasos 0 y 5); este requirement no
los re-especifica.

#### Scenario: una fuente fallida reintentable queda en cola con su job

- **GIVEN** Postgres real y una fuente `failed` con diagnóstico `embedding_throttled: …`
- **WHEN** el sujeto Admin llama al `POST .../retry`
- **THEN** responde 202 con `{source_id, job_id, status: "queued"}`, la fila queda `queued` sin `config.error`, y se encoló un job de ingesta con el payload de la fila
- _Verificación pytest:_ `test_retry_flips_a_retryable_failed_source_to_queued_and_enqueues_its_ingest_job` — a crear (`tests/integration/test_retry_source_endpoint.py`)

#### Scenario: una fuente no fallida, o un segundo clic, es 409 sin efectos

- **GIVEN** una fuente `completed`, y por separado una fuente que acaba de reintentarse
- **WHEN** se llama al `POST .../retry` sobre cada una
- **THEN** las dos responden 409, ninguna cambia de estado y no se encola ningún job
- _Verificación pytest:_ `test_retry_of_a_source_that_is_not_failed_returns_409_and_enqueues_nothing` — a crear (mismo archivo; incluye dos llamadas consecutivas sobre la misma fuente)

#### Scenario: un código no reintentable es 409 y la fuente sigue fallida

- **GIVEN** una fuente `failed` por cada código de `parse_failed`, `no_text_extracted`, `drive_fetch_failed`, `drive_too_large`, `invalid_job_payload` y `unknown`
- **WHEN** se llama al `POST .../retry`
- **THEN** responde 409, la fuente sigue `failed` con el mismo diagnóstico y no se encola nada
- _Verificación pytest:_ `test_retry_of_a_non_retryable_failure_code_returns_409_and_leaves_the_source_failed` — a crear (parametrizado sobre los seis)

#### Scenario: id inválido, inexistente, borrado o de otra colección es 404

- **GIVEN** un `source_id` que no parsea, uno inexistente, uno soft-deleteado y uno de otra colección del mismo llamante
- **WHEN** se llama al `POST .../retry`
- **THEN** los cuatro responden 404 y ninguna fila cambia
- _Verificación pytest:_ `test_retry_returns_404_for_an_unparseable_unknown_deleted_or_foreign_collection_source` — a crear

#### Scenario: una fuente de otra organización es 404

- **GIVEN** una fuente `failed` reintentable de otra organización
- **WHEN** el sujeto Admin llama al `POST .../retry` con su id
- **THEN** responde 404 y la fuente de la otra organización queda intacta
- _Verificación pytest:_ `test_retry_returns_404_for_a_source_of_another_org` — a crear

#### Scenario: un encolado fallido devuelve 503 y restaura el diagnóstico previo

- **GIVEN** una fuente `failed` con diagnóstico `orphaned: …` y una cola que rechaza el encolado
- **WHEN** se llama al `POST .../retry`
- **THEN** responde 503 y la fuente vuelve a `failed` con exactamente el diagnóstico previo (su código sigue siendo `orphaned`)
- _Verificación pytest:_ `test_retry_restores_failed_with_the_previous_diagnostic_when_enqueue_fails` — a crear

#### Scenario: el reintento aceptado deja una línea de auditoría sin contenido del cliente

- **GIVEN** una fuente reintentable cuyo diagnóstico y nombre contienen textos distinguibles
- **WHEN** el reintento se acepta
- **THEN** el logger raíz real recibe exactamente un registro `INFO` con `org_id`, `collection_id`, `source_id` y el código previo, y ninguno de los dos textos aparece en él
- _Verificación pytest:_ `test_an_accepted_retry_logs_ids_and_previous_code_without_customer_content` — a crear (`tests/unit/test_retry_failed_source_use_case.py`; MUST aseverar el nivel contra el logger raíz real, no solo con `caplog`, que deja pasar la mutación `.info`→`.debug`)

## MODIFIED Requirements

### Requirement: la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin

Toda ruta de la superficie de **Gestión de fuentes** y de **Sincronización de documentos** MUST
autorizar con un control de **sujeto Admin**. Las de fuentes usan el que ya existe
(`require_admin_subject()`, en `api/dependencies/rbac.py`); la de la bitácora usa su variante sobre un
**conjunto** de colecciones (`require_admin_subject_many()`, mismo módulo):

| Ruta | Factory | Antes |
|---|---|---|
| `GET /collections/{collection_id}/sources` | `require_admin_subject()` | `require()` sin permiso |
| `POST /collections/{collection_id}/sources` | `require_admin_subject()` | `require("gestionar_fuentes_propias")` |
| `POST /collections/{collection_id}/sources/upload` | `require_admin_subject()` | `require("gestionar_fuentes_propias")` |
| `GET /collections/{collection_id}/sources/formats` | `require_admin_subject()` | `require()` sin permiso |
| `DELETE /collections/{collection_id}/sources/{source_id}` | `require_admin_subject()` | ya era sujeto Admin, sin cambio |
| `POST /collections/{collection_id}/sources/{source_id}/retry` | `require_admin_subject()` | ruta nueva (`reintentar-fuentes-fallidas`) |
| `GET /drive-sync-events` | `require_admin_subject_many()` | `GET /collections/{collection_id}/drive-sync-events` con `require_admin_subject()` |

El control es **conjuntivo**: la colección del path —o **cada** colección de la lista, en la
variante de conjunto— MUST estar en el conjunto resuelto del llamante **y** el llamante MUST ser el
sujeto Admin. **No es un atajo por condición de administrador** en el sentido que prohíbe
`rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado`: no concede nada por ser Admin, sólo
restringe. Un Admin sin la colección en su conjunto resuelto recibe 403 igual que cualquiera.

**La variante de conjunto.** `require_admin_subject_many()` MUST leer la lista **sólo** del parámetro
de query `collection_id` (ni del path ni del cuerpo), MUST rechazar con 403 la lista vacía, un id en
blanco o un id fuera del conjunto resuelto —nunca con 500 ni recortando la lista—, MUST exigir un
`sub` no vacío, y MUST entregarle al handler el conjunto autorizado sin repetidos, en el orden pedido.
La pertenencia se decide antes que el sujeto, igual que en `require_admin_subject()`, y el mensaje de
rechazo es el mismo genérico, sin oráculo de cuál id falló. MUST ser una factory **separada** y no un
flag de `require_admin_subject()`, para que las dos se distingan en una auditoría. Toda ruta que la use
MUST declarar `collection_id` como parámetro de query **requerido de tipo lista**.

**MUST NOT** introducirse ninguna clave de permiso nueva, ni reusarse una de las 6 de
administración. **Tener `gestionar_fuentes_propias` MUST NOT habilitar a un sujeto Área+Nivel en
ninguna de estas rutas.** Qué pasa con esa clave en el catálogo —retirarla o dejarla sin efecto—
lo decide `design`; los dos mecanismos cumplen este requirement. El reintento de una fuente fallida
**no** es una excepción: lo ejerce el mismo sujeto Admin, sin clave propia.

Esto **cierra la exposición del bucket sin colección** de la bitácora: `unattributed=true` devuelve
eventos de alcance organización, y los lee sólo el Admin.

Ninguna ruta de las dos superficies MUST quedar fuera del guard: el guard MUST reconocer la
superficie de fuentes por su prefijo y la de la bitácora por el segmento `drive-sync-events` en
**cualquier** parte del path, y MUST exigir la factory de cada superficie.
(Previously: la tabla tenía seis rutas; no existía `POST .../sources/{source_id}/retry`, y los
escenarios y el guard contaban seis. Antes: la bitácora era `GET /collections/{collection_id}/drive-sync-events` con
`require_admin_subject()`, citado como `rbac.py:459`; *"las rutas MUST seguir siendo
colección-scopeadas, que es lo que mantiene su cobertura por el guardrail"*, y el guard las encontraba
por dos prefijos.)

#### Scenario: un Miembro con los 5 permisos de plataforma es rechazado en cada ruta

- **GIVEN** un sujeto Área+Nivel con la colección en su conjunto resuelto y los 5 permisos de
  plataforma concedidos, incluido `gestionar_fuentes_propias`
- **WHEN** llama a cada una de las siete rutas de la tabla
- **THEN** las siete responden 403 en `application/problem+json`
- _Verificación pytest:_ `test_a_member_is_refused_on_every_sources_and_drive_sync_route` — **EXISTENTE, cambia**: la parametrización suma la ruta de reintento
  (parametrizado sobre las siete; con los 5 permisos concedidos, porque sin ellos el test no distingue
  el gate de sujeto del gate de permiso)

#### Scenario: el Admin llega a cada ruta, incluida la subida manual

- **GIVEN** el sujeto Admin con la colección en su conjunto resuelto
- **WHEN** lista fuentes, pide `/formats`, sube un archivo `manual` y pide la bitácora
- **THEN** responde 200, 200, 201 y 200
- _Verificación pytest:_ `test_the_admin_subject_reaches_every_sources_and_drive_sync_route` — **EXISTENTE**, reapuntado
  (la subida es el caso que daba 403 al Admin: nunca ejerce claves de plataforma,
  `access_resolution.py:295-296`). El camino feliz del reintento lo cubre
  `post-retry-reencola-una-fuente-fallida-reintentable`, que necesita una fuente `failed` sembrada

#### Scenario: el Admin fuera de su conjunto resuelto es rechazado

- **GIVEN** el sujeto Admin y una colección que **no** está en su conjunto resuelto (por ejemplo,
  una sin sensibilidad)
- **WHEN** llama a `GET /collections/{id}/sources`
- **THEN** responde 403
- _Verificación pytest:_ `test_the_admin_subject_is_refused_on_a_collection_outside_its_resolved_set`

#### Scenario: el bucket sin colección ya no se le entrega a un Miembro

- **GIVEN** un sujeto Área+Nivel con una colección en su alcance, y eventos sin colección en su org
- **WHEN** pide la bitácora con `unattributed=true`
- **THEN** responde 403 y no recibe ningún evento
- _Verificación pytest:_ `test_the_unattributed_bucket_is_refused_to_a_member`

#### Scenario: la variante de conjunto autoriza cada id y devuelve el conjunto sin repetidos

- **GIVEN** el sujeto Admin con `a` y `b` en su conjunto resuelto
- **WHEN** la factory recibe `[a, b]` y, por separado, `[a, a]`
- **THEN** entrega `(a, b)` y `(a,)`
- _Verificación pytest:_ `test_admin_subject_many_returns_the_authorized_ids_once_in_order` — **EXISTENTE** (unit, `tests/unit/test_require_admin_subject_many.py`)

#### Scenario: un id ajeno en cualquier posición es 403

- **GIVEN** el sujeto Admin con `a` en su conjunto resuelto y `x` fuera de él
- **WHEN** la factory recibe `[x, a]` y, por separado, `[a, x]`
- **THEN** las dos responden 403
- _Verificación pytest:_ `test_admin_subject_many_refuses_when_the_first_or_the_last_id_is_foreign` — **EXISTENTE** (unit; mata `any` por `all` e iterar sin el primero o sin el último)

#### Scenario: la lista vacía es 403

- **GIVEN** el sujeto Admin
- **WHEN** la factory recibe una lista vacía
- **THEN** responde 403
- _Verificación pytest:_ `test_admin_subject_many_refuses_an_empty_list` — **EXISTENTE** (unit; `all([])` es verdadero, así que sin rama explícita la lista vacía pasaría)

#### Scenario: con todos los ids en su conjunto, un no Admin es 403

- **GIVEN** un sujeto Área+Nivel con `a` y `b` en su conjunto resuelto
- **WHEN** la factory recibe `[a, b]`
- **THEN** responde 403
- _Verificación pytest:_ `test_admin_subject_many_refuses_a_member_even_with_every_id_in_its_set` — **EXISTENTE** (unit)

#### Scenario: un id en blanco o un sub vacío son 403, no 500

- **GIVEN** el sujeto Admin, y por separado unos claims con `sub` vacío
- **WHEN** la factory recibe `collection_id=` (en blanco), y la lista válida con el `sub` vacío
- **THEN** responde 403 las dos veces, nunca 500
- **AND** un `collection_id` en el path o en el cuerpo no entra a la lista
- _Verificación pytest:_ `test_admin_subject_many_refuses_a_blank_id_with_403_not_500`, `test_admin_subject_many_rejects_an_empty_sub_before_authorizing` y `test_admin_subject_many_reads_only_the_query` — **EXISTENTE** (unit)

#### Scenario: ninguna ruta de las dos superficies queda sin su control de sujeto Admin

- **GIVEN** las rutas registradas en la app bajo `/collections/{collection_id}/sources` y toda ruta
  cuyo path contenga `drive-sync-events`
- **WHEN** se inspecciona su dependencia de autorización
- **THEN** las de fuentes usan `require_admin_subject()`, la de la bitácora `require_admin_subject_many()`, y ninguna usa `require()`
- _Verificación pytest:_ `test_every_sources_and_drive_sync_route_requires_the_admin_subject` — **EXISTENTE, cambia**: `_EXPECTED` de
  `tests/unit/test_sources_routes_require_admin_subject.py` suma `POST .../sources/{source_id}/retry`
  (guard estructural; MUST llevar aserción anti-vacuidad —que encuentra al menos las siete rutas de la
  tabla—, porque un filtro de ruta que no matchea nada pasa siempre)

#### Scenario: el guard reporta una ruta de bitácora con la factory de una colección

- **GIVEN** una app fixture con una ruta cuyo path contiene `drive-sync-events`, gateada con `require_admin_subject()` a secas
- **WHEN** corre el detector de infractores
- **THEN** la reporta
- _Verificación pytest:_ `test_the_guard_reports_a_drive_sync_route_gated_by_the_single_collection_factory` — **EXISTENTE** (unit)
- _Y verificación pytest:_ `test_the_guard_reports_a_surface_route_gated_by_require` y `test_the_guard_reports_a_surface_route_that_carries_require_next_to_the_admin_subject` — **EXISTENTES**, siguen verdes

#### Scenario: toda ruta de la variante de conjunto exige la lista de ids

- **GIVEN** la app de producción, y una app fixture con una ruta que usa `require_admin_subject_many()` sin declarar `collection_id`
- **WHEN** corre el guard
- **THEN** en producción encuentra al menos una ruta y todas declaran `collection_id` requerido de tipo lista
- **AND** en el fixture reporta la ruta sin el parámetro
- _Verificación pytest:_ `test_every_multi_collection_route_requires_a_collection_id_list` — **EXISTENTE** (unit, `test_require_dependency.py`; hermano de `test_no_protected_endpoint_allows_optional_project_id`)
