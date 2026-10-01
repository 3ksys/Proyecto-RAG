# Delta for general-query-scope

Base: `openspec/specs/general-query-scope/spec.md`. Cambio: `rebrand-tekiio-ui`.

El escenario "el selector de área no ofrece áreas sin ninguna carpeta habilitada" lleva una errata
que dice que el selector "Área de consulta" **no existe** y queda **diferido a PR6a**, y que *"cuando
exista, este escenario recupera su verificación de vitest y esta errata se reemplaza por ella"*.
Este cambio lo crea (`chat-query §selector-area-de-consulta-single-select`), así que el requirement
se copia entero y la errata se reemplaza. La propiedad del servidor no cambia.

- **MODIFIED** `la-autorizacion-de-scope-es-explicita-y-fail-closed`.

## MODIFIED Requirements

### Requirement: la-autorizacion-de-scope-es-explicita-y-fail-closed

El endpoint de consulta MUST autorizar por **scope**, no por identificador de colección escalar.
`require()` MUST NOT relajarse para aceptar un scope ausente: su fail-closed incondicional
(`rbac.py:249-261`) y su guardrail `test_no_protected_endpoint_allows_optional_project_id` MUST
permanecer intactos. Los endpoints con scope de conversación MUST usar una dependencia hermana
explícita, del mismo modo que `require_org()` (`rbac.py:269`) es el precedente para los endpoints
sin colección en scope.

Un request cuyo scope no se pueda resolver MUST rechazarse. Un request cuyo scope resuelva a un
conjunto vacío MUST aceptarse y devolver 0 chunks: **scope irresoluble** y **scope vacío** son
casos distintos y MUST NOT colapsarse.

El selector "Área de consulta" del chat MUST listar la opción del modo General —rotulada `Todas`
por decisión del usuario del 2026-10-01— más las áreas de `area_access` y ninguna otra (`chat-query §selector-area-de-consulta-single-select`). La propiedad tiene dos puntos
de falla y cada uno MUST tener su verificador: la construcción del mapa por área en
`resolve_access` (servidor) y el render del selector (cliente).
(Previously: el escenario del selector cerraba con una errata que declaraba el selector
inexistente y diferido a PR6a, y solo lo verificaba del lado del servidor.)

#### Scenario: el guardrail de require() sigue verde

- **GIVEN** el conjunto de endpoints protegidos tras el cambio
- **WHEN** se ejecuta `test_no_protected_endpoint_allows_optional_project_id`
- **THEN** el test pasa
- _Verificación pytest:_ `test_no_protected_endpoint_allows_optional_project_id` — test EXISTENTE, MUST NOT relajarse ni borrarse

#### Scenario: pedir un área a la que no se tiene acceso es 403, no un resultado vacío

- **GIVEN** un usuario sin ninguna sensibilidad otorgada en `Marketing`
- **WHEN** envía una consulta scopeada explícitamente a `Marketing`
- **THEN** la respuesta es 403
- **AND** no se ejecuta ninguna búsqueda
- _Verificación pytest:_ `test_query_on_unauthorized_area_is_forbidden`

#### Scenario: el selector de área no ofrece áreas sin ninguna carpeta habilitada

- **GIVEN** un usuario con acceso a 2 de las 9 áreas
- **WHEN** se despliega el selector "Área de consulta"
- **THEN** lista esas 2 áreas más la opción del modo General (`Todas`)
- **AND** no lista las 7 restantes
- _Verificación pytest:_ `test_an_area_without_any_granted_sensitivity_is_absent_from_the_map`
  (`tests/unit/services/test_access_resolution.py`) — el mapa disperso que viaja en `area_access`
- _Verificación vitest:_ `test_area_selector_lists_todas_plus_granted_areas_only`
  (`AreaScopeSelector.test.tsx`) — **a crear**. No es vacuo como lo era antes: su fixture pasa un
  `area_access` de 2 áreas junto a un catálogo de organización de 9 disponible para el test, y
  falla con una implementación que liste el catálogo en vez de `area_access`.
