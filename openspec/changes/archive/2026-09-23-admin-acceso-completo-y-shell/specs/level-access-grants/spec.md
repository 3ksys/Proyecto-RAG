# Delta for level-access-grants

Base: `openspec/specs/level-access-grants/spec.md`.

- **ADDED** dos requirements: el alta de un área siembra los grants del Admin, y el completado de
  las áreas existentes.
- **MODIFIED** `cinco-permisos-de-plataforma-por-area-mas-nivel`: `gestionar_fuentes_propias` sigue
  en el catálogo como clave **reservada y sin efecto** (`design.md` D7). Se copia entero.

`el-admin-es-un-sujeto-de-la-misma-tabla-de-grants` **no se modifica**: ya manda el acceso por
default (`:98`) y que sea con filas (`:92-96`). Este cambio lo **cumple**; no cambia lo que dice.
Su cláusula *"los checkboxes de la pantalla de Admin MUST tener consumidor real"* sigue incumplida
en el frontend y queda diferida (no-goal D4 del proposal); este delta no la toca.

## ADDED Requirements

### Requirement: el-alta-de-un-area-siembra-los-grants-del-admin-en-las-tres-sensibilidades

Crear un Área MUST dejar concedido al sujeto Admin el acceso de contenido a esa área en las **3
sensibilidades** (`P`, `R`, `C`), como **filas de grant** de sujeto Admin, con la misma forma que
las siembra la carga inicial. Las filas MUST escribirse **en la misma transacción** que el área: un
alta que falla (por ejemplo, un nombre repetido) MUST NOT dejar ninguna fila de sujeto Admin
huérfana.

MUST NOT resolverse con un atajo en código (`if es_admin: ver_todo`): la resolución sigue sin tomar
`is_admin` como entrada, y el acceso sale de las filas.

**Consecuencia buscada**: el área nueva entra en el conjunto resuelto de todo administrador, y por lo
tanto en `GET /collections`, en la bitácora **y en el chat**.

El alcance sigue siendo el de las **colecciones clasificadas**: una colección con sensibilidad nula o
un proyecto personal ajeno **MUST NOT** entrar en el conjunto del Admin por este requirement.

#### Scenario: un área recién creada está en el conjunto resuelto del Admin

- **GIVEN** una organización con un administrador y sin el área `Operaciones`
- **WHEN** se crea `Operaciones` por `POST /areas`
- **THEN** existen exactamente 3 filas de sujeto Admin para `Operaciones`, una por sensibilidad
- **AND** `GET /collections` del administrador lista las 3 carpetas de `Operaciones`
- _Verificación pytest:_ `test_post_areas_seeds_the_admin_grants_in_the_three_sensitivities` — **a crear**

#### Scenario: el Admin consulta en el chat un área creada por la UI

- **GIVEN** un área creada por `POST /areas` con chunks indexados en una de sus carpetas
- **WHEN** un administrador consulta sobre esa área
- **THEN** la consulta se autoriza y recupera chunks de esa carpeta
- _Verificación pytest:_ `test_admin_can_query_an_area_created_by_post_areas` — **a crear**

#### Scenario: un alta rechazada no deja grants del Admin huérfanos

- **GIVEN** una organización que ya tiene el área `Tecnología`
- **WHEN** `POST /areas` con `{"name": "Tecnología"}` responde 409
- **THEN** el conteo de filas de sujeto Admin de la organización no cambió
- _Verificación pytest:_ `test_post_areas_duplicate_name_returns_409_without_orphan_rows` —
  **EXISTENTE, se amplía**: su conteo MUST incluir las filas de sujeto Admin

---

### Requirement: el-completado-inserta-todo-grant-del-admin-faltante-de-forma-idempotente

Toda área existente MUST quedar con los grants del Admin en las 3 sensibilidades. El completado
MUST insertar **toda fila de sujeto Admin faltante** —área × sensibilidad— en **todas** las
organizaciones, y MUST ser **idempotente**: una fila que ya existe no se duplica ni se reescribe,
y correrlo dos veces deja exactamente el mismo estado.

**Decisión del usuario, declarada acá porque tiene un costo:** el modelo no distingue una fila
*destildada* de una *nunca sembrada* —destildar es borrar la fila—, así que el completado
**re-concede** cualquier destildado previo del Admin. Se acepta porque **hoy no existe UI** para
destildar el acceso del Admin (el endpoint `PUT /admin/content-access` no tiene llamador de
producto): no hay decisión deliberada que se pise por el camino del producto.

El completado MUST NOT tocar ninguna fila de sujeto Nivel ni ningún permiso de plataforma o de
administración.

