# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`. Decisiones: `design.md` D1, D2, D3, D4.

> **Nota de tamaño — desviación declarada.** El skill fija 650 palabras. Se excede igual que los
> deltas anteriores: los bloques `MODIFIED` se copian enteros (el archivado reemplaza el bloque), y
> uno solo, `get-bitacora-...`, tiene once escenarios vigentes.

- **MODIFIED** `get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset` (`:2284-2410`): ruta
  bare `GET /drive-sync-events?collection_id=…` que **reemplaza** a la colección-scopeada, autorización
  por **cada** id, tope 50, orden 403 antes que 422, secuencia global y el bucket con varias
  colecciones. El nombre se conserva a propósito: lo citan docstrings de código
  (`test_list_sources_endpoint.py`, docstring de `test_openapi_exposes_no_manual_sync_trigger_endpoint`).
- **MODIFIED** `la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin` (`:2442-2517`): la fila
  de la bitácora pasa a la quinta factory; el guard escanea por substring; la cita `rbac.py:459` se
  reemplaza por el símbolo (`rbac.py::require_admin_subject`): una cita por número de línea se corre
  con cualquier edición de arriba y no deja nada que grepear.
- **MODIFIED** `require-org-para-endpoints-de-alcance-organizacion` (`:809-833`): el invariante nombra
  las cinco factories.
- **MODIFIED** `el-listado-de-fuentes-expone-estado-de-sync-y-ruta-relativa` (`:2244-2282`): el barrido
  anti-disparo deja de estar acotado a `sources`/`collections` (V3 de `design.md`). No estaba en la
  lista del design; se agrega porque su escenario nombra ese alcance.
- **MODIFIED** `la-bitacora-publica-el-nombre-de-cada-archivo` (`:2719`) y
  `la-bitacora-publica-la-frecuencia-del-sincronizador` (`:2765`): sólo el texto de la ruta.

**Sin cambios, a propósito:** `el-listado-de-colecciones-declara-si-la-coleccion-tiene-carpeta-de-drive-vinculada`
(`:2856`): el criterio de "vinculada" no cambia y el endpoint no lo recalcula (D3).

## MODIFIED Requirements

### Requirement: get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset

MUST existir `GET /drive-sync-events`, de **sólo lectura**, que devuelva la bitácora de sincronización
de Drive de **una o varias** colecciones, más recientes primero. Las colecciones viajan como parámetro
de query repetido y **requerido**: `?collection_id=a&collection_id=b`. La ruta colección-scopeada
`GET /collections/{collection_id}/drive-sync-events` **MUST NOT** seguir registrada: hay una sola ruta
y una sola forma de autorizar esta lectura.

**Autorización.** MUST autorizar con el control de **sujeto Admin sobre un conjunto de colecciones**
(`require_admin_subject_many()`, `la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`):
**cada** id de la lista MUST estar en el conjunto resuelto del llamante **y** el llamante MUST ser el
sujeto Admin. Un id fuera del conjunto, un id en blanco o la lista vacía MUST responder 403, **nunca**
una intersección silenciosa que devuelva los eventos del resto. Un id repetido cuenta una sola vez, y
cada evento MUST salir una sola vez. El listado MUST usar el conjunto que devuelve la decisión de
autorización, no la query cruda. **MUST NOT** introducirse ninguna clave de permiso nueva.

**Tope.** La lista MUST tener un techo duro de **50** ids por request; por encima, MUST responder 422.

**Orden de respuestas.** 401 → 403 → 422. Ninguna validación de forma de la query (tope de ids,
`limit`, cursor) MUST decidirse antes que la autorización: la forma de un request no se revela a quien
no está autorizado.
(Previously: `GET /collections/{collection_id}/drive-sync-events`, una colección por request, con
`require_admin_subject()`; la ruta MUST era colección-scopeada y MUST NOT bare, *"que es la condición
bajo la cual el guardrail de rutas protegidas del repo la cubre"*. Esa condición era un **medio**: el
fin —que ninguna ruta de colecciones quede sin guard— lo sostienen ahora los guards de
`la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin` y de
`require-org-para-endpoints-de-alcance-organizacion`, extendidos en el mismo commit que la ruta.)

