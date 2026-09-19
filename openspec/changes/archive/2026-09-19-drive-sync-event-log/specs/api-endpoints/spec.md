# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`. Este delta **sólo agrega** un endpoint de lectura.
Ningún requirement existente cambia: ninguno enumera las rutas de fuentes de forma cerrada, y el
barrido sobre `openspec/specs/` no encontró ningún requirement que prohíba paginar un endpoint
(las menciones a paginación son de `sources-management`, `conversation-endpoints` y
`areas-folders-levels`, y todas están **scopeadas a su propia superficie**).

## ADDED Requirements

### Requirement: get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset

MUST existir `GET /collections/{collection_id}/drive-sync-events`, de **sólo lectura**, que devuelva
la bitácora de sincronización de Drive de esa colección, más recientes primero.

**Autorización.** MUST usar el **mismo alcance que el listado de fuentes**: alcance por colección
**sin permiso nombrado**. **MUST NOT** introducirse ninguna clave de permiso nueva, y **MUST NOT**
gatearse con un requisito más estricto que la pantalla de fuentes, que ya muestra los mismos nombres
de archivo bajo el mismo alcance. La ruta MUST ser colección-scopeada y **MUST NOT** ser bare, que es
la condición bajo la cual el guardrail de rutas protegidas del repo la cubre.

> **Y una calificación que el requirement MUST llevar, porque sin ella la prosa dice menos de lo que
> el endpoint hace.** Con `unattributed=true` la respuesta incluye los eventos cuyo `collection_id`
> es nulo, y esos son de **alcance ORGANIZACIÓN**, no de la colección del path: quedan acotados sólo
> por RLS. La consecuencia es que alguien con acceso a **una** colección lee nombres de archivo de
> toda la unidad de Drive de su organización, más el `drive_id` de los eventos de cursor retenido.
>
> **No es un agujero de autorización y está medido**: `require()` devuelve 403 si la colección del
> path no está en el conjunto resuelto del llamante, y los archivos del bucket **no pertenecen a
> ninguna colección**, así que no cruzan ningún control de acceso existente. Pero es un
> ensanchamiento real, es la única forma de cumplir el scenario que pide que el evento sin colección
> sea *legible por el listado de esa org*, y **tiene que ser una decisión visible en el requirement y
> no un efecto colateral que solo viva en un docstring**. Lo levantó el validador acotado del review
> como reserva; ver `reviews/ledger.md`.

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
  (mata al mutante que quita el filtro por colección y al que quita la dependencia de autorización)

#### Scenario: el filtro por archivo devuelve sólo la historia de ese archivo

- **GIVEN** eventos de dos archivos distintos en la misma colección
- **WHEN** se pide la bitácora filtrando por el identificador de uno de ellos
- **THEN** todos los eventos devueltos son de ese archivo, en orden cronológico descendente
- _Verificación pytest:_ `test_drive_sync_events_can_be_filtered_by_file_id` — **EXISTENTE**

#### Scenario: el bucket sin colección se pide explícitamente y no viene por default

- **GIVEN** la misma ruta de colección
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

---

### Requirement: el-comentario-que-declara-que-ningun-endpoint-esta-paginado-deja-de-ser-cierto

Este ciclo **invalida** una afirmación escrita en dos lugares del frontend: que
`GET /collections/{collection_id}/sources` no está paginado **y que por eso ningún endpoint del repo
lo está**. La primera mitad sigue siendo cierta; la segunda deja de serlo con el endpoint de arriba.

Las dos apariciones MUST corregirse **en el mismo commit** que agrega el endpoint: el docstring de
`apps/frontend/lib/pagination.ts` y el docstring de `apps/frontend/tests/unit/lib/pagination.test.ts`,
que repite la misma afirmación. Dejar cualquiera de las dos es la forma exacta del defecto "MUST
colgado" que este repo ya documenta cinco veces, sólo que en un comentario.

> **Corrección al `design.md` (V3), reportada y no acomodada.** V3 afirma *"No existe
> `lib/pagination.test.ts`"*. **Es falso**: el archivo existe
> (`apps/frontend/tests/unit/lib/pagination.test.ts`, 12 tests vivos). Lo que sí se confirma es la
> conclusión de V3 —ningún test **ejecuta** la verificación de "5 rutas, ninguna paginada"; es prosa
> en el docstring— pero el hecho colateral importa, porque la afirmación rancia vive en **dos**
> archivos y no en uno, y arreglar sólo el que V3 nombra dejaría la otra mitad mintiendo.

#### Scenario: ningún comentario del frontend afirma que no hay endpoints paginados

- **GIVEN** el árbol después del cambio
- **WHEN** se busca la afirmación "none paginated" (y su equivalente) bajo `apps/frontend/`
- **THEN** no queda ninguna ocurrencia que afirme la propiedad global
- _Verificación:_ **grep en el mismo commit**, sin `head` — no lleva test propio; un guard textual
  sobre prosa de comentarios sería más frágil que el defecto que previene
