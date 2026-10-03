# Delta for general-query-scope

Base: `openspec/specs/general-query-scope/spec.md`. Cambio: `consulta-multi-area-coleccion` (carril
Grande). La forma del alcance pasa de **dos** (área concreta | General) a **General | selección de
entradas** (`query-scope-selection §el-alcance-es-general-o-una-seleccion-de-entradas-por-area`).
General sigue siendo un modo propio y dinámico (P6); una fila legacy de área concreta pasa a ser una
selección de **una** entrada de área completa, con el mismo significado (P2).

- **MODIFIED** `el-scope-de-conversacion-es-un-valor-persistido`.
- **MODIFIED** `la-autorizacion-de-scope-es-explicita-y-fail-closed`: el selector pasa a
  multiselección y su cita se reapunta a `chat-query §selector-area-de-consulta-multiseleccion`.

`general-consulta-el-conjunto-derivado-de-los-grants` y
`general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error` **no cambian**: su escenario de "una
consulta a un área concreta" es hoy una selección `[Tecnología:toda]` y su propiedad se conserva.

## MODIFIED Requirements

### Requirement: el-scope-de-conversacion-es-un-valor-persistido

El scope de una conversación MUST persistirse explícitamente, no derivarse. MUST distinguir dos
formas: **General** y **selección** de una o más entradas por área
(`query-scope-selection §el-alcance-es-general-o-una-seleccion-de-entradas-por-area`), cada entrada
con su área referenciada y su tipo (área completa, o carpetas explícitas con sus sensibilidades).
MUST NOT representarse General con una fila centinela en la tabla de colecciones, con un
identificador reservado que finja ser un área, ni con una selección que enumere todas las áreas:
esa estructura mentiría sobre el modelo (misma clase de defecto que ADR-040 rechaza al descartar
`subareas`). Una entrada MUST NOT representarse por identificador de colección (D7).

Una conversación persistida antes de este cambio con scope de **área concreta** MUST leerse como una
selección de **una** entrada de **área completa** sobre esa área, y una General como General: el
significado de cada fila legacy no cambia (P2).
(Previously: dos formas, **área concreta** (con el área referenciada) y **General**; no existía la
selección de varias entradas ni la entrada de carpetas explícitas.)

#### Scenario: la conversación conserva su scope entre lecturas

- **GIVEN** una conversación creada en modo General
- **WHEN** se la vuelve a leer en otra sesión
- **THEN** su scope sigue siendo General
- **AND** la respuesta lo expone como un valor, no como una ausencia de área
- _Verificación pytest:_ comparte propiedad con `test_query_persists_the_scope_that_authorized_the_request` (`test_query_persists_turn.py`): lee el scope directo de la base por SQL — una lectura ajena al request que escribio, que es exactamente 'no derivarse'

#### Scenario: una selección conserva sus entradas entre lecturas

