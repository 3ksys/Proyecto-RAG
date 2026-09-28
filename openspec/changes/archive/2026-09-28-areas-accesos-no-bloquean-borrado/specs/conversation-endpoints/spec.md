# Delta for conversation-endpoints

Base: `openspec/specs/conversation-endpoints/spec.md`.

El inventario normativo de rutas `DELETE` (requirement en `:978`) nombra textualmente los motivos
de rechazo de `DELETE /areas/{area_id}`, entre ellos los dos de accesos que este cambio retira, y
dice que su radio es *un Área sin uso*. Sin actualizarla, la fila queda falsa: MUST colgado. El
inventario espejo del guard (`tests/unit/test_destructive_route_authorization.py`, el `why` de
`("DELETE", "/areas/{area_id}")`) se actualizó en el mismo commit que el backend.

- **MODIFIED** `radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva`: sólo la fila de
  `/areas` del inventario y su "Previously". Se copia entero; ningún escenario cambia.

## MODIFIED Requirements

### Requirement: radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva

**La propiedad del corpus no es qué mecanismo de autorización usa cada ruta destructiva, sino qué acota su
radio de destrucción.** Toda ruta cuyo método HTTP sea `DELETE` MUST tener su radio acotado por al menos uno
de estos dos mecanismos, y MUST declararlo explícitamente:

- **Capacidad** — la dependencia de autorización exige un `permission_key` nombrado o el sujeto Admin; o
- **Propiedad bajo RLS** — una política `FORCE ROW LEVEL SECURITY` acota toda fila alcanzable por la ruta al
  `owner_user_id` del llamante, de modo que el radio máximo es *lo propio*.

Una ruta destructiva sin **ninguno** de los dos es el ofensor que este requirement existe para impedir:
quien llegue a la ruta podría destruir CUALQUIER fila, no sólo la propia. Ese sigue siendo el peligro fijado,
textual y sin debilitar.
(Previously: *"entre todas las rutas cuyo método HTTP es `DELETE`, exactamente una MUST autorizar con
`Action.READ` … todas las otras MUST autorizar con `Action.DELETE`"*. El enum `Action` fue retirado por PR2b,
así que la regla vieja no tenía traducción literal; el conteo "exactamente una" tampoco sobrevive a las dos
rutas de `personal-projects`.)

**Destruir no es desagrupar, y la regla MUST NOT tratarlos igual.** El método `DELETE` describe la semántica
HTTP del recurso, no la del dato. Una ruta que sólo **retira una pertenencia** —dejando la fila intacta y
alcanzable por su dueño— MUST declararse como no destructiva y MUST NOT exigir una capacidad de borrado por
el solo hecho de responder a `DELETE`. `personal-projects` ya exige que al quitar una conversación de un
proyecto *"persiste en el historial general"*, y que al eliminar un proyecto *"todas sus conversaciones MUST
volver al historial general, intactas"*: un permiso destructivo sobre esas rutas contradiría esos MUST.

**Inventario normativo de las rutas de método `DELETE`.** Esta tabla es el estado declarado; una ruta nueva
MUST agregarse acá en el mismo cambio que la crea.

