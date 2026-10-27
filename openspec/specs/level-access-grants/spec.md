# Spec: level-access-grants

> **Capability nueva.** Spec completo, no delta. Trazabilidad:
> `docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md` §3 (modelo de permisos,
> gating transversal), §5.2 (P/R/C independientes), §5.7 (permisos de Admin globales al rol),
> §6.3.1 (almacenamiento disperso), §6.4 y §7.2 (Admin como sujeto).
> Semilla: `docs/requirements/matriz-roles-permisos-por-area-tekiio-v1.0.0.json`.
>
> **Producido al archivar `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07).
> Copia literal del delta de origen `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/level-access-grants/spec.md`:
> no se reescribio, reordeno ni tradujo nada. Evidencia completa, alcance del review y trabajo
> abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
>
> **Ampliado por `matriz-acceso-retrieval`** (carril Chico, solo tests, archivado el 2026-10-27): ADDED
> `la-matriz-de-accesos-se-cumple-en-el-retrieval-de-punta-a-punta`, copiado literal del delta
> `openspec/changes/archive/2026-10-27-matriz-acceso-retrieval/specs/level-access-grants/spec.md`.

## Purpose

Resuelve **qué puede ver y qué puede hacer** cada sujeto. Un sujeto es una combinación
**Área + Nivel**, o el **rol Admin** (único y global). El acceso de contenido se expresa como
booleanos independientes por `(sujeto, área destino, sensibilidad)`, y las capacidades se expresan
como permisos de plataforma (Miembro) y de administración (Admin).

## Requirements

### Requirement: grants-de-contenido-dispersos-por-sujeto-area-sensibilidad

El acceso de contenido MUST modelarse como una matriz **dispersa**: MUST persistirse **solo** el
acceso otorgado, y la **ausencia de fila MUST significar "sin acceso"** (fail-closed). La clave
MUST ser `(sujeto, área destino, sensibilidad)`. El sujeto MUST poder ser una combinación
Área+Nivel **o** el rol Admin (§7.2). MUST NOT materializarse filas en `false`: la matriz provista
tiene **85 accesos sobre 729 celdas**, así que un modelo denso escribiría ~88% de filas inertes.

`P`, `R` y `C` MUST tratarse como booleanos **independientes**. La resolución MUST NOT derivar por
jerarquía ni "rellenar hacia abajo": `R` MUST NOT implicar `P`, y `C` MUST NOT implicar `R` ni `P`
(§5.2 — 25 celdas de la matriz otorgan `R`/`C` sin `P`).

#### Scenario: la ausencia de fila es "sin acceso"

- **GIVEN** un Nivel sin ninguna fila de grant para el área `Marketing`
- **WHEN** se resuelven sus accesos
- **THEN** el conjunto resuelto no contiene ninguna sensibilidad de `Marketing`
- **AND** una consulta scopeada a `Marketing` devuelve 0 chunks
- _Verificación pytest:_ `test_missing_grant_row_means_no_access`

#### Scenario: otorgar C sin P no otorga P

- **GIVEN** un Nivel con acceso `C` a su propia área y sin `P` ni `R`
- **WHEN** se resuelven sus accesos
- **THEN** el conjunto de sensibilidades para esa área es exactamente `{C}`
- **AND** una consulta sobre esa área NO devuelve chunks `P`
- _Verificación pytest:_ `test_sensitivity_grants_are_independent_not_hierarchical`

#### Scenario: revocar el último acceso borra la fila, no la deja en false

- **GIVEN** un Nivel con una única fila de grant `(Marketing, R)`
- **WHEN** un Admin destilda `R` para `Marketing`
- **THEN** no queda ninguna fila de grant para ese par
- **AND** la resolución devuelve "sin acceso" para `Marketing`
- _Verificación pytest:_ comparte propiedad con `test_put_content_access_revoking_deletes_the_row`
  (`test_roles_permissions_write_surface.py`, el endpoint borra la fila al revocar) y
  `test_missing_grant_row_means_no_access` (`test_access_resolution.py`, ausencia de fila resuelve
  sin acceso). Ningún test junta las dos puntas en una sola llamada, pero la propiedad —revocar
  borra la fila, y una fila ausente resuelve "sin acceso"— queda cubierta por composición.

#### Scenario: la semilla se toma del JSON de la matriz y solo carga los accesos otorgados

- **GIVEN** `docs/requirements/matriz-roles-permisos-por-area-tekiio-v1.0.0.json`
- **WHEN** se ejecuta la semilla de configuración inicial
- **THEN** se insertan exactamente 85 filas de grant de contenido
- **AND** ninguna fila corresponde a una celda `false` del JSON
- _Verificación pytest:_ `test_seed_loads_only_granted_cells_from_matrix_json`

#### Scenario: cada fila sembrada es la celda concreta que el documento declara

- **GIVEN** las 85 celdas concedidas del JSON de la matriz
- **WHEN** se ejecuta la semilla y se leen las filas de `subject_kind = 'level'` resueltas a
  nombre de área sujeto, número de Nivel, nombre de área destino y sensibilidad
- **THEN** el conjunto leído de la base es EXACTAMENTE el conjunto declarado por el documento
- **AND** triplas concretas verificadas contra literales fijan la lectura del documento
- _Verificación pytest:_ `test_seed_writes_the_exact_triples_the_matrix_declares`,
  `test_seed_places_concrete_matrix_triples_on_the_right_level_and_sensitivity`

> El conteo de 85 NO alcanza y esto no es exceso de celo: "85 correctas" y "85 cualesquiera" son
> indistinguibles para `count(*)`. Dos defectos reales son biyecciones que dejan el conteo intacto
> y no colisionan con ningún índice único — invertir la traducción de `"Nivel N"` a número, e
> intercambiar las abreviaturas `R` y `C`—, y los dos sobrevivían a la suite entera. El oráculo del
> escenario MUST NOT importar la traducción que la semilla usa: compartir el mapa con la función
> bajo prueba deja el intercambio invisible en las dos puntas a la vez.

---

### Requirement: el-admin-es-un-sujeto-de-la-misma-tabla-de-grants

El acceso total del Admin MUST implementarse como **filas de grant** sembradas en `true`, no como
un atajo en código (`if es_admin: ver_todo`). Los checkboxes de la pantalla de Admin MUST tener
consumidor real desde el día uno. Como Admin es un rol único y global (§3), MUST existir **un**
conjunto de accesos para todos los administradores, no uno por usuario: destildar un acceso MUST
afectar a todos los administradores a la vez.

Por default el Admin MUST tener acceso a todas las áreas en las 3 sensibilidades (§6.5.6,
resolución 1).

Como el conjunto es del rol y no de la persona, **cambiar el tipo de un usuario MUST NOT escribir
ninguna fila de grant**: un usuario promovido alcanza exactamente lo que alcanza cualquier otro
Admin, y uno al que se le quita el rol deja de alcanzarlo, sin sembrar ni borrar nada en
`level_area_access` ni en `platform_permission_grants`.
(Previously: el requirement no decía qué pasa con las filas cuando un usuario cambia de tipo; hasta
este cambio no había forma de cambiarlo.)

#### Scenario: destildar una sensibilidad al Admin cambia lo que el Admin recupera

- **GIVEN** un Admin con acceso por default a todas las áreas × `P`/`R`/`C`
- **AND** chunks `C` en el área `Tecnología`
- **WHEN** un Admin destilda `C` para `Tecnología` en la pantalla de configuración de Admin
- **AND** un administrador consulta sobre `Tecnología`
- **THEN** el conjunto de chunks devuelto NO contiene ningún chunk `C`
- _Verificación pytest:_ `test_unchecking_admin_sensitivity_changes_retrieved_chunks`. Es la prueba de que los checkboxes de Admin no son decorativos (riesgo R2).

#### Scenario: no existe un atajo que ignore los grants del Admin

- **GIVEN** un Admin al que se le borraron todas las filas de grant de contenido
- **WHEN** consulta sobre cualquier área
- **THEN** obtiene 0 chunks
- **AND** NO obtiene acceso total por su condición de administrador
- _Verificación pytest:_ `test_admin_without_grants_retrieves_nothing`
  (`tests/unit/services/test_access_resolution.py`) — verificado a nivel del resolver, cuyo
  `resolve_access` no toma `is_admin`: es la prueba de que el atajo no puede existir

#### Scenario: el cambio afecta a todos los administradores

- **GIVEN** dos usuarios administradores
- **WHEN** uno destilda un acceso de contenido del rol Admin
- **THEN** la resolución de accesos del otro administrador refleja el mismo cambio
- _Verificación pytest:_ `test_admin_grants_are_global_to_the_role`

#### Scenario: las filas de sujeto Admin llegan a la respuesta de identidad

- **GIVEN** filas de `subject_kind = 'admin'` en `level_area_access` y en
  `platform_permission_grants`
- **AND** un usuario resuelto con `is_admin` verdadero y sin Nivel asignado
- **WHEN** consulta su propia identidad
- **THEN** las áreas y sensibilidades de esas filas viajan en la respuesta, y el permiso de
  administración sembrado viaja ADEMÁS del mínimo
- **AND** un grant cuyo sujeto es un Nivel ajeno NO viaja
- _Verificación pytest:_ `test_me_response_reflects_the_admin_subject_grants`

> Este escenario existe porque la rama de sujeto Admin de las dos consultas de grants no tenía
> ninguna cobertura: borrar `OR (:is_admin AND subject_kind = 'admin')` de ambas dejaba 51 tests
> verdes. El único test de Admin que había no sembraba ninguna fila de sujeto `admin` — verificaba
> el permiso MÍNIMO, que el resolver concede como constante aunque la consulta no devuelva nada.
> La mitad negativa (el grant de Nivel ajeno que NO viaja) es lo que impide que un `OR true`
> satisfaga el escenario.

#### Scenario: un usuario promovido alcanza las áreas del Admin sin que se siembre nada

- **GIVEN** un Miembro de `Tecnología` y las filas globales de sujeto Admin de la organización
- **WHEN** se lo promueve por `PUT /users/{user_id}/admin`
- **THEN** el conteo de filas de `level_area_access` y de `platform_permission_grants` no cambió
- **AND** su identidad resuelta trae las áreas y sensibilidades de las filas de sujeto Admin, y ninguna de su Nivel anterior
- _Verificación pytest:_ `test_promoted_user_reaches_the_admin_areas_without_seeding_any_row` (integración)

---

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

---

### Requirement: seis-permisos-de-administracion-con-minimo-no-destildable

MUST existir **6** permisos de administración, exclusivos del rol Admin (§6.4):
crear/editar/eliminar áreas; vincular o cambiar carpetas de Drive; crear y editar sub-áreas;
configurar roles y permisos de cualquier área; crear/editar/desactivar usuarios; asignar
área/sub-área/nivel a cada usuario. Por default MUST venir todos activados.

**MUST existir un permiso mínimo no destildable**: el acceso a la pantalla de configuración de
permisos de Admin MUST NOT poder desactivarse, ni desde la UI ni por API. Sin esa garantía, un
Admin puede dejar el sistema sin forma de volver atrás (§5.7 + §6.4).

**Hay un segundo camino de bloqueo total, y MUST estar cerrado igual.** Desde que el rol se puede
quitar desde la UI, quitárselo al último Admin activo deja a la organización sin nadie que pueda
administrarla: el mismo bloqueo, por el eje del sujeto en vez del de la clave. La organización
MUST NOT quedar nunca con cero Admins activos por esa vía, tampoco bajo quitas concurrentes. Lo
cierra la guarda de `api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto`. El §5.7 del PRD lo
plantea para destildar permisos; este es el mismo principio aplicado al segundo camino.
(Previously: el texto cerraba con *"(§5.7 + §6.4, que lo señala como el único camino de bloqueo
total)"*; era cierto mientras el tipo de sujeto no se podía cambiar por la aplicación.)

#### Scenario: destildar un permiso de administración lo desactiva para todos los admins

- **GIVEN** los 6 permisos de administración activados
- **WHEN** un Admin destilda `crear_editar_eliminar_areas`
- **AND** otro administrador intenta crear un área
- **THEN** la operación es rechazada con 403
- _Verificación pytest:_ comparte propiedad con `test_put_admin_permissions_disables_for_every_admin`
  (`test_roles_permissions_write_surface.py`): la fila que escribe es `subject_kind = 'admin'` sin
  columna por-usuario, así que "todos los admins" es un hecho estructural de la fila.

#### Scenario: el permiso mínimo no se puede destildar por API

- **GIVEN** el permiso mínimo de acceso a la pantalla de configuración de Admin, activado
- **WHEN** se envía por API directa una actualización que lo pone en `false`
- **THEN** la respuesta es un error explícito
- **AND** el permiso sigue activado
- _Verificación pytest:_ comparte propiedad con
  `test_put_admin_permissions_rejects_an_unknown_key_impersonating_the_minimum`
  (`test_roles_permissions_write_surface.py`): envía `configurar_roles_y_permisos: false` por API
  directa y verifica 422.

#### Scenario: el permiso mínimo no se dibuja como checkbox editable

- **GIVEN** la pantalla de configuración de Admin
- **WHEN** se renderiza la lista de permisos de administración
- **THEN** el control del permiso mínimo está deshabilitado o no es un checkbox
- _Verificación vitest:_ `the minimum admin permission is not togglable` — **a crear**

#### Scenario: aun con todo lo demás destildado, se puede volver a la pantalla de configuración

- **GIVEN** un Admin con los otros 5 permisos de administración destildados
- **WHEN** navega a la configuración de permisos de Admin
- **THEN** la pantalla carga y permite volver a activar permisos
- _Verificación pytest:_ `test_admin_config_screen_reachable_with_all_other_permissions_off`

#### Scenario: quitarle el rol al último Admin activo no deja a la organización sin administración

- **GIVEN** una organización con un solo Admin activo
- **WHEN** se intenta quitarle el rol, incluso por él mismo
- **THEN** la operación se rechaza y la organización conserva su Admin activo
- _Verificación pytest:_ comparte propiedad con
  `test_put_admin_role_demoting_the_last_active_admin_returns_409_and_changes_nothing` y
  `test_put_admin_role_concurrent_cross_demotions_leave_exactly_one_active_admin` (`api-endpoints`)

### Requirement: gating-transversal-permiso-apagado-accion-ausente

Ninguna acción de un Miembro de área MUST estar disponible si su Nivel no la tiene tildada (§3,
regla transversal; glosario "Gating por permiso"). El gating MUST aplicarse en **dos** capas:

1. **UI**: con el permiso apagado, el control de la acción MUST NOT renderizarse. MUST NOT
   renderizarse deshabilitado ni oculto por CSS: la exigencia del requerimiento es *"no debe estar
   disponible en la UI"* (UC-P1, UC-R5).
2. **API**: el endpoint correspondiente MUST rechazar con 403 aunque la UI se saltee. El gating de
   UI MUST NOT ser la única defensa.

#### Scenario: permiso de crear proyectos apagado → el control no se renderiza

- **GIVEN** un usuario cuyo Nivel tiene `crear_proyectos` en `false`
- **WHEN** se renderiza la pantalla de Proyectos
- **THEN** el botón "Nuevo proyecto" NO está en el árbol renderizado
- _Verificación vitest:_ comparte propiedad con
  `does not render 'Nuevo proyecto' when crear_proyectos is off` (`projects-page.test.tsx`)

#### Scenario: permiso de crear proyectos apagado → el endpoint responde 403

- **GIVEN** el mismo usuario
- **WHEN** hace `POST` al endpoint de creación de proyectos vía API directa
- **THEN** la respuesta es 403
- **AND** no queda ningún proyecto creado
- _Verificación pytest:_ `test_create_project_forbidden_when_permission_is_off`

#### Scenario: permiso de compartir apagado → la acción no está en ninguna conversación

- **GIVEN** un usuario cuyo Nivel tiene `compartir_conversaciones` en `false`
- **AND** tres conversaciones propias
- **WHEN** se renderiza cada una
- **THEN** ninguna expone la acción de compartir (UC-R5)
- _Verificación vitest:_ `hides the share action in every conversation when the permission is off` (`test_hides_the_share_action_in_every_conversation_when_the_permission_is_off`, `ConversationListItemClient.test.tsx`)

#### Scenario: permiso de ver consumo apagado → el dato no viaja en la respuesta

- **GIVEN** un usuario cuyo Nivel tiene `ver_consumo` en `false`
- **WHEN** consulta una conversación
- **THEN** la respuesta de la API NO contiene los campos de tokens ni de costo
- _Verificación pytest:_ `test_usage_fields_absent_when_permission_is_off` — **a crear**. Ocultar el dato solo en el front dejaría la información disponible en el payload.

#### Scenario: cada uno de los 5 permisos tiene su caso negativo cubierto

- **GIVEN** la matriz de los 5 permisos de plataforma
- **WHEN** se recorre parametrizando cada permiso en `false`
- **THEN** para cada uno existe una aserción de acción ausente en UI y una de 403 en API
- _Verificación pytest:_ `test_every_platform_permission_has_a_negative_case` — **a crear** (parametrizado sobre los 5)

---

### Requirement: la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad

La respuesta de identidad (`MeResponse`) MUST ser la única fuente de permisos del frontend y MUST
llevar: el conjunto de colecciones accesibles, el conjunto de accesos por `(área, sensibilidad)`,
y los permisos de plataforma o de administración vigentes del usuario. El payload MUST tolerar del
orden de 100 áreas × 3 sensibilidades (§6.3.1: 300 booleanos, que no es un problema de escala).

**Cada elemento del conjunto de accesos por área MUST llevar `is_own_area: boolean`**, marcando la
única área (si la hay) que es el área asignada del sujeto — la de su Nivel, no una a la que llegó
por acceso cruzado. Sin este bit, ninguna pantalla puede distinguir "esta es tu área" de "tenés
acceso cruzado a esta área" (la Home nueva del Figma V2 lo necesita: una tarjeta por área con badge
"Tu área", `frontend-home`). Para el sujeto Admin, que no tiene Nivel, `is_own_area` MUST ser
`false` en todos los elementos — no existe una área "propia" del Admin. Para un sujeto Área+Nivel,
MUST ser `true` en exactamente el elemento cuya área es la de su Nivel, **incluso si ese elemento
tiene el conjunto de sensibilidades vacío** — la marca de propiedad no depende de tener acceso
otorgado a la propia área, que son ejes independientes.

#### Scenario: el área propia del sujeto lleva is_own_area, las cruzadas no

- **GIVEN** un sujeto del Nivel 1 de `Tecnología` con acceso propio a `P` y acceso cruzado otorgado a `Marketing`
- **WHEN** consulta su identidad
- **THEN** el elemento de `Tecnología` lleva `is_own_area: true`
- **AND** el elemento de `Marketing` lleva `is_own_area: false`
- _Verificación pytest:_ `test_me_response_marks_the_subjects_own_area_not_cross_area_grants`

#### Scenario: el Admin no tiene ningún área marcada como propia

- **GIVEN** un sujeto Admin con acceso a todas las áreas
- **WHEN** consulta su identidad
- **THEN** ningún elemento del conjunto de accesos lleva `is_own_area: true`
- _Verificación pytest:_ `test_me_response_admin_has_no_own_area`

El frontend MUST NOT inferir permisos de ningún otro origen (por ejemplo, de la forma de la UI o
de un rol embebido en el token).

#### Scenario: el payload de identidad refleja el grant recién otorgado

- **GIVEN** un usuario sin acceso a `Marketing`
- **WHEN** un Admin le otorga `R` en `Marketing` y el usuario recarga su identidad
- **THEN** la respuesta contiene `(Marketing, R)` en su conjunto de accesos
- **AND** NO contiene `(Marketing, P)` ni `(Marketing, C)`
- _Verificación pytest:_ `test_me_response_reflects_area_sensitivity_grants`

#### Scenario: un usuario sin ningún acceso recibe conjuntos vacíos, no un error

- **GIVEN** un Miembro de área cuyo Nivel no tiene ninguna carpeta habilitada en ninguna área (§5.3)
- **WHEN** consulta su identidad
- **THEN** la respuesta es exitosa con los conjuntos de accesos y de colecciones vacíos
- _Verificación pytest:_ `test_me_response_empty_sets_for_user_without_grants`

### Requirement: el-estado-cero-acceso-distingue-sus-tres-causas-en-los-logs

Un acceso resuelto VACIO MUST emitir una senal clasificada. Las tres causas MUST ser
distinguibles por una etiqueta estable (`zero_access_cause`), no por una subcadena de la prosa del
mensaje: un operador filtra por campo, y el texto lo reescribe cualquiera.

- `no_subject_assigned` — el usuario todavia no tiene sujeto Area+Nivel y la organizacion SI esta
  sembrada. Es el flujo NORMAL (UC-R1 asigna el sujeto despues de crear la fila) y va a ser masivo
  al principio, asi que MUST NOT ser ruidoso: MUST NOT alcanzar el logger raiz en el nivel de
  produccion.
- `org_not_seeded` — la organizacion no tiene NI UNA fila de grant de contenido. Toda la
  organizacion queda sin acceso, Admins incluidos. MUST registrarse como INCIDENTE (nivel `ERROR`
  o mayor) y MUST nombrar la accion del operador (`seed_access_matrix.py`).
- `subject_row_invisible` — no hay fila de `users` visible bajo el GUC de organizacion, o sea que
  la resolucion privilegiada vio la fila y RLS no. El perfil vacio se CONSERVA (es la direccion
  segura), pero MUST registrarse como INCIDENTE (nivel `ERROR` o mayor) con el identificador de
  usuario.

Sin esta clasificacion las tres producen el mismo observable —`area_access: []` en la respuesta de
identidad— y un incidente que deja a la organizacion entera sin acceso es indistinguible de
doscientas cuentas nuevas esperando que un Admin les asigne un Nivel.

#### Scenario: una organizacion nunca sembrada se registra como incidente

- **GIVEN** una organizacion sin ninguna fila de grant de contenido
- **WHEN** un usuario activo de esa organizacion resuelve su identidad
- **THEN** el acceso resuelto es vacio
- **AND** llega al logger raiz un registro de nivel `ERROR` o mayor con causa `org_not_seeded`,
  que nombra la organizacion y el script de semilla
- _Verificacion pytest:_ `test_zero_access_of_an_unseeded_org_is_logged_as_an_incident`

#### Scenario: el usuario sin sujeto todavia no genera ruido

- **GIVEN** una organizacion sembrada y un usuario activo sin Area+Nivel
- **WHEN** resuelve su identidad
- **THEN** el acceso resuelto es vacio
- **AND** NO llega al logger raiz ningun registro de cero-acceso en el nivel de produccion
- _Verificacion pytest:_ `test_zero_access_of_a_user_without_subject_is_not_noisy`

#### Scenario: una fila de usuario invisible bajo el GUC se registra como incidente

- **GIVEN** un identificador de usuario sin fila visible bajo el GUC de organizacion
- **WHEN** se resuelve su perfil de acceso
- **THEN** el perfil devuelto es vacio (fail-closed, se conserva)
- **AND** llega al logger raiz un registro de nivel `ERROR` o mayor con causa
  `subject_row_invisible` y el identificador de usuario
- _Verificacion pytest:_ `test_zero_access_of_an_invisible_users_row_is_logged_as_an_incident`

#### Scenario: las tres etiquetas son distintas

- **GIVEN** el catalogo de causas de cero-acceso
- **WHEN** se inspecciona
- **THEN** tiene exactamente tres etiquetas distintas
- _Verificacion pytest:_ `test_the_three_zero_access_causes_have_distinct_labels`

> Los tests de esta seccion NO PUEDEN usar `caplog` (invariante I-LOG-1): instala su propio handler
> y sortea la configuracion real del proceso, asi que sobrevive exactamente a la mutacion que mas
> importa — bajar un `ERROR` a `DEBUG` deja la aplicacion muda en produccion y el test verde.
> Verificado por mutacion: las tres mutaciones de nivel (los dos incidentes a `DEBUG`, el caso
> esperable a `WARNING`) mueren, cada una en su propio test.

---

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

---

### Requirement: la-matriz-de-accesos-se-cumple-en-el-retrieval-de-punta-a-punta

Para todo sujeto (Área+Nivel o Admin) y todo scope de consulta, el retrieval MUST devolver
**exactamente** los chunks de las carpetas `(área, sensibilidad)` que las filas de `level_area_access`
del sujeto conceden dentro de ese scope: ningún chunk de una carpeta no concedida, y ninguno concedido
omitido. La propiedad MUST cumplirse por separado en la rama semántica (pgvector), en la rama léxica
(OpenSearch) y en la salida fusionada, porque la fusión es una unión y no revela una rama vacía.

El perfil MUST resolverse por el camino de producción (`PostgresIdentityAdapter._access_profile` bajo
RLS) y el scope por `RbacService.authorize_scope`. Una selección con alguna entrada no concedida en su
totalidad MUST rechazarse entera con 403, nunca intersecarse en silencio.

#### Scenario: la matriz Área × Nivel × sensibilidad contra almacenes reales

- **GIVEN** 3 áreas × 3 sensibilidades = 9 carpetas clasificadas, un chunk por carpeta, todos con el
  mismo vector y los mismos términos léxicos, indexados en pgvector y en OpenSearch reales
- **AND** sujetos con grants no monótonos sembrados como filas reales (`R` sin `P`, `C` sin `R`, un
  Nivel sin ninguna fila, y un Admin con filas en dos de las tres áreas)
- **WHEN** cada sujeto consulta en modo General, por área completa, por carpeta y por selecciones de
  varias entradas
- **THEN** el conjunto de chunks de cada rama es exactamente el del oráculo literal del test, o la
  consulta se rechaza con 403 cuando el oráculo lo indica
- **AND** sin filtro de permisos las dos ramas devuelven los 9 chunks (la escena no es vacua)
- _Verificación pytest:_ `test_general_scope_retrieves_exactly_the_granted_folders`,
  `test_whole_area_selection_retrieves_exactly_the_granted_folders_or_403`,
  `test_single_folder_selection_retrieves_the_folder_iff_granted`,
  `test_multi_entry_selection_is_authorized_whole_or_rejected_whole`,
  `test_scene_without_a_permission_filter_both_branches_return_all_nine`

#### Scenario: revocar una fila saca la carpeta de las dos ramas en la consulta siguiente

- **GIVEN** un Nivel con acceso `(Tecnología, C)` que recupera ese chunk en las dos ramas
- **WHEN** se borra esa fila de `level_area_access`
- **THEN** la resolución siguiente ya no incluye la carpeta en ninguna rama
- **AND** seleccionar esa área o esa carpeta responde 403
- _Verificación pytest:_ `test_revoking_a_grant_row_removes_the_folder_from_both_branches`

#### Scenario: `POST /query` con los dos almacenes reales cita solo lo concedido

- **GIVEN** un Nivel con `(Tecnología, P)`, `(Tecnología, R)` y `(Marketing, P)`
- **WHEN** consulta por HTTP en modo General, con pgvector y OpenSearch reales y solo el LLM y el
  embedding como dobles
- **THEN** las `sources` de la respuesta son exactamente esas tres carpetas
- **AND** una selección del área en la que no tiene ningún acceso responde 403
- _Verificación pytest:_ `test_post_query_with_real_stores_cites_exactly_the_granted_folders`,
  `test_post_query_selection_of_an_ungranted_area_is_403`