> **El bucket sin colección.** Con `unattributed=true` la respuesta incluye los eventos cuyo
> `collection_id` es nulo, y esos son de **alcance ORGANIZACIÓN**, no de las colecciones pedidas:
> quedan acotados sólo por RLS y **no dependen de la selección**. La selección MUST autorizarse
> completa igual: un id ajeno en la lista es 403 también con `unattributed=true`. Con el control de
> sujeto Admin la exposición del bucket queda cerrada: sólo lo ve el Admin, que ya alcanza toda la
> organización por sus grants.
> (Previously: la colección del path era el alcance de autorización del bucket.)

**Paginación.** MUST nacer paginada, y la paginación MUST ser **por keyset**, no por `OFFSET`. El
motivo es normativo porque distingue dos implementaciones que se ven iguales: bajo inserciones
concurrentes —que es el estado normal de esta tabla— `OFFSET` **saltea y duplica filas entre
páginas**, mientras que el keyset ordena por la misma clave compuesta del índice y no puede. El
orden MUST incluir un **desempate monótono por fila**, porque un lote multi-fila comparte el mismo
instante y sin desempate el borde de página es ambiguo.

**Una sola secuencia sobre varias colecciones.** Con varias colecciones, la respuesta MUST ser **una**
secuencia ordenada por `(occurred_at, seq)` descendente, global a las colecciones pedidas: el
desempate MUST valer también **entre** colecciones, con el mismo instante en dos de ellas. El cursor
MUST ser el mismo y MUST poder continuar la secuencia sin perder ni duplicar filas. **Con una sola
colección, las páginas MUST ser idénticas a las de la ruta retirada.**

**Plan.** Listar varias colecciones **MUST NOT** ordenar la tabla: sobre el statement que se ejecuta,
el plan MUST recorrer el índice de listado **una vez por colección**, con un límite por colección, y el
único ordenamiento permitido es el de a lo sumo `limit+1` filas por colección. Con filtro por archivo,
el plan MUST NOT tener `Seq Scan`.

El cursor MUST ser **opaco** y MUST validarse: un cursor malformado MUST responder 422 y
**MUST NOT** degradarse a "desde el principio" —degradar devuelve resultados plausibles y falsos—.
El cursor MUST viajar a SQL como parámetro decodificado, nunca interpolado.

El tamaño de página MUST tener default y **techo duro** validados por el esquema.

**Sin total.** La respuesta **MUST NOT** incluir un conteo total ni un estimado: un `COUNT(*)` sobre
la tabla más grande del sistema es justamente la consulta que se degrada, y un total estimado es un
número que miente. La respuesta lleva la página y un cursor de continuación, que es `null` cuando no
hay más.

**Filtro por archivo.** MUST aceptar un filtro opcional por identificador de archivo de Drive, que
devuelve **la historia de ese archivo** en las colecciones pedidas, con la misma forma de respuesta y
la misma paginación. Es la pregunta natural desde la pantalla de fuentes y el índice del diseño ya la
habilita.

La respuesta **MUST NOT** incluir identificadores de credencial ni valores de configuración de la
service account, con el mismo criterio que el listado de fuentes.

#### Scenario: la primera página devuelve el tope pedido y un cursor de continuación

- **GIVEN** una colección con más eventos que el tamaño de página pedido
- **WHEN** `GET /drive-sync-events?collection_id={id}&limit=50`
- **THEN** devuelve 50 eventos, más recientes primero, y un cursor de continuación no nulo
- _Verificación pytest:_ `test_list_drive_sync_events_returns_the_first_keyset_page` — **EXISTENTE**, reapuntado a la ruta nueva

#### Scenario: con una sola colección, las páginas son las de antes

- **GIVEN** los tests de listado de una colección, con sus datos y sus aserciones
- **WHEN** se llaman con la lista de un solo id
- **THEN** pasan **sin cambiar ninguna aserción**
- _Verificación pytest:_ los de `test_drive_sync_event_log_listing.py` que hoy listan una colección —`test_keyset_page_boundary_neither_duplicates_nor_drops_rows_sharing_a_timestamp`, `test_the_page_boundary_holds_when_the_filter_changes_the_plan`, `test_the_page_is_ordered_newest_first_across_the_boundary`, `test_a_page_that_exhausts_the_log_carries_no_cursor`, `test_the_listing_never_leaves_its_collection`, `test_event_log_order_does_not_follow_last_seen_at`, `test_drive_sync_events_can_be_filtered_by_file_id`— **EXISTENTES**, migrados a la lista de un id