**Bajo RLS con `FORCE`, un completado corrido por un rol sin bypass y sin GUC ve cero filas y
completa cero en silencio.** Ese rol es exactamente el que corre las migraciones en dev —el master
de RDS es `rds_superuser`, no superusuario ni `BYPASSRLS`—, mientras que el superusuario de los
contenedores de test sí bypassea y esconde la falla. Por eso el completado MUST cubrir **todas** las
organizaciones con una visibilidad que **no dependa** de que el rol bypassee RLS, una pérdida de
esa visibilidad MUST terminar en **error** y nunca en "cero filas completadas con éxito", y su
verificación MUST fallar si quedan faltantes después de correrlo. El mecanismo lo fija `design.md`
D8.
(Previously, en la redacción del spec: *"MUST cubrir cada organización con su tenant nombrado"*.
Nombrar cada tenant exige enumerar `orgs`, que también tiene `FORCE` con política `id = GUC`, así que
la enumeración ya necesita un bypass; y una verificación corrida bajo el mismo GUC es ciega a la
misma falla que tiene que detectar.)

Revertir el completado MUST borrar **solo** las filas que el completado insertó, y MUST NOT borrar
una fila de sujeto Admin que existía antes.

#### Scenario: un área sin grants del Admin queda completada

- **GIVEN** dos organizaciones, cada una con un área sin ninguna fila de sujeto Admin y otra con
  solo la fila `P`
- **WHEN** corre el completado
- **THEN** las dos áreas de cada organización tienen exactamente las 3 filas de sujeto Admin
- _Verificación pytest:_ `test_admin_grants_backfill_inserts_every_missing_admin_row` — **a crear**
  (con dos organizaciones y corrido por un rol **dueño de las tablas sin superusuario ni
  `BYPASSRLS`**: una sola organización deja vivo al mutante que completa una sola, y el
  superusuario del contenedor deja vivo al mutante que pierde la visibilidad)

#### Scenario: correr el completado dos veces no cambia nada

- **GIVEN** el estado después de un completado
- **WHEN** corre otra vez
- **THEN** el conjunto de filas de `level_area_access` es idéntico, fila por fila
- _Verificación pytest:_ `test_admin_grants_backfill_is_idempotent` — **a crear**

#### Scenario: el completado no toca filas de Nivel

- **GIVEN** un área con grants de Nivel concedidos y sin grants del Admin
- **WHEN** corre el completado
- **THEN** las filas de sujeto Nivel son exactamente las de antes
- _Verificación pytest:_ `test_admin_grants_backfill_never_touches_level_rows` — **a crear**

#### Scenario: revertir borra solo lo que el completado insertó

- **GIVEN** un área con la fila Admin `P` preexistente y sin `R` ni `C`
- **WHEN** corre el completado y después se revierte
- **THEN** queda exactamente la fila `P`
- _Verificación pytest:_ `test_admin_grants_backfill_revert_removes_only_the_rows_it_inserted` — **a crear**

## MODIFIED Requirements

### Requirement: cinco-permisos-de-plataforma-por-area-mas-nivel

Por cada combinación Área+Nivel MUST configurarse **5** permisos de plataforma, independientes
entre sí y completamente editables (§6.2, contradicción 2 — el Figma muestra 4 y falta
`agregar/desactivar fuentes propias`):

| Permiso | Qué habilita |
|---|---|
| `crear_proyectos` | Crear proyectos personales (UC-P1) |
| `compartir_conversaciones` | Compartir con Área+Nivel exactos (UC-R3) |
| `gestionar_fuentes_propias` | **Reservado, sin efecto hoy.** Agregar o desactivar fuentes propias, cuando el requerimiento defina qué es una fuente propia (§5.4) |
| `marcar_no_relevante` | Marcar respuestas o fuentes como no relevantes |
| `ver_consumo` | Ver información de consumo (tokens/costo) |

**`gestionar_fuentes_propias` MUST seguir en el catálogo, y MUST NOT autorizar ninguna operación.**
La subida, el alta y la sobrescritura manual de fuentes son del **sujeto Admin**
(`api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`), y tener esta clave
**MUST NOT** habilitar a un sujeto Área+Nivel en ninguna de esas rutas. La clave se conserva porque
el requerimiento fija **5** permisos de plataforma (§3; §7, contradicción 2) y deja **sin definir**
qué es una fuente propia (§5.4): retirarla contradiría el requerimiento, rompería el contrato de
`PUT .../platform-permissions` —que exige exactamente las 5 claves— y borraría configuración que no
se puede reconstruir. Cuando §5.4 tenga respuesta, la clave MUST cablearse a su operación o
retirarse, con la definición en la mano.
(Previously: la fila decía *"Agregar o desactivar fuentes propias"* sin salvedad, y la clave
autorizaba `POST /collections/{id}/sources` y `.../sources/upload`. Ver `design.md` D7.)

