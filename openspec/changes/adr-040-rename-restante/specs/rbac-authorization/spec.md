# Delta for rbac-authorization

## RENAMED Requirements

### Requirement: verificacion-de-membresia-al-proyecto → verificacion-de-membresia-a-la-coleccion

(Reason: el cuerpo del requirement ya habla enteramente de "colección"/"conjunto de colecciones
accesibles" (`col-A`, `col-B`); solo el ID seguía en español con la palabra vieja. Es uno de los dos
IDs señalados explícitamente en el brief de este cambio — ver también `api-endpoints
§coleccion-invisible-retorna-403`, un TERCER caso encontrado en el árbol y no anticipado por el
brief.)
(Migration: cero cambio de comportamiento ni de prosa — el cuerpo, los tres escenarios y sus
verificadores (`test_non_member_raises_forbidden`, `test_non_member_message_does_not_leak`,
`test_subject_with_grant_is_authorized`, y el tercero de "falta el permiso nombrado") quedan
exactamente iguales; solo cambia el slug del ID.)

## ADDED Requirements

### Requirement: el-resolver-de-collection-id-no-comparte-clave-de-path-con-otra-ruta

`_resolve_project_id` (`api/dependencies/rbac.py:108`, a renombrar a `_resolve_collection_id` en
este cambio) MUST leer el path-param de colección bajo una clave que **ningún otro grupo de rutas**
use para un recurso distinto. Concretamente: `/personal-projects/{project_id}` usa hoy el segmento
literal `project_id`, el mismo nombre que el resolver extrae de `request.path_params`. Es una mina
latente-no-viva: no explota hoy porque las 7 rutas de `personal_projects.py` autorizan con
`require_scope()`, que no invoca este resolver — pero CUALQUIER ruta nueva de proyecto personal que
en el futuro use `require()`/`require_org()`/`require_admin_subject()` heredaría, en silencio, una
autorización de colección sobre un id que es de otro recurso.

Renombrar solo los símbolos Python (`ProjectId`→algo, `_resolve_project_id`→algo) sin tocar el
segmento de path deja la mina exactamente donde estaba, invisible bajo un nombre nuevo. Renombrar
el segmento de colección a `collection_id` en las rutas de `sources`/`documents`/`validate` Y el
resolver a la vez es lo único que la desactiva: dos nombres de path-param distintos para dos
recursos distintos, así que ninguna ruta de `/personal-projects/` puede alimentar el resolver de
colección por coincidencia de nombre.

#### Scenario: el resolver de colección no encuentra un match en una ruta de proyecto personal

- **GIVEN** una request a `GET /personal-projects/{project_id}` con un `project_id` real
- **WHEN** se inspecciona qué clave de path-param leería `_resolve_collection_id`
- **THEN** la clave que el resolver busca (`collection_id`) MUST NOT existir en los path_params de
  esa ruta — el único parámetro presente es `project_id`, de otro recurso
- _Verificación pytest:_ `test_collection_id_resolver_key_does_not_collide_with_personal_project_routes` — test a escribir en este cambio

#### Scenario: una ruta futura de proyecto personal con require() no queda autorizada por colección

Control de regresión, para que el hazard no reaparezca si alguna ruta de `personal_projects.py`
migra a otra factory de autorización en el futuro.

- **GIVEN** un endpoint hipotético `GET /personal-projects/{project_id}` cableado con `require()`
  en vez de `require_scope()`
- **WHEN** se invoca con un `project_id` que NO es una colección del conjunto resuelto del sujeto
- **THEN** el resolver de colección NO extrae ningún valor de esa ruta (nombre de path-param no
  coincide), así que `require()` recibe `collection_id=None` y rechaza con `ForbiddenError`
  incondicional — nunca autoriza por accidente contra un id de proyecto personal
- _Verificación pytest:_ `test_a_hypothetical_require_gated_personal_project_route_cannot_authorize_by_name_collision` — test a escribir en este cambio, o cubierto por un guard AST equivalente si tasks lo decide así