#### Scenario: varias colecciones salen en una sola secuencia

- **GIVEN** eventos en las colecciones A, B y C, y una petición por A y B
- **WHEN** se recorre la bitácora página por página
- **THEN** cada evento de A y de B sale exactamente una vez, en orden `(occurred_at, seq)` descendente
- **AND** ningún evento de C aparece
- _Verificación pytest:_ `test_the_listing_merges_several_collections_into_one_keyset_sequence` y `test_the_listing_never_returns_a_collection_that_was_not_asked_for` — **a crear** (integración)

#### Scenario: los empates entre colecciones se desempatan sin perder filas

- **GIVEN** un lote que alterna A, B, A, B con el mismo instante, más filas empatadas por colección que el `limit`
- **WHEN** se recorre todo con el cursor
- **THEN** cada fila sale una vez y `seq` es estrictamente descendente dentro del instante
- _Verificación pytest:_ `test_ties_across_collections_are_broken_by_seq_and_each_row_appears_once` — **a crear** (integración; mata quitar `seq` del orden interno o del externo)

#### Scenario: la segunda página sigue a la primera entre colecciones

- **GIVEN** eventos de A y B intercalados en el tiempo
- **WHEN** se pide la página 2 con el cursor de la 1
- **THEN** su primer evento es el siguiente, en la secuencia global, al último de la página 1
- _Verificación pytest:_ `test_the_second_page_continues_the_first_across_collections` — **a crear** (integración)

#### Scenario: el plan recorre el índice por colección y no ordena la tabla

- **GIVEN** una org propia con volumen, varias colecciones, y el mismo string SQL que se ejecuta
- **WHEN** se corre `EXPLAIN (ANALYZE, FORMAT JSON)` sin filtro de archivo
- **THEN** hay un límite interno con `Actual Loops` igual a la cantidad de colecciones y a lo sumo `limit+1` filas por vuelta, sobre el índice de listado
- **AND** no hay `Seq Scan`, y el único `Sort` está encima de la unión de ramas
- _Verificación pytest:_ `test_the_multi_collection_listing_walks_the_index_once_per_branch` — **a crear** (integración; es el único que mata quitar el `LIMIT` por rama, equivalente en resultados)

#### Scenario: con filtro por archivo, el plan tampoco barre la tabla

- **GIVEN** el mismo montaje, con filtro por un archivo con historia en A y en B
- **WHEN** se corre el `EXPLAIN (ANALYZE, FORMAT JSON)` del string que se ejecuta
- **THEN** no hay `Seq Scan`, y la historia de las dos colecciones sale completa
- _Verificación pytest:_ `test_the_multi_collection_file_filter_never_seq_scans` y `test_the_file_filter_spans_every_selected_collection` — **a crear** (integración)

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

#### Scenario: más de 50 ids es 422, y 50 pasan

- **GIVEN** el sujeto Admin con la colección `a` en su conjunto resuelto
- **WHEN** pide con 51 repeticiones de `a`, y después con 50
- **THEN** responde 422 y 200
- _Verificación pytest:_ `test_more_than_fifty_collection_ids_return_422_and_fifty_are_accepted` — **a crear** (unit)

#### Scenario: la autorización se decide antes que la forma de la query

- **GIVEN** un request con la lista vacía y un `limit` fuera de rango
- **WHEN** se llama al endpoint
- **THEN** responde 403, no 422
- _Verificación pytest:_ `test_the_authorization_is_decided_before_the_query_is_validated` — **a crear** (unit; mata poner el tope antes que la autorización)

#### Scenario: una colección fuera del alcance del sujeto no devuelve eventos

- **GIVEN** un sujeto sin alcance sobre la colección pedida
- **WHEN** llama al endpoint para esa colección
- **THEN** no recibe ningún evento de esa colección
- _Verificación pytest:_ `test_drive_sync_events_are_scoped_to_the_callers_collection` — **EXISTENTE**, reapuntado
  (mata al mutante que quita el filtro por colección y al que quita la dependencia de autorización;
  sus sujetos MUST ser Admin, o el 403 del gate tapa el filtro por colección que el test mide)

