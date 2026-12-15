# Spec: rbac-authorization

> **Capability:** `rbac-authorization`
> **Origen:** `openspec/changes/bloque-2-auth-rbac/specs/rbac-authorization/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-2-auth-rbac`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Modifico 2**: `verificacion-de-membresia-al-proyecto`, `forbidden-error-bien-definido`. **Agrego 2**: `autorizacion-por-sujeto-y-permiso-nombrado`, `cobertura-de-la-resolucion-de-permisos`. **Removio 2** (con Reason y Migration en el delta): `matriz-de-permisos-rol-accion`, `cobertura-de-matriz-completa`.
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/rbac-authorization/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
>
> **Modificado por `sesion-multipestana-y-proyectos-admin`** (carril Grande, archivado el 2026-10-05). **Modifico 1**: `autorizacion-por-sujeto-y-permiso-nombrado`.
> Delta de origen: `openspec/changes/archive/2026-10-05-sesion-multipestana-y-proyectos-admin/specs/rbac-authorization/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-05-sesion-multipestana-y-proyectos-admin/reviews/ledger.md`, no es un receipt) y deudas declaradas en `sdd/sesion-multipestana-y-proyectos-admin/archive-report` (Engram).
> **Restaurado al archivar:** el delta copió el bloque MODIFIED sin el escenario `la resolución no hace I/O`
> (`test_permission_resolution_is_pure_without_io`, test EXISTENTE) y sin declararlo como retiro: su preámbulo
> solo agrega una excepción y deja la función intacta. Se conserva el escenario verbatim de la base. Se
> quitó la marca "a crear" del verificador nuevo (el test existe).

