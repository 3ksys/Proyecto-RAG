# Delta for conversation-endpoints

## MODIFIED Requirements

### Requirement: rutas-de-conversacion-propia-sin-coleccion-en-el-path

**Ninguna ruta de conversación propia MUST llevar una colección en el path.** Las cinco rutas son:

| Método y ruta | Auth |
|---|---|
| `GET /conversations` | `require_scope()`, sin permiso nombrado |
| `GET /conversations/{conversation_id}` | `require_scope()`, sin permiso nombrado |
| `PATCH /conversations/{conversation_id}` | `require_scope()`, sin permiso nombrado |
| `DELETE /conversations/{conversation_id}` | `require_scope()`, sin permiso nombrado |
| `POST /conversations/{conversation_id}/share` | `require_scope("compartir_conversaciones")` |

`GET /collections/{collection_id}/conversations` MUST NOT existir. No se renombra a
`/areas/{area_id}/…` ni a ninguna otra forma anidada.

El router MUST cablearse con `include_router` en `api/main.py`. El guardrail generalizado —todo
endpoint protegido usa exactamente una de `require()` / `require_org()` / `require_admin_subject()`
/ `require_scope()`— MUST cubrir las cinco rutas.
(Previously: el texto normativo prohibía `GET /projects/{project_id}/conversations`; tras el rename
el segmento retirado es de COLECCIÓN, así que la prohibición se reformula sobre
`/collections/{collection_id}/conversations`.)

#### Scenario: las cinco rutas de conversación existen sin ningún segmento de colección (A3)

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas registradas
- **THEN** existen `GET /conversations`, `GET|PATCH|DELETE /conversations/{conversation_id}` y
  `POST /conversations/{conversation_id}/share`
- **AND** ninguna de las cinco contiene el segmento `{collection_id}`
- _Verificación pytest:_ `test_conversation_routes_carry_no_collection_segment`

#### Scenario: ninguna ruta de conversación está anidada bajo /collections/ (A3, restablecido)

**Restablece la propiedad que el guard viejo defendía, sin quedar vacío por el rename.** El guard
`test_no_conversation_route_remains_under_the_projects_prefix` se volvía trivial: tras mover
`sources` a `/collections/{collection_id}/...`, literalmente ningún backend route sigue empezando
con `/projects/` —ni de conversación ni de ninguna otra cosa—, así que la aserción "ninguna ruta bajo
`/projects/` es de conversación" pasaría aunque el bug reapareciera. La propiedad que sí sigue
teniendo sujeto es "ninguna ruta de conversación está anidada bajo `/collections/{collection_id}/`",
porque ESE prefijo sigue existiendo (lo usan `sources`).

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas cuyo path empieza con `/collections/{collection_id}/`
- **THEN** ninguna de ellas es de conversación — sólo quedan las de `sources`
- _Verificación pytest:_ `test_no_conversation_route_remains_under_the_collections_prefix` — **a
  reescribir en tasks** desde `test_no_conversation_route_remains_under_the_projects_prefix`, que
  queda vacío y NO alcanza con renombrar: el cuerpo debe apuntar al prefijo nuevo, no solo el nombre

#### Scenario: no queda ninguna ruta de conversación anidada con el patrón viejo (A3, restablecido)

Mismo defecto que el escenario anterior, aplicado al segundo guard existente
(`test_the_nested_conversation_routes_are_gone`): ese test emite requests literales a
`/projects/{id}/conversations...`; tras el rename esas rutas ya no resuelven NADA (ni `sources` vive
ahí), así que un 404 no prueba que la app rechace específicamente una conversación anidada.

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se emite `GET|PATCH|DELETE /collections/{collection_id}/conversations[...]` y
  `POST .../conversations/{id}/share` para un `collection_id` real
- **THEN** las cinco responden 404 (no existen como rutas de conversación bajo `/collections/`)
- _Verificación pytest:_ `test_no_conversation_route_is_nested_under_collections` — **a reescribir en
  tasks** desde `test_the_nested_conversation_routes_are_gone`, apuntando al prefijo `/collections/`

#### Scenario: las cinco autorizan con require_scope y ninguna con require (A3)

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se lee la factory de autorización de cada una de las cinco rutas de conversación
- **THEN** las cinco usan `require_scope`, ninguna usa `require`/`require_org`/`require_admin_subject`
- _Verificación pytest:_ `test_conversation_routes_all_authorize_with_require_scope`

#### Scenario: el listado por persona no exige ser administrador

- **GIVEN** un JWT de un Miembro sin ningún permiso de administración, con una conversación propia
- **WHEN** `GET /conversations`
- **THEN** HTTP 200 y la conversación aparece
- _Verificación pytest:_ `test_person_scoped_list_does_not_require_an_admin_subject`

#### Scenario: el guardrail de collection_id opcional sigue en verde

- **GIVEN** las rutas de conversación después de este cambio
- **WHEN** corre el guardrail existente sobre todos los endpoints protegidos
- **THEN** pasa sin modificaciones: ninguna ruta admite `collection_id` opcional
- _Verificación pytest:_ `test_no_protected_endpoint_allows_optional_project_id` — **conserva su
  nombre viejo a propósito**: verifica una propiedad genérica de la dependency `require()`, no una
  ruta de conversación específica; renombrarlo es opcional y se deja anotado para tasks

