# Delta: rbac-authorization

> **Change:** `inventario-documentos-por-cliente` (diseño D16–D17). La lectura del contenido de una
> fuente identificada **solo por su id** deniega con 404, no con 403: la ruta no trae colección, así
> que un 403 por "colección no concedida" contra un 404 por "no existe" sería un oráculo de existencia.
> Es la misma convención que `conversation-endpoints` ("no existe" e "inaccesible" no se distinguen).
> `verificacion-de-membresia-a-la-coleccion` decía que una colección ausente del conjunto **MUST**
> dar 403 sin excepción, lo que contradecía el diseño; se acota.

## MODIFIED Requirements

### Requirement: verificacion-de-membresia-a-la-coleccion

(Renamed from `verificacion-de-membresia-al-proyecto` — ADR-040 rename-restante, task 3.5. El
cuerpo ya hablaba enteramente de "colección"; solo el ID seguía en español "proyecto". Cero cambio
de comportamiento ni de prosa del cuerpo — ver Reason/Migration en
`openspec/changes/adr-040-rename-restante/specs/rbac-authorization/spec.md`.)

La autorización MUST verificar, **antes** que cualquier otra cosa, que la colección solicitada
pertenece al **conjunto de colecciones accesibles** que se resuelve para el sujeto del usuario a
partir de sus grants de contenido. Si la colección no está en ese conjunto, MUST lanzar
`ForbiddenError` (HTTP 403) sin importar qué permisos nombrados tenga el sujeto. La pertenencia al
conjunto es verificación previa a la verificación del permiso.

**Excepción cerrada: lectura de contenido de una fuente por id.** Cuando la request identifica una
fuente **solo por su id** y la colección se deduce de la fila (hoy, únicamente
`GET /sources/{source_id}/download`), una colección ausente del conjunto MUST denegarse con el **mismo
404** que una fuente inexistente (`§lectura-de-contenido-de-una-fuente-por-id`), nunca con 403. Agregar
otra ruta a esta excepción MUST hacerse editando este párrafo.

El conjunto MUST resolverse desde la base por request y MUST NOT leerse de claims del token
(ADR-038: la autorización se resuelve en Postgres, no en el token). La **ausencia** de acceso MUST
expresarse como ausencia de la colección en el conjunto, nunca como una entrada en `false`.

(Previously, `inventario-documentos-por-cliente`: la denegación por colección fuera del conjunto era
403 en todos los casos, sin excepción para lecturas por id de fuente.)

(Previously: verificaba `project_id in claims.project_ids` y luego el rol del enum en
`claims.roles[project_id]`.)

#### Scenario: usuario sin acceso a la colección recibe 403

- **GIVEN** un usuario cuyo conjunto resuelto de colecciones accesibles contiene `col-A` y no `col-B`
- **AND** se solicita acceso a `col-B`
- **WHEN** se ejecuta la autorización
- **THEN** lanza `ForbiddenError` con mensaje **genérico** (`"Forbidden"`) — NO revela si el motivo es falta de acceso o falta de permiso
- **AND** el mensaje MUST NOT contener el identificador de la colección solicitada, el número de Nivel ni el nombre del permiso
- _Verificación pytest:_ `test_non_member_raises_forbidden` y `test_non_member_message_does_not_leak` — tests EXISTENTES, **a reapuntar** (la propiedad probada sobrevive: colección fuera del conjunto → 403 genérico)

#### Scenario: usuario con la colección en su conjunto y el permiso requerido es autorizado

- **GIVEN** un usuario cuyo conjunto resuelto contiene `col-A`
- **AND** cuyo sujeto tiene el permiso nombrado que la operación exige
- **WHEN** se ejecuta la autorización sobre `col-A`
- **THEN** NO lanza ninguna excepción
- _Verificación pytest:_ `test_subject_with_grant_is_authorized` — reescribe `test_member_with_sufficient_role_no_exception`

#### Scenario: la colección está en el conjunto pero falta el permiso nombrado

- **GIVEN** un usuario cuyo conjunto resuelto contiene `col-A`
- **AND** cuyo sujeto NO tiene el permiso que la operación exige
- **WHEN** se ejecuta la autorización sobre `col-A`
- **THEN** lanza `ForbiddenError`
- _Verificación pytest:_ `test_collection_in_set_without_permission_is_forbidden` — reescribe `test_member_without_role_entry_raises_forbidden`

#### Scenario: la lectura de una fuente por id de una colección no concedida es 404, no 403

- **GIVEN** un usuario con `col-A` en su conjunto y una fuente viva de `col-B`
- **WHEN** pide `GET /sources/{source_id}/download` de esa fuente
- **THEN** responde 404, idéntico al de un id inexistente, y nunca 403
- _Verificación pytest (integración):_ `test_every_download_denial_is_the_same_404` — **a crear** (`source-download`)

## ADDED Requirements

### Requirement: lectura-de-contenido-de-una-fuente-por-id

La decisión de leer el contenido de una fuente MUST ser una función **pura** de la fila de la fuente
(leída bajo el GUC de la org del token) y del conjunto resuelto del perfil: autoriza **si y solo si**
la fila existe, `deleted_at IS NULL` y su `collection_id` pertenece a `profile.collection_ids`. MUST
NOT exigir ningún permiso nombrado (leer el contenido es la misma capacidad que consultarlo en el
chat) y MUST NOT conceder nada por ser el sujeto Admin: el Admin sin la colección en su conjunto
resuelto es denegado como cualquiera. La denegación MUST ser indistinguible de la inexistencia.

#### Scenario: la tabla de verdad de la lectura por id

- **GIVEN** las combinaciones fila ausente / borrada / viva × colección dentro / fuera del conjunto, y el sujeto Admin y un sujeto Área+Nivel
- **WHEN** se evalúa la función
- **THEN** autoriza solo con fila viva y colección dentro del conjunto, para los dos sujetos por igual
- _Verificación pytest (unit, mutación obligatoria de cada conjunción y del `not` de `deleted_at`):_ `test_source_content_read_requires_live_row_and_collection_in_set` — **a crear**

#### Scenario: la función no hace I/O

- **GIVEN** la función de lectura por id
- **WHEN** se la invoca con la fila y el perfil como argumentos, sin conexión
- **THEN** decide sin abrir conexión ni ejecutar ninguna query
- _Verificación pytest (unit):_ `test_source_content_read_decision_is_pure` — **a crear**