| Campo | Valor |
|-------|-------|
| Capability | `rbac-authorization` |
| Change | `bloque-2-auth-rbac` |
| Tarea roadmap | B2.5 |
| Trazabilidad proposal | §What Changes §5 — "RBAC service: chequeo por recurso" |
| Decisiones resueltas | G3 (roles scoped a proyecto, `roles{}` mapa `project_id → role` en Claims) |
| ADR relacionados | ADR-001 (lógica pura sin I/O), ADR-002 (defensa en profundidad: RBAC app + RLS Postgres) |
| Archivos afectados | `apps/backend/src/mobeats_kb/application/services/rbac.py` (completar `pass`), `domain/value_objects/enums.py` (sin cambios) |
| Depende de | B2.4 (Claims inyectado en contexto) |
| Habilita | B3 (todos los endpoints protegidos usan `RbacService.authorize()`) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_rbac_service.py` |

---

## Nota de testing (Strict TDD)

`RbacService` es **lógica pura sin I/O**. Es el candidato ideal para Strict TDD: no necesita mocks, no necesita fixtures de red, corre en microsegundos. Los tests MUST cubrir el producto cartesiano de los **dos ejes reales** de una autorización sobre una colección —**pertenencia de la colección al conjunto resuelto** × **tenencia del permiso nombrado que la operación exige (incluido el caso `None`, sin permiso nombrado)**— y, como **tercera forma aparte y no ordenada respecto de esos dos**, el **sujeto Admin** (`authorize_admin_subject`, `application/services/rbac.py:128`) y el alcance de organización sin colección (`authorize_org`, `:260`). Se espera cobertura del 100% de las ramas de `authorize()`, `authorize_admin_subject()` y `authorize_org()`.
(Previously: exigía *"la matriz completa `rol × acción × membresía` (5 roles × 4 acciones = 20 combinaciones)"*. Ni los 5 roles ni las 4 acciones existen: el enum `Action` se retiró del producto y `claims.roles` dejó de ser entrada de autorización —lo garantiza el guard AST `tests/unit/test_claims_are_not_an_authorization_input.py:95`—, así que la cuenta de 20 nombraba un espacio inexistente. No se la reemplaza por otra cuenta: la obligación de cobertura se enuncia **por ejes**, porque el conjunto de permisos nombrados cambia con el requerimiento y una cifra fija se pondría rancia igual que ésta.)

---

## Requirements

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
- _Verificación pytest (integración):_ `test_every_download_denial_is_the_same_404` (`source-download`)

### Requirement: forbidden-error-bien-definido

`ForbiddenError` MUST ser una excepción del dominio de aplicación (no una excepción de FastAPI ni
de una librería externa). MUST ser catcheable en el middleware para retornar HTTP 403 con body
JSON `{"detail": "Forbidden"}`. MUST NOT exponer detalles internos del usuario, del Área, del
Nivel ni del permiso denegado en la response HTTP.
(Previously: la prohibición de fuga se enunciaba sobre "el rol"; el escenario usaba un usuario
`viewer` intentando `Action.DELETE`.)

> **FASE DE VERIFICACIÓN (NO confundir con B2.5).** Los dos escenarios HTTP de abajo
> (`test_forbidden_error_returns_403`, `test_403_body_does_not_leak_role_info`) ejercitan el
> **exception handler del middleware**, que es código de la Fase 5 / B2.4 (`jwt-middleware`), NO de
> la Fase 1 / B2.5. El test de la Fase 1 que cubre la no-fuga a nivel de dominio es
> `test_forbidden_error_does_not_leak_role_or_action` (sobre `str(exc)`), que NO sustituye a los
> dos tests HTTP. Un verify de B2.5 NO debe declarar estos dos escenarios cubiertos.

#### Scenario: ForbiddenError se captura en el middleware como 403

- **GIVEN** un handler cuya autorización falla por falta de permiso
- **WHEN** el middleware captura `ForbiddenError`
- **THEN** retorna HTTP 403 con body `{"detail": "Forbidden"}` (o mensaje equivalente, sin revelar el sujeto ni el recurso)
- _Verificación pytest:_ `test_forbidden_error_returns_403` — test EXISTENTE, sin cambios

#### Scenario: ForbiddenError no expone el sujeto ni el permiso en la response

- **GIVEN** un usuario de `Tecnología` Nivel 2 al que se le deniega una operación que exige `gestionar_fuentes_propias`
- **WHEN** el middleware retorna HTTP 403
- **THEN** el body JSON NO contiene el nombre del área, el número del Nivel, el alias del Nivel ni el nombre del permiso denegado
- _Verificación pytest:_ `test_403_body_does_not_leak_role_info` — test EXISTENTE, **a reescribir** manteniendo el nombre (la propiedad es la misma; cambian los literales que se asevera que NO aparecen)

### Requirement: autorizacion-por-sujeto-y-permiso-nombrado

La decisión de autorización MUST ser una función de `(sujeto, permiso nombrado) → bool`, donde el
**sujeto** es una combinación Área+Nivel o el rol Admin, y el **permiso nombrado** es uno de los 5
de plataforma o uno de los 6 de administración. La función MUST cumplir:

1. **Dispersa y fail-closed**: la ausencia de una concesión MUST significar denegado. MUST NOT
   existir un default permisivo ni un atajo por condición de administrador.
2. **Sin jerarquía**: ningún permiso MUST implicar otro. Otorgar un permiso "más fuerte" MUST NOT
   habilitar uno "más débil", porque no existe un orden entre ellos.
3. **Sujetos disjuntos**: un permiso de administración MUST ser concedible solo al sujeto Admin, y
   un permiso de plataforma solo a un sujeto Área+Nivel. Cruzarlos MUST rechazarse (§6.4: otorgar
   "configurar roles y permisos de cualquier área" a un Nivel es una escalada de privilegios).
4. **Lógica pura**: la resolución MUST NOT hacer I/O; recibe los grants ya cargados y decide.

**Excepción cerrada, fuera de la función.** Los puntos 1 y 3 rigen la función, y
`is_permission_granted` MUST seguir devolviendo `false` para el Admin sobre toda clave de plataforma.
Un **punto de decisión** (una ruta, o un campo de su respuesta) MAY combinar con OR la condición
"el sujeto es Admin" con **un** permiso de plataforma nombrado, y solo si se cumplen las tres
condiciones siguientes:

1. El punto figura en la lista de abajo.
2. El spec que gobierna ese punto nombra la excepción.
3. El predicado es local a ese punto y MUST NOT moverse a `is_permission_granted`, a
   `resolve_platform_permissions` ni a ninguna función compartida.

Agregar un punto nuevo MUST hacerse editando esta lista. Copiar el predicado sin editarla es un
defecto.

| Punto de decisión | Predicado | Spec que nombra la excepción |
|---|---|---|
| `POST /personal-projects` | `_can_create_personal_project`: `is_admin or crear_proyectos` | `personal-projects §crear-proyecto-nace-personal-y-esta-gateado-por-permiso` |
| Campo `usage` del detalle de conversación (`conversations.py::_can_view_usage`) | `is_admin or ver_consumo` | Ninguno más que esta lista (ver el hallazgo de arriba) |

(Previously: el requirement prohibía todo atajo por condición de administrador sin distinguir la
función de un punto de decisión. `_can_view_usage` ya existía en el código sin que ningún spec lo
nombrara.)

#### Scenario: sin fila de concesión, el permiso está denegado

- **GIVEN** un sujeto sin ninguna concesión para el permiso `compartir_conversaciones`
- **WHEN** se evalúa ese permiso
- **THEN** el resultado es `false`
- **AND** la operación correspondiente lanza `ForbiddenError`
- _Verificación pytest:_ `test_subject_without_grant_row_is_forbidden` — reescribe `test_role_none_all_actions_forbidden` (preserva la propiedad fail-closed que ese test verificaba)

#### Scenario: un permiso no implica ningún otro

- **GIVEN** un sujeto con `compartir_conversaciones` en `true` y los otros 4 permisos de plataforma sin fila
- **WHEN** se evalúan los 5 permisos
- **THEN** solo `compartir_conversaciones` retorna `true`
- **AND** los otros 4 retornan `false`
- _Verificación pytest:_ `test_named_permissions_do_not_imply_each_other`

#### Scenario: el sujeto Admin no obtiene permisos de plataforma por serlo

- **GIVEN** el sujeto Admin con los 6 permisos de administración en `true`
- **WHEN** se evalúa un permiso de plataforma de Miembro sobre ese sujeto
- **THEN** el resultado es `false` (los ejes son disjuntos, §6.5.6 resolución 2), también para `crear_proyectos` y `ver_consumo`
- _Verificación pytest:_ `test_admin_subject_does_not_hold_member_platform_permissions`

#### Scenario: el Admin tiene los 6 permisos de administración por default

- **GIVEN** una instalación recién sembrada
- **WHEN** se evalúan los 6 permisos de administración sobre el sujeto Admin
- **THEN** los 6 retornan `true`
- _Verificación pytest:_ `test_admin_subject_holds_every_admin_permission_by_default` — hereda la intención de `test_org_admin_all_actions_allowed`

#### Scenario: la resolución no hace I/O

- **GIVEN** la función de resolución de permisos
- **WHEN** se la invoca con los grants pasados como argumento y sin conexión a base
- **THEN** decide sin abrir conexión ni ejecutar ninguna query
- _Verificación pytest:_ `test_permission_resolution_is_pure_without_io`

#### Scenario: excepción enumerada — el Admin crea un proyecto personal

- **GIVEN** un sujeto `is_admin=True` sin claves de plataforma
- **WHEN** hace `POST /personal-projects` con un nombre
- **THEN** 201, aunque `is_permission_granted("crear_proyectos")` siga en `false` para él
- _Verificación pytest:_ `test_an_admin_subject_without_platform_keys_can_create_one` (`tests/integration/test_personal_projects_endpoints.py`)

#### Scenario: excepción enumerada — el Admin ve el consumo de una conversación

- **GIVEN** un sujeto Admin sin `ver_consumo` (no puede tenerlo)
- **WHEN** consulta el detalle de una conversación
- **THEN** la respuesta trae los campos de `usage`
- _Verificación pytest:_ `test_usage_fields_present_for_admin_even_without_the_permission` — test EXISTENTE (`tests/unit/test_conversations_endpoint.py:1054`), sin cambios

### Requirement: cobertura-de-la-resolucion-de-permisos

Los tests de la resolución de permisos MUST cubrir la **matriz completa** de combinaciones
`(tipo de sujeto × permiso × presencia/ausencia de concesión)`, de modo que ningún cambio futuro
en la tabla de grants o en la función de resolución pase desapercibido. Un test parametrizado con
la matriz explícita es el mecanismo recomendado. La cobertura de ramas del módulo de resolución
MUST ser del 100% y el gate MUST NOT relajarse respecto del que protegía a `rbac.py`.

**La cobertura por porcentaje MUST NOT considerarse suficiente por sí sola**: el módulo de
resolución es una frontera de seguridad, así que MUST cubrirse con mutación (regla de `CLAUDE.md`:
mutación obligatoria donde el código es un guard o una frontera de seguridad).

#### Scenario: el test parametrizado cubre los dos tipos de sujeto y los 11 permisos

- **GIVEN** los 5 permisos de plataforma y los 6 de administración
- **WHEN** se corre la suite unitaria de resolución de permisos
- **THEN** existen casos para cada permiso con concesión presente y con concesión ausente, para el tipo de sujeto que corresponde
- **AND** existen casos de cruce rechazado (permiso de administración sobre sujeto Área+Nivel y viceversa)
- _Verificación pytest:_ `test_permission_matrix_is_fully_parametrized` — reemplaza `test_parametrized_covers_all_matrix_combinations`

#### Scenario: la cobertura de ramas del módulo de resolución es del 100%

- **GIVEN** el módulo de resolución de permisos
- **WHEN** se corre la suite con `--cov` sobre ese módulo y `--cov-fail-under=100`
- **THEN** el comando retorna código 0
- _Verificación:_ gate de CI, hereda el de `cobertura-de-matriz-completa`

#### Scenario: mutar la denegación por defecto mata al menos un test

- **GIVEN** la función de resolución
- **WHEN** se muta el retorno por defecto de `false` a `true` para un permiso sin concesión
- **THEN** al menos un test falla
- _Verificación:_ ronda de mutación sobre el módulo de resolución, corrida **al final**, contra el código que se embarca

### Requirement: el-resolver-de-collection-id-no-comparte-clave-de-path-con-otra-ruta

(Agregado por `adr-040-rename-restante`.)

`_resolve_collection_id` (`api/dependencies/rbac.py:108`, renombrado desde `_resolve_project_id`
por este cambio) MUST leer el path-param de colección bajo una clave que **ningún otro grupo de
rutas** use para un recurso distinto. Concretamente: `/personal-projects/{project_id}` usa el
segmento literal `project_id`, un nombre distinto del que el resolver extrae de
`request.path_params` (`collection_id`). Es una mina latente-no-viva: no explota hoy porque las 7
rutas de `personal_projects.py` autorizan con `require_scope()`, que no invoca este resolver — pero
cualquier ruta nueva de proyecto personal que en el futuro use
`require()`/`require_org()`/`require_admin_subject()` heredaría, en silencio, una autorización de
colección sobre un id que es de otro recurso.

Renombrar solo los símbolos Python (`ProjectId`→`CollectionId`, `_resolve_project_id`→
`_resolve_collection_id`) sin tocar el segmento de path deja la mina exactamente donde estaba,
invisible bajo un nombre nuevo. Renombrar el segmento de colección a `collection_id` en las rutas
de `sources`/`documents`/`validate` Y el resolver a la vez es lo único que la desactiva: dos
nombres de path-param distintos para dos recursos distintos, así que ninguna ruta de
`/personal-projects/` puede alimentar el resolver de colección por coincidencia de nombre.

#### Scenario: el resolver de colección no encuentra un match en una ruta de proyecto personal

- **GIVEN** una request a `GET /personal-projects/{project_id}` con un `project_id` real
- **WHEN** se inspecciona qué clave de path-param leería `_resolve_collection_id`
- **THEN** la clave que el resolver busca (`collection_id`) MUST NOT existir en los path_params de
  esa ruta — el único parámetro presente es `project_id`, de otro recurso
- _Verificación pytest:_ `test_collection_id_resolver_key_does_not_collide_with_personal_project_routes`
  (`tests/unit/test_require_dependency.py:724`)

#### Scenario: una ruta futura de proyecto personal con require() no queda autorizada por colección

Control de regresión, para que el hazard no reaparezca si alguna ruta de `personal_projects.py`
migra a otra factory de autorización en el futuro.

- **GIVEN** un endpoint hipotético `GET /personal-projects/{project_id}` cableado con `require()`
  en vez de `require_scope()`
- **WHEN** se invoca con un `project_id` que NO es una colección del conjunto resuelto del sujeto
- **THEN** el resolver de colección NO extrae ningún valor de esa ruta (nombre de path-param no
  coincide), así que `require()` recibe `collection_id=None` y rechaza con `ForbiddenError`
  incondicional — nunca autoriza por accidente contra un id de proyecto personal
- _Verificación pytest:_ `test_a_hypothetical_require_gated_personal_project_route_cannot_authorize_by_name_collision`
  (`tests/unit/test_require_dependency.py:756`)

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
- _Verificación pytest (unit, mutación obligatoria de cada conjunción y del `not` de `deleted_at`):_ `test_source_content_read_requires_live_row_and_collection_in_set`

#### Scenario: la función no hace I/O

- **GIVEN** la función de lectura por id
- **WHEN** se la invoca con la fila y el perfil como argumentos, sin conexión
- **THEN** decide sin abrir conexión ni ejecutar ninguna query
- _Verificación pytest (unit):_ `test_source_content_read_decision_is_pure`