| Ruta | ¿Destruye filas? | Qué acota su radio |
|---|---|---|
| `DELETE /collections/{collection_id}/sources/{source_id}` | Sí — soft-delete de la fuente y sus chunks, purga de OpenSearch y del objeto raw | **Capacidad**: el permiso nombrado de borrado de fuentes (hoy, el sujeto Admin — hueco declarado en `api-endpoints/delete-source-action-delete-tier`) |
| `DELETE /conversations/{conversation_id}` | Sí — **borrado duro e irreversible** de la fila y de todos sus turnos | **Propiedad bajo RLS**: `tenant_owner_isolation_conversations` (`org_id` + `owner_user_id`). Sin capacidad **por diseño**: exigir una dejaría al dueño con una conversación imborrable. Sin colección en el path **por diseño (A3)**: exigirla dejaba al dueño de conjunto vacío con una conversación imborrable por el otro eje |
| `DELETE /personal-projects/{project_id}` | Sí, pero **sólo el agrupamiento** — nunca contenido | **Propiedad bajo RLS**: la política de `personal_projects` (`org_id` + `owner_user_id`, `FORCE`). Las conversaciones vuelven al historial general por `ON DELETE SET NULL (project_id)`, garantía de la base y no del handler |
| `DELETE /personal-projects/{project_id}/conversations/{conversation_id}` | **No** — desagrupa: nulea `conversations.project_id` | **Propiedad bajo RLS** sobre las dos tablas. Al no destruir, MUST NOT exigir una capacidad de borrado |
| `DELETE /areas/{area_id}` | Sí — el Área con sus 3 carpetas fijas, sus 3 Niveles y sus subáreas **sin usuarios**, pero **sólo si nada la usa**; y con ella la **configuración de accesos** que la nombra: toda fila de `level_area_access` cuyo sujeto es uno de sus Niveles o cuyo destino es el Área —incluidos los accesos que Niveles de **otras** Áreas tenían sobre ella— y los `platform_permission_grants` de sus Niveles | **Capacidad**: `crear_editar_eliminar_areas`, y el handler es **fail-closed**: responde 409 con el motivo (`api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso`) si hay un usuario asignado a un Nivel del Área, una subárea con usuarios, una carpeta con link de Drive, documentos (activos o borrados lógicamente), estado o historial de sincronización, o conversaciones de cualquier dueño. **Nunca cascadea** a contenido ni a usuarios. Los accesos no son un motivo de rechazo: son configuración y se borran; como nadie tiene asignado un Nivel del Área, ningún usuario pierde acceso resuelto a contenido que siga existiendo, y lo que otra Área pierde es su acceso configurado a la borrada. El radio es *un Área sin uso más la configuración de accesos que la nombra* |
| `DELETE /subareas/{subarea_id}` | Sí — sólo la fila de la sub-área | **Capacidad**: `crear_editar_subareas`. El handler pone `users.subarea_id` en NULL antes de borrar (la FK no declara `ON DELETE`), y el acceso **no está indexado por sub-área**, así que no cambia el acceso resuelto de ningún sujeto |

(Previously: la fila de `/areas` nombraba entre sus motivos de rechazo un grant con sujeto un Nivel
del Área y un grant de otra Área que la apuntaba, y afirmaba que nunca cascadeaba a acceso resuelto.
Antes de eso nombraba sólo tres ejes y no arrastraba subáreas; la de `/subareas` atribuía el NULL a
un `ON DELETE SET NULL` que la FK no tiene.)

**Qué MUST aseverar el guard** (`tests/unit/test_destructive_route_authorization.py`):

1. **Reconoce las CUATRO factories de autorización**: `require()`, `require_org()`, `require_admin_subject()`
   y **`require_scope()`**. Hoy el clasificador ignora la cuarta y reporta las rutas de `require_scope` como
   *"ninguna decisión de autorización"* — que su propio docstring llama *"un ofensor distinto y peor"*. Eso es
   **falso**: `require_scope()` autoriza, y resuelve el `AccessProfile` contra la base antes de hacerlo. El
   clasificador quedó stale desde PR3c y MUST corregirse.
2. **`None` MUST seguir significando "ninguna decisión de autorización"** y MUST seguir siendo siempre ofensa.
   Colapsarlo con "autoriza sin capacidad nombrada" haría que una ruta destructiva sin guarda se leyera como
   la excepción legítima.
3. **Toda ruta de método `DELETE` registrada en la app MUST estar en el inventario de arriba.** Una ruta no
   declarada MUST hacer fallar el guard, aunque su autorización sea correcta: el modo de falla que este punto
   cierra es que alguien agregue la quinta ruta y nadie decida nada.
4. **El mensaje de falla MUST enumerar las rutas ofensoras** (método, path y demanda leída), no un conteo.

#### Scenario: toda ruta destructiva de la app declara qué acota su radio

- **GIVEN** la app FastAPI de producción
- **WHEN** se enumera toda ruta cuyo conjunto de métodos incluye `DELETE` y se lee la demanda de
  autorización del closure de la factory que la protege