---

### Requirement: conversacion-invisible-por-rls-responde-404-no-403

Una conversación de otro dueño es **invisible** bajo RLS. La respuesta correcta es **404, no 403**.
MUST aplicarse a las cuatro rutas de conversación —incluido el borrado— y al `conversation_id`
recibido por `POST /query`.

En el borrado la regla tiene una obligación extra: una conversación invisible MUST responder 404 y
MUST NOT destruir nada.

**Precisión para no contradecir el corpus vigente:** `api-endpoints §coleccion-invisible-retorna-403`
unifica en **403** el caso del `collection_id` —ahí la frontera es la pertenencia al conjunto
resuelto, resuelta antes de tocar la base—, y eso no cambia. Las dos reglas conviven porque protegen
recursos distintos: `collection_id` fuera del conjunto ⇒ 403; `conversation_id` invisible bajo RLS
⇒ 404.
(Previously: la precisión citaba `api-endpoints §proyecto-invisible-retorna-403` y hablaba de
`project_id`; el ID y el vocabulario se actualizan junto con el rename de esa capability.)

Un `conversation_id` que no existe y uno que existe pero es de otro dueño MUST ser
**indistinguibles**. En el borrado se agrega un tercer caso indistinguible: uno **ya borrado**.

#### Scenario: la conversación de otro dueño responde 404

- **GIVEN** dos personas de la misma organización, y una conversación del dueño B
- **WHEN** el dueño A hace `GET` y luego `PATCH` sobre ese `conversation_id`
- **THEN** las dos respuestas son HTTP 404 problem+json
- **AND** el título de la conversación de B no cambió
- _Verificación pytest:_ `test_other_owner_conversation_returns_404_on_get_and_patch`

#### Scenario: borrar la conversación de otro dueño responde 404 y no destruye nada

- **GIVEN** dos personas de la misma organización y una conversación del dueño B con tres turnos
- **WHEN** el dueño A hace `DELETE` sobre ese `conversation_id`
- **THEN** HTTP 404 problem+json, la fila de B y sus turnos siguen existiendo
- **AND** control positivo: el mismo `DELETE` hecho por B devuelve 204 y deja cero turnos
- _Verificación pytest:_ `test_other_owner_conversation_delete_returns_404_and_leaves_it_intact`

#### Scenario: inexistente y ajena son indistinguibles

- **GIVEN** un UUID que no corresponde a ninguna fila y el UUID de una conversación ajena
- **WHEN** se consultan los dos
- **THEN** mismo status 404 y mismo cuerpo problem+json salvo campos no discriminantes
- _Verificación pytest:_ `test_nonexistent_and_foreign_conversation_are_indistinguishable`

#### Scenario: inexistente, ajena y ya borrada son indistinguibles en el borrado

- **GIVEN** un UUID inexistente, uno ajeno y uno propio ya borrado
- **WHEN** se hace `DELETE` sobre los tres
- **THEN** las tres respuestas 404 problem+json, salvo campos no discriminantes
- _Verificación pytest:_ `test_delete_nonexistent_foreign_and_already_deleted_are_indistinguishable`

(El escenario "un project_id fuera de los claims sigue respondiendo 403" que vivía acá se retira —
ver `## REMOVED Requirements` abajo. No se reemplaza: la propiedad de 403-por-colección-fuera-de-
conjunto ya vive, completa, en `api-endpoints §coleccion-invisible-retorna-403`.)

## REMOVED Requirements

### Requirement: scenario "un project_id fuera de los claims sigue respondiendo 403"

(Reason: defecto pre-existente e independiente de este rename, encontrado durante el explore de este
cambio. El escenario afirmaba `GET /projects/proj-9/conversations` → 403 usando
`claims.project_ids`, pero: (1) esa ruta la retiró A3 —el propio requirement que la contiene, dos
párrafos arriba, dice que NO existe—; (2) `claims.project_ids` se retiró en PR2b; (3) su verificador
citado, `test_conversation_route_with_foreign_project_id_returns_403`, no existe como `def` en
ningún archivo de test — sólo sobrevive en prosa ("RE-POINTED from...") en
`test_conversation_endpoints.py:20,1331` y `test_conversations_endpoint.py:952`, apuntando al test
real `test_a_foreign_collection_no_longer_gates_a_conversation_route`, que prueba la propiedad
OPUESTA: un caller sin ninguna colección en su conjunto SÍ llega a su propio historial con 200, ya
que el filtro por colección se retiró junto con la ruta anidada.)
(Migration: ninguna. La propiedad de 403-por-colección-fuera-de-conjunto para RUTAS DE COLECCIÓN
—no de conversación— sigue cubierta por `api-endpoints §coleccion-invisible-retorna-403`, que nunca
dependió de este escenario. `test_a_foreign_collection_no_longer_gates_a_conversation_route` queda
como el verificador vigente de que las rutas de conversación NO gatean por colección, y no necesita
tocarse en este cambio: su nombre ya dice "collection", no "project".)