#### Scenario: un id ajeno en la lista es 403, no un recorte

- **GIVEN** el sujeto Admin, una colección `a` de su conjunto resuelto y otra `x` fuera de él
- **WHEN** pide `?collection_id=a&collection_id=x`
- **THEN** responde 403 y no recibe ningún evento, tampoco de `a`
- _Verificación pytest:_ `test_a_foreign_collection_id_in_the_list_returns_403_without_events` — **a crear** (integración)

#### Scenario: un id repetido devuelve cada evento una vez

- **GIVEN** el sujeto Admin y eventos en `a`
- **WHEN** pide `?collection_id=a&collection_id=a`
- **THEN** cada evento de `a` sale una sola vez
- _Verificación pytest:_ `test_a_repeated_collection_id_returns_each_event_once` — **a crear** (integración; mata al handler que lee la query cruda)

#### Scenario: un sujeto que no es Admin no recibe eventos

- **GIVEN** un sujeto Área+Nivel con la colección pedida en su conjunto resuelto
- **WHEN** llama al endpoint, con y sin `unattributed=true`
- **THEN** responde 403 las dos veces
- _Verificación pytest:_ `test_the_unattributed_bucket_is_refused_to_a_member`

#### Scenario: el filtro por archivo devuelve sólo la historia de ese archivo

- **GIVEN** eventos de dos archivos distintos en la misma colección
- **WHEN** se pide la bitácora filtrando por el identificador de uno de ellos
- **THEN** todos los eventos devueltos son de ese archivo, en orden cronológico descendente
- _Verificación pytest:_ `test_drive_sync_events_can_be_filtered_by_file_id` — **EXISTENTE**

#### Scenario: el bucket sin colección se pide explícitamente y no viene por default

- **GIVEN** la misma ruta, pedida por el sujeto Admin con sus colecciones
- **WHEN** se llama con `unattributed=true`
- **THEN** el listado responde con los eventos **sin colección** de esa org, y la lista pedida sigue
  siendo el alcance de autorización
- **AND** sin el parámetro la respuesta es la de las colecciones, exactamente como antes
- _Verificación pytest:_ `test_the_unattributed_bucket_reaches_the_port_and_is_off_by_default` — **EXISTENTE**, reapuntado
  (mata al mutante que deja de reenviar el parámetro al puerto)

#### Scenario: con varias colecciones, el bucket trae sólo los eventos sin colección

- **GIVEN** eventos en A, en B y sin colección
- **WHEN** el Admin pide A y B con `unattributed=true`
- **THEN** todos los eventos devueltos tienen `collection_id` nulo
- _Verificación pytest:_ `test_the_unattributed_bucket_ignores_the_selection_it_authorizes` — **a crear** (integración)

#### Scenario: la ruta es bare, de sólo lectura, y la colección-scopeada ya no existe

- **GIVEN** la app FastAPI de producción
- **WHEN** se enumeran sus rutas
- **THEN** `/drive-sync-events` existe con sólo `GET`, y no existe `/collections/{collection_id}/drive-sync-events`
- _Verificación pytest:_ `test_the_listing_route_is_bare_get_only_and_the_scoped_route_is_gone` — **a crear** (unit; reemplaza a test_the_listing_route_is_collection_scoped_and_not_bare, sin backticks a propósito: es un nombre RETIRADO que ningún spec cita)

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
lo decide `design`; los dos mecanismos cumplen este requirement.

Esto **cierra la exposición del bucket sin colección** de la bitácora: `unattributed=true` devuelve
eventos de alcance organización, y los lee sólo el Admin.

Ninguna ruta de las dos superficies MUST quedar fuera del guard: el guard MUST reconocer la
superficie de fuentes por su prefijo y la de la bitácora por el segmento `drive-sync-events` en
**cualquier** parte del path, y MUST exigir la factory de cada superficie.
(Previously: la bitácora era `GET /collections/{collection_id}/drive-sync-events` con
`require_admin_subject()`, citado como `rbac.py:459`; *"las rutas MUST seguir siendo
colección-scopeadas, que es lo que mantiene su cobertura por el guardrail"*, y el guard las encontraba
por dos prefijos.)

#### Scenario: un Miembro con los 5 permisos de plataforma es rechazado en cada ruta