- **THEN** hay al menos cuatro rutas — el guard no puede ser trivialmente cierto sobre una sola
- **AND** cada una coincide exactamente con su fila del inventario normativo: la misma clasificación
  destruye/desagrupa y el mismo mecanismo de contención
- **AND** ninguna reporta "ninguna decisión de autorización"
- _Verificación pytest:_ `test_every_destructive_route_declares_its_containment` — **reapuntado** desde
  `test_conversation_delete_is_the_only_destructive_route_without_a_capability`

#### Scenario: el clasificador reconoce las cuatro factories, incluida require_scope

Este escenario existe porque el defecto que fija **hoy está vivo y es silencioso en la dirección peor**: el
clasificador stale marca a las tres rutas de `require_scope` como "sin ninguna decisión de autorización".

- **GIVEN** una app fixture con cuatro rutas `DELETE`, una por factory: `require("gestionar_fuentes_propias")`,
  `require_org("...")`, `require_admin_subject()` y `require_scope("crear_proyectos")`
- **WHEN** se lee la demanda de cada una
- **THEN** las dos con permiso nombrado devuelven **ese** `permission_key`, la de Admin devuelve el sentinel
  de sujeto Admin, y **ninguna** devuelve `None`
- _Verificación pytest:_ `test_the_guard_recognizes_all_four_authorization_factories`

#### Scenario: control positivo — una ruta destructiva sin ninguna decisión de autorización sigue siendo detectada

Sin este escenario, arreglar el clasificador mal —haciendo que **nada** devuelva `None`— dejaría el guard
verde por dejar de detectar a **todos**. Es exactamente el modo de falla que PR2b ya documentó al leer la
free variable equivocada.

- **GIVEN** una app fixture con una ruta `DELETE` **sin ninguna dependencia de autorización**
- **WHEN** se corre el guard contra ella
- **THEN** falla
- **AND** el mensaje enumera el método y el path de la ruta ofensora, no sólo su cantidad
- _Verificación pytest:_ `test_a_destructive_route_with_no_authorization_decision_is_an_offender`

#### Scenario: una ruta destructiva no declarada hace fallar el guard

- **GIVEN** una app fixture con una ruta `DELETE` correctamente autorizada por `require_scope()` pero
  **ausente** del inventario normativo
- **WHEN** se corre el guard
- **THEN** falla, nombrando la ruta no declarada
- _Verificación pytest:_ `test_an_undeclared_destructive_route_fails_the_guard`

#### Scenario: exigir una capacidad no es ofensa

Control positivo que se conserva: sin él, la función de ofensores podría marcar a TODA ruta destructiva y el
test contra la app real seguiría pasando por coincidencia de orden.

- **GIVEN** una app fixture con una ruta `DELETE` protegida por el sujeto Admin y otra por un permiso nombrado
- **WHEN** se corre el guard
- **THEN** no reporta ninguna ofensa
- _Verificación pytest:_ `test_a_destructive_route_demanding_a_capability_is_not_an_offender` — test
  EXISTENTE, sin cambios

#### Scenario: desagrupar una conversación de un proyecto no destruye nada

Es la distinción que el requirement introduce, y sin este escenario "no destruye" queda como afirmación de
prosa que ninguna aserción sostiene.

- **GIVEN** una conversación propia con tres turnos, agrupada en un proyecto personal propio
- **WHEN** `DELETE /personal-projects/{project_id}/conversations/{conversation_id}`
- **THEN** HTTP 204
- **AND** después de que la transacción cerró, la conversación y sus tres turnos **siguen existiendo**
- **AND** aparece en `GET /conversations`, el historial general de su dueño, con `project_id` nulo
- _Verificación pytest (integración):_ `test_detaching_a_conversation_from_a_project_destroys_nothing`

#### Scenario: eliminar un proyecto personal no destruye sus conversaciones

- **GIVEN** un proyecto personal propio con dos conversaciones agrupadas
- **WHEN** `DELETE /personal-projects/{project_id}`
- **THEN** HTTP 204 y la fila del proyecto no existe
- **AND** las dos conversaciones siguen existiendo intactas y aparecen en `GET /conversations`
- _Verificación pytest (integración):_ `test_deleting_a_personal_project_leaves_its_conversations_intact`