- **GIVEN** una conversación creada con `[Tecnología:toda, Marketing:{C}]`
- **WHEN** se la vuelve a leer en otra sesión
- **THEN** su scope es una selección de exactamente esas dos entradas, con sus tipos y sensibilidades
- _Verificación pytest (integración, Postgres real — requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_selection_keeps_its_entries_across_reads`

#### Scenario: no existe un área ficticia llamada General

- **GIVEN** una organización con conversaciones en modo General
- **WHEN** se listan las áreas de la organización
- **THEN** no aparece ninguna área cuyo nombre o identificador represente "General"
- _Verificación pytest:_ `test_general_is_not_a_row_in_areas` — **a crear**

#### Scenario: una conversación legacy de área se lee como un área completa

- **GIVEN** una conversación persistida antes de la migración con scope de área concreta `Tecnología`
- **WHEN** se aplica la migración y se la lee
- **THEN** su scope es `[Tecnología:toda]`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_legacy_area_conversation_reads_as_one_whole_area_entry`

---

### Requirement: la-autorizacion-de-scope-es-explicita-y-fail-closed

El endpoint de consulta MUST autorizar por **scope**, no por identificador de colección escalar.
`require()` MUST NOT relajarse para aceptar un scope ausente: su fail-closed incondicional
(`rbac.py:249-261`) y su guardrail `test_no_protected_endpoint_allows_optional_project_id` MUST
permanecer intactos. Los endpoints con scope de conversación MUST usar una dependencia hermana
explícita, del mismo modo que `require_org()` (`rbac.py:269`) es el precedente para los endpoints
sin colección en scope.

Un request cuyo scope no se pueda resolver MUST rechazarse. Un request cuyo scope resuelva a un
conjunto vacío MUST aceptarse y devolver 0 chunks: **scope irresoluble** y **scope vacío** son
casos distintos y MUST NOT colapsarse. Para una selección, "irresoluble" incluye toda entrada no
autorizada de la selección inicial, que rechaza la consulta entera
(`query-scope-selection §la-seleccion-inicial-se-autoriza-entera-o-se-rechaza-con-403`).

El selector "Área de consulta" del chat MUST listar la opción del modo General —rotulada `Todas`
por decisión del usuario del 2026-10-01— más las áreas de `area_access` y ninguna otra, y dentro de
cada área sólo las carpetas de su `sensitivities`
(`chat-query §selector-area-de-consulta-multiseleccion`). La propiedad tiene dos puntos de falla y
cada uno MUST tener su verificador: la construcción del mapa por área en `resolve_access` (servidor)
y el render del selector (cliente).
(Previously: el selector era de selección única y se citaba como
`chat-query §selector-area-de-consulta-single-select`; no ofrecía carpetas. Antes de eso, el
escenario del selector cerraba con una errata que declaraba el selector inexistente y diferido a
PR6a, y solo lo verificaba del lado del servidor.)

#### Scenario: el guardrail de require() sigue verde

- **GIVEN** el conjunto de endpoints protegidos tras el cambio
- **WHEN** se ejecuta `test_no_protected_endpoint_allows_optional_project_id`
- **THEN** el test pasa
- _Verificación pytest:_ `test_no_protected_endpoint_allows_optional_project_id` — test EXISTENTE, MUST NOT relajarse ni borrarse

#### Scenario: pedir un área a la que no se tiene acceso es 403, no un resultado vacío

- **GIVEN** un usuario sin ninguna sensibilidad otorgada en `Marketing`
- **WHEN** envía una consulta nueva con `[Marketing:toda]`
- **THEN** la respuesta es 403
- **AND** no se ejecuta ninguna búsqueda
- _Verificación pytest:_ `test_query_on_unauthorized_area_is_forbidden` — test EXISTENTE, **cuerpo
  modificado** (el body declara la selección)

#### Scenario: el selector de área no ofrece áreas sin ninguna carpeta habilitada

- **GIVEN** un usuario con acceso a 2 de las 9 áreas
- **WHEN** se despliega el selector "Área de consulta"
- **THEN** lista esas 2 áreas más la opción del modo General (`Todas`)
- **AND** no lista las 7 restantes
- _Verificación pytest:_ `test_an_area_without_any_granted_sensitivity_is_absent_from_the_map`
  (`tests/unit/services/test_access_resolution.py`) — el mapa disperso que viaja en `area_access`
- _Verificación vitest:_ `test_area_selector_lists_todas_plus_granted_areas_and_enabled_folders_only`
  (`AreaFolderScopeSelector.test.tsx`). No es vacuo como lo era antes: su fixture pasa un
  `area_access` de 2 áreas junto a un catálogo de organización de 9 mockeado en `useAreas`, y
  falla con una implementación que liste el catálogo en vez de `area_access` (asserta la lista
  exacta, la ausencia de `Finanzas` y que `useAreas` no se llama).

#### Scenario: el selector no ofrece carpetas que el Nivel no habilita

- **GIVEN** un usuario cuyo `area_access` trae `Tecnología` con `sensitivities: ['publico_interno']`
- **WHEN** se despliegan las carpetas de `Tecnología` en el selector
- **THEN** sólo se ofrece `Público interno`, y no `Restringido` ni `Confidencial`
- _Verificación vitest:_ `test_area_selector_offers_only_the_enabled_folders_of_each_area`
  (`AreaScopeSelector.test.tsx`) — **a crear**