- **GIVEN** un sujeto Área+Nivel con la colección en su conjunto resuelto y los 5 permisos de
  plataforma concedidos, incluido `gestionar_fuentes_propias`
- **WHEN** llama a cada una de las seis rutas de la tabla
- **THEN** las seis responden 403 en `application/problem+json`
- _Verificación pytest:_ `test_a_member_is_refused_on_every_sources_and_drive_sync_route` — **EXISTENTE**, reapuntado a la ruta nueva
  (parametrizado sobre las seis; con los 5 permisos concedidos, porque sin ellos el test no distingue
  el gate de sujeto del gate de permiso)

#### Scenario: el Admin llega a cada ruta, incluida la subida manual

- **GIVEN** el sujeto Admin con la colección en su conjunto resuelto
- **WHEN** lista fuentes, pide `/formats`, sube un archivo `manual` y pide la bitácora
- **THEN** responde 200, 200, 201 y 200
- _Verificación pytest:_ `test_the_admin_subject_reaches_every_sources_and_drive_sync_route` — **EXISTENTE**, reapuntado
  (la subida es el caso que daba 403 al Admin: nunca ejerce claves de plataforma,
  `access_resolution.py:295-296`)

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
- _Verificación pytest:_ `test_admin_subject_many_returns_the_authorized_ids_once_in_order` — **a crear** (unit, `tests/unit/test_require_admin_subject_many.py`)

#### Scenario: un id ajeno en cualquier posición es 403

- **GIVEN** el sujeto Admin con `a` en su conjunto resuelto y `x` fuera de él
- **WHEN** la factory recibe `[x, a]` y, por separado, `[a, x]`
- **THEN** las dos responden 403
- _Verificación pytest:_ `test_admin_subject_many_refuses_when_the_first_or_the_last_id_is_foreign` — **a crear** (unit; mata `any` por `all` e iterar sin el primero o sin el último)

#### Scenario: la lista vacía es 403

- **GIVEN** el sujeto Admin
- **WHEN** la factory recibe una lista vacía
- **THEN** responde 403
- _Verificación pytest:_ `test_admin_subject_many_refuses_an_empty_list` — **a crear** (unit; `all([])` es verdadero, así que sin rama explícita la lista vacía pasaría)

#### Scenario: con todos los ids en su conjunto, un no Admin es 403

- **GIVEN** un sujeto Área+Nivel con `a` y `b` en su conjunto resuelto
- **WHEN** la factory recibe `[a, b]`
- **THEN** responde 403
- _Verificación pytest:_ `test_admin_subject_many_refuses_a_member_even_with_every_id_in_its_set` — **a crear** (unit)

#### Scenario: un id en blanco o un sub vacío son 403, no 500

- **GIVEN** el sujeto Admin, y por separado unos claims con `sub` vacío
- **WHEN** la factory recibe `collection_id=` (en blanco), y la lista válida con el `sub` vacío
- **THEN** responde 403 las dos veces, nunca 500
- **AND** un `collection_id` en el path o en el cuerpo no entra a la lista
- _Verificación pytest:_ `test_admin_subject_many_refuses_a_blank_id_with_403_not_500`, `test_admin_subject_many_rejects_an_empty_sub_before_authorizing` y `test_admin_subject_many_reads_only_the_query` — **a crear** (unit)

#### Scenario: ninguna ruta de las dos superficies queda sin su control de sujeto Admin

- **GIVEN** las rutas registradas en la app bajo `/collections/{collection_id}/sources` y toda ruta
  cuyo path contenga `drive-sync-events`
- **WHEN** se inspecciona su dependencia de autorización
- **THEN** las de fuentes usan `require_admin_subject()`, la de la bitácora `require_admin_subject_many()`, y ninguna usa `require()`
- _Verificación pytest:_ `test_every_sources_and_drive_sync_route_requires_the_admin_subject` — **EXISTENTE**, cambia
  (guard estructural; MUST llevar aserción anti-vacuidad —que encuentra al menos las seis rutas de la
  tabla—, porque un filtro de ruta que no matchea nada pasa siempre)

#### Scenario: el guard reporta una ruta de bitácora con la factory de una colección