> **Deuda declarada, no oculta.** El switch "Gestionar fuentes propias" de la pantalla de Área+Nivel
> sigue visible y editable, y no gobierna nada. Es el mismo estado que `marcar_no_relevante` ya
> tiene: ningún endpoint ni control lo consulta hoy. Los dos casos pesan igual contra el scenario
> *"cada uno de los 5 permisos tiene su caso negativo cubierto"* de
> `gating-transversal-permiso-apagado-accion-ausente`, cuyo verificador está **a crear**: para una clave reservada no existe una acción cuya ausencia
> afirmar, y ese test MUST declararlo en vez de fabricar un negativo vacuo.

Los permisos MUST venir con una configuración default pre-cargada y MUST ser editables para
cualquier Nivel de cualquier Área. **El default es: los 5 concedidos a TODO Nivel**, y el Admin los
quita. La matriz de Excel de Tekiio no trae este eje —tiene 27 filas × 27 columnas de
Área × Nivel × Sensibilidad y ninguna celda habla de estos 5— así que el default lo fija este
requirement y no la fuente.

**El fundamento es que ninguno de los 5 expande lo que alguien puede LEER.** La lectura la gobierna
sola la matriz de sensibilidad, así que concederlos amplio NO reabre el fail-open del
auto-aprovisionamiento que este mismo cambio cerró. Incluido `compartir_conversaciones`, que es el
que parece riesgoso: UC-R3 lo acota a coincidencia EXACTA de Área+Nivel, o sea que el receptor ya
alcanzaba ese contenido por sus propios grants.

La alternativa —sembrar en cero— deja a **todo Miembro en solo lectura**: sin crear proyectos, sin
compartir, sin gestionar sus fuentes, sin marcar no relevante y sin ver consumo. Eso contradice que
estos 5 sean los permisos *configurables*: un default que apaga todo no es una configuración, es una
capability apagada. Los 6 permisos de **administración** MUST NOT aparecer en la
pantalla de Área+Nivel (§6.4, resuelto): otorgarlos a un Nivel sería una escalada de privilegios.

#### Scenario: un Nivel recién sembrado trae los 5 permisos concedidos

- **GIVEN** una organización recién sembrada
- **WHEN** se consulta la configuración de permisos de plataforma de CUALQUIER Nivel
- **THEN** los 5 están concedidos
- _Verificación pytest:_ `test_a_freshly_seeded_level_is_granted_all_five_platform_permissions`

#### Scenario: quitar un permiso deja los otros cuatro concedidos

Este escenario es el **control positivo** del anterior y no es redundante: una siembra que concede
TODO a TODOS satisface el primero igual que una correcta, y tampoco lo distinguiría un resolvedor que
ignora las concesiones y contesta los 5 siempre. Sin este, el primero no puede fallar.

- **GIVEN** un Nivel con los 5 concedidos por default
- **WHEN** el Admin le quita `crear_proyectos`
- **THEN** ese permiso queda denegado
- **AND** los otros 4 siguen concedidos
- _Verificación pytest:_ `test_revoking_one_platform_permission_leaves_the_other_four`

#### Scenario: la configuración de un Nivel expone exactamente 5 permisos de plataforma

- **GIVEN** un Nivel cualquiera
- **WHEN** se consulta su configuración de permisos de plataforma
- **THEN** el conjunto de claves es exactamente los 5 de la tabla, incluida la reservada
- **AND** no aparece ningún permiso de administración
- _Verificación pytest:_ `test_level_exposes_exactly_five_platform_permissions`

#### Scenario: la clave reservada no habilita la superficie de fuentes

- **GIVEN** un sujeto Área+Nivel con `gestionar_fuentes_propias` concedido y la colección en su
  conjunto resuelto
- **WHEN** intenta crear o subir una fuente
- **THEN** la respuesta es 403
- _Verificación pytest:_ comparte propiedad con
  `test_a_member_is_refused_on_every_sources_and_drive_sync_route` (`api-endpoints`), que declara
  los 5 permisos concedidos justamente por esto

#### Scenario: otorgar un permiso de administración a un Nivel es rechazado

- **GIVEN** un Nivel de Miembro de área
- **WHEN** se intenta otorgarle el permiso `configurar_roles_y_permisos` vía API
- **THEN** la operación es rechazada con un error explícito
- _Verificación pytest:_ `test_admin_permission_cannot_be_granted_to_a_level`
