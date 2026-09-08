# Spec: general-query-scope

> **Capability nueva.** Spec completo, no delta. Trazabilidad: UC-A4, UC-A5, §1 (reglas de
> visibilidad de áreas), §5.3 (usuario sin ningún acceso), §6.5.3 (General se persiste como scope
> de la conversación).
> **Evidencia del hueco:** hoy la cadena de scope es **escalar de punta a punta**.
> `rbac.py:248-261` es fail-closed **incondicional** sin `project_id`, y su propio comentario
> (`:259-260`) dice que *"an endpoint with no project in scope belongs on `require_org()`"*.
> `retriever.py:80-83` pasa `project_id` escalar y su docstring (`:7`) declara el invariante
> "EXACTLY {org_id, project_id}".
>
> **Producido al archivar `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07).
> Copia literal del delta de origen `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/general-query-scope/spec.md`:
> no se reescribio, reordeno ni tradujo nada. Evidencia completa, alcance del review y trabajo
> abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).

## Purpose

Separa el **eje de autorización** del **eje de scope de consulta**. Hoy son el mismo objeto; el
modo General los separa: una conversación puede estar scopeada a un área concreta o a "General",
y en los dos casos el conjunto de colecciones y sensibilidades consultables se **deriva** de los
grants del usuario.

## Requirements

### Requirement: el-scope-de-conversacion-es-un-valor-persistido

El scope de una conversación MUST persistirse explícitamente, no derivarse. MUST distinguir dos
formas: **área concreta** (con el área referenciada) y **General**. MUST NOT representarse General
con una fila centinela en la tabla de colecciones ni con un identificador reservado que finja ser
un área: esa estructura mentiría sobre el modelo (misma clase de defecto que ADR-040 rechaza al
descartar `subareas`).

#### Scenario: la conversación conserva su scope entre lecturas

- **GIVEN** una conversación creada en modo General
- **WHEN** se la vuelve a leer en otra sesión
- **THEN** su scope sigue siendo General
- **AND** la respuesta lo expone como un valor, no como una ausencia de área
- _Verificación pytest:_ comparte propiedad con `test_query_persists_the_scope_that_authorized_the_request` (`test_query_persists_turn.py`): lee `scope_kind` directo de la fila por SQL — una lectura ajena al request que escribio, que es exactamente 'no derivarse'

#### Scenario: no existe un área ficticia llamada General

- **GIVEN** una organización con conversaciones en modo General
- **WHEN** se listan las áreas de la organización
- **THEN** no aparece ninguna área cuyo nombre o identificador represente "General"
- _Verificación pytest:_ `test_general_is_not_a_row_in_areas` — **a crear**

---

### Requirement: general-consulta-el-conjunto-derivado-de-los-grants

En modo General, el conjunto consultable MUST derivarse de los grants efectivos del usuario: todas
las colecciones de todas las áreas donde su sujeto tenga al menos una sensibilidad otorgada, con
el conjunto de sensibilidades **por área** que le corresponde. El scope MUST NOT ser la unión
indiscriminada de sensibilidades: si el usuario tiene `P` en un área y `C` en otra, MUST NOT
recibir `C` en la primera.

#### Scenario: General cruza áreas respetando la sensibilidad de cada una

- **GIVEN** un usuario con `(Tecnología, P)` y `(Marketing, C)` y nada más
- **AND** chunks `P` y `C` en las dos áreas
- **WHEN** consulta en modo General
- **THEN** el resultado incluye chunks `P` de `Tecnología` y `C` de `Marketing`
- **AND** NO incluye chunks `C` de `Tecnología` ni `P` de `Marketing`
- _Verificación pytest:_ `test_general_scope_applies_per_area_sensitivity` — **a crear**

#### Scenario: una consulta a un área concreta se limita a las carpetas habilitadas de esa área

- **GIVEN** el mismo usuario
- **WHEN** consulta específicamente sobre `Tecnología` (UC-A4)
- **THEN** el resultado solo contiene chunks `P` de `Tecnología`
- _Verificación pytest:_ `test_single_area_query_limited_to_enabled_folders` — **a crear**

#### Scenario: revocar el último grant de un área la saca del scope General

- **GIVEN** un usuario con acceso a dos áreas en modo General
- **WHEN** un Admin le revoca todas las sensibilidades de una de ellas
- **AND** el usuario vuelve a consultar en General
- **THEN** ningún chunk de esa área aparece en el resultado
- _Verificación pytest:_ `test_revoked_area_leaves_general_scope` — **a crear**

---

### Requirement: general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error

Un Miembro de área cuyo Nivel no tenga ninguna carpeta habilitada en ninguna área (§5.3) MUST
poder invocar General —UC-A5 lo declara siempre disponible— y MUST recibir una respuesta exitosa
con 0 chunks. MUST NOT devolver 403 ni 500. El grafo MUST computar `confidence = 0.0` y el
generador MUST declarar falta de contexto, como ya hace ante un resultado vacío.

#### Scenario: usuario sin ningún acceso consulta en General

- **GIVEN** un Miembro de área sin ninguna fila de grant de contenido
- **WHEN** envía una consulta en modo General
- **THEN** la respuesta es exitosa
- **AND** el conjunto de chunks recuperados es vacío
- **AND** el status NO es 403 ni 500
- _Verificación pytest:_ `test_general_with_empty_scope_returns_zero_chunks_not_500` — **a crear**. Es el criterio de éxito nº 5 de la propuesta.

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
casos distintos y MUST NOT colapsarse.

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
- **THEN** lista esas 2 áreas más la opción General
- **AND** no lista las 7 restantes
- _Verificación pytest:_ `test_an_area_without_any_granted_sensitivity_is_absent_from_the_map`
  (`tests/unit/services/test_access_resolution.py:569`)
- _Errata (lote 6/B3):_ acá decía `_Verificación vitest:_ 'the area selector lists only areas with
  at least one enabled folder' — **a crear**`, y esa cita era **deshonesta**: nombraba como deuda
  un test que no se puede escribir. Verificado en el árbol: el selector **"Área de consulta" no
  existe** —las tres únicas apariciones de ese nombre son comentarios que lo declaran pendiente
  (`app/(app)/chat/page.tsx:55`, `types/api.ts:50`,
  `tests/unit/lib/api/useQueryKnowledge.test.ts:397`)— y es trabajo de **PR6a**, registrado como
  tal en `tasks.md:569-571`. Además **el frontend no filtra nada**: `HomeClient.tsx:53` hace
  `.map()` sobre `claims.area_access`, que el backend ya devuelve **disperso**. Por eso el fixture
  negativo del escenario es inconstruible — un área sin ninguna carpeta habilitada sencillamente
  **no viaja en el payload**, así que el vitest sería vacuo por construcción: pasaría con la
  implementación correcta y con la incorrecta.
  El escenario **sigue siendo normativo** y no se retira; lo que cambia es **dónde** se falsea.
  El único punto donde la propiedad puede fallar es la construcción del mapa por área en
  `resolve_access` (la regla *"las áreas del mapa son las de `granted`, no las de `collections`"*,
  `access_resolution.py:159-163`), y ahí SÍ hay un test que la falsea, el citado arriba.
  El **selector** en sí queda **diferido a PR6a**, con el mismo tratamiento que `D.4` y `E.4`
  (`tasks.md:992`, `tasks.md:1032`): unidad de UI pendiente, no cerrada por este ciclo. Cuando
  exista, este escenario recupera su verificación de vitest y esta errata se reemplaza por ella.