- **GIVEN** una app fixture con una ruta cuyo path contiene `drive-sync-events`, gateada con `require_admin_subject()` a secas
- **WHEN** corre el detector de infractores
- **THEN** la reporta
- _Verificación pytest:_ `test_the_guard_reports_a_drive_sync_route_gated_by_the_single_collection_factory` — **a crear** (unit)
- _Y verificación pytest:_ `test_the_guard_reports_a_surface_route_gated_by_require` y `test_the_guard_reports_a_surface_route_that_carries_require_next_to_the_admin_subject` — **EXISTENTES**, siguen verdes

#### Scenario: toda ruta de la variante de conjunto exige la lista de ids

- **GIVEN** la app de producción, y una app fixture con una ruta que usa `require_admin_subject_many()` sin declarar `collection_id`
- **WHEN** corre el guard
- **THEN** en producción encuentra al menos una ruta y todas declaran `collection_id` requerido de tipo lista
- **AND** en el fixture reporta la ruta sin el parámetro
- _Verificación pytest:_ `test_every_multi_collection_route_requires_a_collection_id_list` — **a crear** (unit, `test_require_dependency.py`; hermano de `test_no_protected_endpoint_allows_optional_project_id`)

### Requirement: require-org-para-endpoints-de-alcance-organizacion

MUST existir `require_org(permission: str)`, que autoriza contra el grant de alcance `org` del
llamante y MUST NOT resolver ni exigir un identificador de colección.

Todo endpoint protegido MUST llevar una decisión de autorización de una de las **cinco** factories
—`require()`, `require_org()`, `require_admin_subject()`, `require_scope()` y
`require_admin_subject_many()`—, salvo las rutas razonadas en `_NO_AUTHORIZATION_DECISION`. Ninguna es
obligatoria por sí sola; lo prohibido es un endpoint protegido que no use **ninguna**. El guardián
MUST reconocer las cinco, cada una por su propio prefijo de nombre, de modo que
`require_admin_subject_many` no se confunda con `require_admin_subject`. El piso de sanidad del
guardián de colección obligatoria (rutas con `require()` o `require_admin_subject()`) MUST bajar a
`>= 7`, porque la bitácora deja `require_admin_subject()`.
(Previously: *"Todo endpoint protegido de este cambio MUST usar `require()` **o** `require_org()`; el
guardián existente se generaliza a ese invariante y su piso de sanidad (`>= 4`) sube"*. El vocabulario
real ya eran cuatro factories (`_is_protected`) y el piso era `>= 8`; este cambio agrega la quinta.)

> Este requirement sobrevive casi intacto y es **el precedente que `general-query-scope` cita**:
> `require_org()` ya es la forma de autorizar un endpoint sin colección en scope. El retiro del
> enum solo cambia el sujeto del ejemplo.

#### Scenario: require_org autoriza sin mirar el identificador de colección

- **GIVEN** un usuario cuyo sujeto es Admin y tiene concedido el permiso de administración que la operación exige
- **WHEN** se invoca `require_org(...)`
- **THEN** retorna la identidad sin exigir un identificador de colección en ningún lado de la request
- _Verificación pytest:_ `test_require_org_authorizes_without_project_id` — test EXISTENTE, **a reapuntar** (conservar el nombre es aceptable solo si se renombra junto con la columna; si el nombre se conserva, MUST actualizarse su cuerpo)

#### Scenario: el guardián acepta require_org como decisión de autorización válida

- **GIVEN** un endpoint protegido que usa `require_org()` en vez de `require()`
- **WHEN** corre el guardián generalizado
- **THEN** no lo marca como bypass, y sigue exigiendo scope resuelto en los que usan `require()`
- _Verificación pytest:_ `test_guard_accepts_require_org_as_valid_authorization_decision` — test EXISTENTE, sin cambios

#### Scenario: el guardián reconoce la quinta factory

- **GIVEN** la app de producción con la bitácora gateada por `require_admin_subject_many()`
- **WHEN** corre el guardián de "toda ruta lleva una decisión de autorización"
- **THEN** pasa; y sin la quinta factory en el reconocimiento, la reporta
- _Verificación pytest:_ `test_every_route_carries_an_authorization_decision` — test EXISTENTE, cambia (es la primera señal RED del cambio)

#### Scenario: el piso del guardián de colección obligatoria es siete

- **GIVEN** la app de producción
- **WHEN** corre el guardián de `collection_id` obligatorio
- **THEN** encuentra al menos siete rutas con `require()` o `require_admin_subject()`, y ninguna sin `collection_id` requerido
- _Verificación pytest:_ `test_no_protected_endpoint_allows_optional_project_id` — test EXISTENTE, cambia (`>= 8` → `>= 7`)

### Requirement: el-listado-de-fuentes-expone-estado-de-sync-y-ruta-relativa

Los ítems de la respuesta de `GET /collections/{collection_id}/sources` MUST incluir, por cada
fuente, su **estado de sincronización** tomado de un conjunto cerrado y predefinido de valores
(como mínimo: sincronizada, pendiente, suspendida por movimiento, acceso perdido, error de ingesta)
y, cuando la fuente proviene de Drive, su **ruta relativa almacenada completa**. Una fuente que no
proviene de Drive MUST reportar un valor del mismo conjunto cerrado que la identifique como no
sincronizada, nunca `null` ambiguo ni texto libre.

La respuesta MUST NOT incluir el diagnóstico crudo de Drive, ni identificadores de credencial, ni
ningún valor de configuración de la service account.

Este ciclo NO agrega ningún endpoint de **disparo** de sincronización: el motor corre por cron. Un
control de "sincronizar ahora" pertenece al nivel de carpeta y queda fuera de alcance. La
prohibición vale para **toda** ruta de la app cuyo path hable de sincronizar, no sólo para las que
están bajo `sources` o `collections`.
(Previously: el barrido de disparo se acotaba a rutas bajo `sources` o `collections`; la bitácora
bare `GET /drive-sync-events` queda fuera de ese acote y el ancla de no vacuidad nombraba la ruta
retirada.)

#### Scenario: cada fuente reporta un estado de sync del conjunto cerrado

- **GIVEN** una collection con fuentes de Drive en distintos estados y una fuente manual
- **WHEN** `GET /collections/{collection_id}/sources`
- **THEN** cada ítem trae un estado de sync perteneciente al conjunto cerrado
- **AND** la fuente manual reporta el valor "no sincronizada", no `null`
- _Verificación pytest:_ `test_list_sources_reports_a_closed_set_sync_status_for_every_source`

#### Scenario: la respuesta no filtra diagnóstico ni configuración de la credencial

- **GIVEN** una fuente de Drive en estado de error con diagnóstico crudo almacenado
- **WHEN** `GET /collections/{collection_id}/sources`
- **THEN** el cuerpo no contiene el diagnóstico crudo ni el email de la service account ni ningún valor de configuración de la credencial
- _Verificación pytest:_ `test_list_sources_never_leaks_drive_diagnostics_or_credential_config`

#### Scenario: no existe endpoint de disparo de sync

- **GIVEN** el esquema OpenAPI generado
- **WHEN** se buscan rutas de disparo de sincronización en **cualquier** path que hable de sincronizar
- **THEN** no existe ninguna
- **AND** el barrido alcanza `GET /drive-sync-events` (ancla de no vacuidad)
- _Verificación pytest:_ `test_openapi_exposes_no_manual_sync_trigger_endpoint` — **EXISTENTE**, cambia
  (`tests/unit/test_list_sources_endpoint.py`). Barre por **métodos de escritura**, no por
  substring de la ruta: el requirement habla de *disparar*, y un `GET` de solo lectura bajo
  una ruta que dice `sync` no dispara nada.

### Requirement: la-bitacora-publica-el-nombre-de-cada-archivo

Cada evento de `GET /drive-sync-events` MUST llevar un campo `file_name: string | null`, resuelto con
esta precedencia:

1. `payload.file_name` del evento (el nombre **al momento del evento**);
2. si el evento no lo trae, el último segmento de `relative_path` del estado de ese archivo en la
   org (el nombre **actual**; sólo alcanza a eventos escritos antes de este cambio). Si hay más de
   una fila de estado para el mismo `file_id`, MUST usarse la de `last_seen_at` más reciente;
3. si no hay estado, o su ruta es vacía, o el evento no tiene `file_id`: `null`.

La búsqueda del estado MUST ser **una sola consulta por página**, en la misma transacción y bajo el
mismo tenant que el listado, y MUST pedir sólo los `file_id` cuyos eventos no traen nombre; con
todos los nombres presentes MUST NOT ejecutarse. El filtro por archivo MUST seguir siendo por
`file_id`. El `payload` MUST publicarse sin cambios.
(Previously: la ruta era `GET /collections/{collection_id}/drive-sync-events`.)

#### Scenario: el nombre del evento gana sobre el del estado

- **GIVEN** un archivo renombrado de `viejo.docx` a `nuevo.docx`, con un evento que guardó `viejo.docx` y estado con ruta `Carpeta/nuevo.docx`
- **WHEN** se pide la bitácora
- **THEN** ese evento trae `file_name: "viejo.docx"`
- _Verificación pytest:_ `test_the_event_name_wins_over_the_current_state_name` (integración)

#### Scenario: un evento viejo sin nombre toma el nombre actual del estado

- **GIVEN** un evento sin `payload.file_name` y estado con ruta `Carpeta/Sub/plan.pdf`
- **WHEN** se pide la bitácora
- **THEN** el evento trae `file_name: "plan.pdf"`
- **AND** un evento sin estado, o con ruta vacía, trae `file_name: null`
- _Verificación pytest:_ `test_an_old_event_without_a_name_falls_back_to_the_state_name_or_null` (integración)

#### Scenario: la búsqueda del estado es una consulta por página y respeta la org

- **GIVEN** una página con tres eventos sin nombre de dos archivos, y otra org con estado para los mismos `file_id`
- **WHEN** se pide la página
- **THEN** se ejecuta exactamente una consulta de estado, y ningún nombre sale de la otra org
- **AND** con una página donde todos traen nombre, no se ejecuta ninguna
- _Verificación pytest:_ `test_state_names_are_read_in_one_query_per_page_within_the_org` (integración)

#### Scenario: la precedencia es una función pura

- **GIVEN** la función que resuelve el nombre
- **WHEN** recibe nombre de payload y ruta; sólo ruta; ruta vacía; nada; y payload con nombre vacío
- **THEN** devuelve el del payload; el último segmento; `null`; `null`; y cae a la ruta
- _Verificación pytest:_ `test_event_file_name_precedence_is_payload_then_state_then_null` (unidad; mutación exigida: invertir el orden y quitar el caso vacío)

### Requirement: la-bitacora-publica-la-frecuencia-del-sincronizador

La respuesta de `GET /drive-sync-events` MUST llevar
`sync_schedule: {enabled: bool, minutes_past_hour: int[]}`:

- `minutes_past_hour` MUST salir de **la misma constante** con la que se registra el cron de
  sincronización de Drive, ordenada ascendente. La constante MUST vivir en un módulo puro de
  `application/`; la API MUST NOT importar la configuración del worker.
- `enabled` MUST ser verdadero **sólo** si se cumplen las dos condiciones con que el cron hace
  trabajo: `drive_sync_enabled` y un `drive_sync_database_url` no vacío.

La respuesta sigue sin total ni estimado.
(Previously: la ruta era `GET /collections/{collection_id}/drive-sync-events`.)

#### Scenario: el cron y la respuesta leen la misma constante

- **GIVEN** la constante de minutos y la configuración del worker
- **WHEN** se compara el cron de `run_drive_sync` con la constante
- **THEN** sus minutos son exactamente los de la constante
- _Verificación pytest:_ `test_the_drive_sync_cron_runs_on_the_published_schedule` (`test_drive_sync_worker.py`)
- _Y verificación pytest:_ `test_worker_settings_registers_the_drive_sync_cron` — **EXISTENTE**, sin cambios

#### Scenario: enabled exige las dos condiciones

- **GIVEN** las cuatro combinaciones de `drive_sync_enabled` y DSN vacío o no
- **WHEN** se pide la bitácora
- **THEN** `enabled` es verdadero sólo con el flag encendido y el DSN no vacío
- _Verificación pytest:_ `test_sync_schedule_enabled_requires_the_flag_and_the_sweep_dsn` (mutación exigida: `and`→`or` y quitar cada condición)

#### Scenario: la respuesta publica los minutos ordenados

- **GIVEN** la constante vigente
- **WHEN** se pide la bitácora
- **THEN** `sync_schedule.minutes_past_hour` es `[5, 20, 35, 50]`
- _Verificación pytest:_ `test_drive_sync_events_response_carries_the_sync_schedule`
