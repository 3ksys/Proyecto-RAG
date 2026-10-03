# Spec: query-scope-selection

> **Capability nueva.** Spec completo, no delta. Cambio: `consulta-multi-area-coleccion` (carril
> Grande). Decisiones finales del usuario P1–P9, Q1 y Q2 en
> `openspec/changes/archive/2026-10-02-consulta-multi-area-coleccion/exploration.md` §"Decisiones del usuario".
>
> **Trazabilidad al PRD** (`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`):
> §1 (l.48-51) "un área puntual o General"; UC-A4 (l.77-81) un área se limita a las carpetas
> habilitadas del Nivel; UC-A5 (l.83-87) General cruza todo; §5.2 (l.277) P/R/C son independientes;
> §6.5.4 (l.591-592) el selector "persiste durante la conversación". **Elegir varias áreas y elegir
> carpetas es alcance de producto NUEVO**: el PRD no lo menciona.
>
> **Contrato del cable** (fijado por `design.md` D1, D2, D10; este spec lo usa tal cual):
>
> - body de `POST /query`: `scope_kind: "general" | "selection"` y, para una selección,
>   `entries: [{area_id, sensitivities}]`, donde `sensitivities` es `null` (área completa, dinámica)
>   o una lista de los literales `"publico_interno"`, `"restringido"`, `"confidencial"` (los mismos
>   que emite `/me.area_access[].sensitivities`). `scope_kind` ausente ⇒ General. `scope_kind: "area"`
>   **deja de ser legal**;
> - respuesta: `scope_notice: {unavailable_folder_count, unavailable_area_count} | null`, no
>   persistido;
> - tope: `MAX_SCOPE_ENTRIES = 100` entradas.
>
> Los escenarios abrevian así; `P`, `R` y `C` son abreviaturas de los tres literales:
>
> | Notación | Cable |
> |---|---|
> | `General` | `scope_kind: "general"`, sin `entries` (rotulado `Todas` en la UI) |
> | `[A:toda]` | `{area_id: A, sensitivities: null}` — el área `A` completa, dinámica (P2) |
> | `[A:{R,C}]` | `{area_id: A, sensitivities: ["restringido", "confidencial"]}` |
> | `[A:toda, B:{C}]` | selección mixta de dos entradas (P8), en ese orden |
>
> **Producido al archivar `consulta-multi-area-coleccion`** (carril Grande, archivado el 2026-10-02).
> Copia literal del delta de origen `openspec/changes/archive/2026-10-02-consulta-multi-area-coleccion/specs/query-scope-selection/spec.md`:
> no se reescribio, reordeno ni tradujo nada. Evidencia completa, alcance del review y trabajo
> abierto (tarea 2.5, que bloquea el merge) en `sdd/consulta-multi-area-coleccion/archive-report` (Engram).

## Purpose

Permite acotar una consulta a **varias áreas** y, dentro de cada área, a **carpetas** (Público
interno `P`, Restringido `R`, Confidencial `C`), con la selección atada a la conversación. Separa
dos momentos de autorización: la **selección inicial** (rechazo entero ante cualquier entrada no
autorizada) y la **repregunta** (la selección persistida manda y se re-autoriza contra los grants
actuales, degradando con aviso).

Una **carpeta** es la colección que corresponde a un par `(área, sensibilidad)`; la correspondencia
es biyectiva por `collections_area_sensitivity_uq`.

## Requirements

### Requirement: el-alcance-es-general-o-una-seleccion-de-entradas-por-area

El alcance de una consulta MUST tener exactamente una de dos formas:

1. **General** (P6): modo propio y **dinámico**. Abarca todo lo que el Nivel del usuario habilita
   **en el momento de cada pregunta**, incluidas áreas asignadas después de crear la conversación.
2. **Selección**: una lista **no vacía** de entradas. Cada entrada MUST nombrar un área y MUST ser de
   uno de dos tipos:
   - **área completa** — dinámica (P2): en cada pregunta resuelve a las carpetas que el Nivel del
     usuario tiene habilitadas en esa área **en ese momento**; nunca se congela;
   - **carpetas explícitas** — un subconjunto **no vacío** y estático de
     `{publico_interno, restringido, confidencial}` de esa área (P8).

Una selección MAY combinar entradas de los dos tipos (P8). Marcar una carpeta suelta de un área
MUST incluir esa área **únicamente** en esa carpeta. Una selección que nombra a mano todas las áreas
del usuario MUST persistirse como **selección**, no como General (P6). Una entrada con todas las
carpetas que el Nivel habilita marcadas una por una MUST persistirse como **carpetas explícitas**, no
como área completa (mismo criterio que P6). El orden de las entradas MUST conservarse tal como se
envió.

Forma ilegal — MUST rechazarse con **403** en `application/problem+json`, sin invocar retrieval ni
generación y sin escribir ninguna fila, **también en una repregunta** (el parseo corre antes de saber
si el alcance se usará). Es 403 y no 422 por la regla ya vigente de `query-answering
§contrato-completo-post-query-json-schema`: un scope irresoluble es una decisión de autorización
negativa, y un 422 delataría la forma del alcance antes de autorizar:

- un `scope_kind` fuera de `{"general", "selection"}`, incluido el `"area"` anterior;
- General combinado con una o más entradas;
- una selección sin entradas;
- una entrada con `sensitivities` vacío (`[]`), o con un valor fuera de los tres literales;
- la misma área en más de una entrada (rechazo, no fusión: `A` completa más `A {C}` es ambiguo);
- más de **100** entradas (`MAX_SCOPE_ENTRIES`). El tope MUST estar verificado por un test en 100 y
  en 101.

Una sensibilidad repetida dentro de una misma entrada MUST deduplicarse: MUST NOT producir un
rechazo, una entrada duplicada persistida ni una búsqueda duplicada.

#### Scenario: una selección mixta recupera sólo de las carpetas que nombra

- **GIVEN** un usuario con `(Tecnología, P)`, `(Tecnología, R)`, `(Marketing, C)` y `(Ventas, P)`
- **AND** chunks en todas esas carpetas
- **WHEN** consulta con `[Tecnología:toda, Marketing:{C}]`
- **THEN** el resultado incluye chunks de `Tecnología/P`, `Tecnología/R` y `Marketing/C`
- **AND** no incluye ningún chunk de `Ventas`
- _Verificación pytest (integración, Postgres real — requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_mixed_selection_retrieves_only_from_the_named_folders`

#### Scenario: General combinado con entradas es una forma ilegal

- **GIVEN** un usuario con acceso a `Tecnología`
- **WHEN** envía `POST /query` declarando General **y** `[Tecnología:toda]`
- **THEN** HTTP 403 en `application/problem+json`
- **AND** ni el retrieval ni el LLM fueron invocados y no se escribió ninguna fila
- _Verificación pytest:_ `test_general_combined_with_entries_is_rejected_before_retrieval`

#### Scenario: una selección vacía y una entrada sin carpetas son ilegales

- **GIVEN** un usuario con acceso a `Tecnología`
- **WHEN** envía una selección vacía, y luego `[Tecnología:{}]`, y luego una entrada con
  `sensitivities: ["secreto"]`, y luego `scope_kind: "area"` con un `area_id`
- **THEN** las cuatro respuestas son HTTP 403, ninguna invoca retrieval ni LLM
- _Verificación pytest:_ `test_empty_selection_and_empty_folder_entry_are_rejected` y
  `test_the_legacy_area_scope_kind_is_no_longer_legal`

#### Scenario: la misma área en dos entradas es ilegal

- **GIVEN** un usuario con acceso a `Tecnología`
- **WHEN** envía `[Tecnología:toda, Tecnología:{C}]`
- **THEN** HTTP 403 y no se escribe nada
- _Verificación pytest:_ `test_the_same_area_in_two_entries_is_rejected`

#### Scenario: una sensibilidad repetida se deduplica sin rechazo

- **GIVEN** un usuario con `(Tecnología, C)`
- **WHEN** consulta con una entrada de `Tecnología` que lista `C` dos veces
- **THEN** HTTP 200, la selección persistida tiene una sola carpeta `C` en `Tecnología`
- **AND** el retrieval recibió la carpeta `Tecnología/C` una sola vez
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_repeated_sensitivity_in_a_query_is_persisted_and_retrieved_once`
  (`tests/integration/test_query_persists_turn.py`); la regla del constructor la fija el test de
  dominio `test_a_repeated_sensitivity_is_deduplicated_not_rejected`
  (`tests/unit/test_conversation_scope.py`)

#### Scenario: el tope de entradas se verifica en su límite

- **GIVEN** `MAX_SCOPE_ENTRIES = 100`
- **WHEN** se construye una selección legal de exactamente 100 entradas, y luego una de 101
- **THEN** la primera no se rechaza por tamaño y la segunda es forma ilegal (403 en el borde), sin
  invocar retrieval
- _Verificación pytest (unit, dominio):_ `test_selection_entry_cap_accepts_100_and_rejects_101`

#### Scenario: nombrar todas las áreas a mano se persiste como selección, no como General

- **GIVEN** un usuario con acceso exactamente a `Tecnología` y `Marketing`
- **WHEN** consulta con `[Tecnología:toda, Marketing:toda]` sin `conversation_id`
- **AND** después un Admin le concede acceso a `Ventas`
- **THEN** la conversación persistida es una selección de dos entradas, no General
- **AND** una repregunta no recupera chunks de `Ventas`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_all_areas_selected_by_hand_persist_as_a_selection_not_general`

#### Scenario: un área completa es dinámica y General también

- **GIVEN** una conversación con `[Tecnología:toda]` y otra en General, del mismo usuario con
  `(Tecnología, P)`
- **WHEN** un Admin le concede `(Tecnología, C)` y el usuario repregunta en las dos
- **THEN** las dos repreguntas pueden recuperar chunks `C` de `Tecnología`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_whole_area_entry_and_general_follow_the_current_grants`

---

### Requirement: la-seleccion-viaja-como-pares-area-sensibilidad-y-nunca-como-colecciones

El cliente MUST expresar una selección por **pares `(area_id, sensibilidad)`** y entradas de área
completa, **nunca** por identificador de colección (P1, D7: los collection ids no viajan al
cliente). El servidor MUST mapear cada par a su colección por la biyección
`collections_area_sensitivity_uq`.

Ninguna respuesta de la API que exponga una selección —`POST /query`, `GET /conversations`,
`GET /conversations/{id}`, `PATCH /conversations/{id}`— MUST incluir un identificador de colección.
Un identificador de colección presente en el body de `POST /query` MUST NOT tener ningún efecto
sobre la autorización, el retrieval ni el alcance persistido.

El retrieval MUST recibir el conjunto de colecciones que resulta de resolver la selección y nada
más; el mecanismo de retrieval sobre N colecciones no cambia (`semantic-retrieval`,
`hybrid-search-fusion`).

#### Scenario: ninguna respuesta que expone una selección lleva un collection id

- **GIVEN** una conversación creada con `[Tecnología:{C}, Marketing:toda]`
- **WHEN** se inspecciona el JSON de la respuesta de `POST /query`, del listado, del detalle y del
  renombrado
- **THEN** ningún valor de ninguna de las cuatro coincide con el id de una colección de la
  organización
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_no_response_that_exposes_a_selection_carries_a_collection_id`

#### Scenario: un collection id en el body no ensancha nada

- **GIVEN** un usuario con `(Tecnología, P)` y una colección `Marketing/C` que no puede leer
- **WHEN** consulta con `[Tecnología:toda]` y además el id de `Marketing/C` en el body
- **THEN** el resultado no contiene chunks de `Marketing/C` y la respuesta es la misma que sin ese campo
- _Verificación pytest:_ `test_a_collection_id_in_the_query_body_has_no_effect`

---

### Requirement: la-seleccion-inicial-se-autoriza-entera-o-se-rechaza-con-403

Una consulta **sin** `conversation_id` (la que crea la conversación) MUST autorizar **cada** entrada
contra los grants actuales del usuario antes de invocar retrieval o generación:

- una entrada de área completa está autorizada si el usuario tiene al menos una sensibilidad
  otorgada en esa área;
- una entrada de carpetas explícitas está autorizada si el usuario tiene otorgadas **todas** las
  sensibilidades que nombra en esa área.

Si **cualquier** entrada no está autorizada, la consulta entera MUST responder **403** en
`application/problem+json` (P3, mismo criterio que `authorize_admin_subject_many`,
`rbac.py:180-218`). MUST NOT intersectarse en silencio, MUST NOT invocarse retrieval ni LLM y MUST
NOT escribirse ninguna fila. El cuerpo del 403 MUST ser el genérico
(`rbac-authorization §forbidden-error-bien-definido`): MUST NOT identificar qué entrada falló. Un
área fantasma (no es fila de `areas`) y un área ajena (existe, sin grants) MUST producir respuestas
idénticas.

Un área autorizada cuyo conjunto resuelto de colecciones es vacío MUST aceptarse y aportar 0 chunks:
**no autorizada** y **vacía** MUST NOT colapsarse (`general-query-scope
§la-autorizacion-de-scope-es-explicita-y-fail-closed`).

#### Scenario: una entrada ajena entre varias legítimas rechaza la consulta entera

- **GIVEN** un usuario con `(Tecnología, P)` y sin ningún grant en `Marketing`
- **AND** un fake `LLMPort` que lanza `AssertionError` si se invoca y un spy sobre el retrieval
- **WHEN** envía `POST /query` sin `conversation_id` con `[Tecnología:toda, Marketing:toda]`
- **THEN** HTTP 403 con el cuerpo genérico
- **AND** ni el LLM ni el retrieval fueron invocados, y no hay filas nuevas en `conversations` ni en
  `conversation_messages`
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación; requiere
  Docker y `KB_REQUIRE_INTEGRATION=1`):_ `test_one_unauthorized_entry_rejects_the_whole_initial_selection`

#### Scenario: una carpeta no otorgada dentro de un área otorgada rechaza la consulta entera

- **GIVEN** un usuario con `(Tecnología, P)` y sin `(Tecnología, C)`
- **WHEN** envía `POST /query` sin `conversation_id` con `[Tecnología:{P,C}]`
- **THEN** HTTP 403 y no se invoca retrieval — nunca una respuesta que use sólo `P`
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación; requiere
  Docker y `KB_REQUIRE_INTEGRATION=1`):_ `test_an_ungranted_folder_inside_a_granted_area_rejects_the_whole_selection`

#### Scenario: control positivo — una selección enteramente autorizada responde 200

- **GIVEN** el mismo usuario con `(Tecnología, P)` y `(Marketing, C)`
- **WHEN** envía `POST /query` sin `conversation_id` con `[Tecnología:{P}, Marketing:{C}]`
- **THEN** HTTP 200 con `conversation_id` y `message_id`, y queda exactamente una conversación y un turno
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_fully_authorized_initial_selection_returns_200_and_writes_the_turn`

#### Scenario: un área fantasma y un área ajena son indistinguibles

- **GIVEN** un `area_id` que no es fila de `areas` y otro que sí es fila sin grants del usuario
- **WHEN** se envía `[X:toda]` con cada uno, sin `conversation_id`
- **THEN** las dos respuestas tienen el mismo status y el mismo cuerpo
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_phantom_and_foreign_areas_in_a_selection_are_indistinguishable`

---

### Requirement: la-seleccion-persistida-manda-en-cada-repregunta

Una consulta **con** `conversation_id` MUST usar el alcance **persistido** en la conversación (P5,
§6.5.4). El alcance que el cliente envíe en el body de una repregunta MUST ignorarse: MUST NOT
influir en la autorización, en el retrieval ni en el alcance persistido, y un alcance de **forma
legal** MUST NOT causar un rechazo aunque nombre áreas no autorizadas. Un alcance de **forma ilegal**
sigue rechazándose con 403 también en una repregunta
(`§el-alcance-es-general-o-una-seleccion-de-entradas-por-area`). El alcance persistido de una
conversación MUST NOT modificarse después de su creación por ninguna ruta: sus entradas son
inmutables.

En **cada** repregunta el alcance persistido MUST re-autorizarse contra los grants **actuales** del
usuario, y esa re-autorización MUST completarse **antes** de invocar retrieval o generación (la
guarda de costo sobrevive al cambio de orden: `query-answering
§router-composition-root-set-tenant-guc-antes-de-retrieval`).

#### Scenario: una repregunta ignora un alcance distinto enviado por el cliente

- **GIVEN** una conversación propia creada con `[Tecnología:{P}]`, y un usuario que también tiene
  `(Marketing, C)`
- **WHEN** repregunta con ese `conversation_id` y un body que declara `[Marketing:{C}]`
- **THEN** HTTP 200, el retrieval recibió sólo la carpeta `Tecnología/P`
- **AND** el alcance persistido sigue siendo `[Tecnología:{P}]`
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación; requiere
  Docker y `KB_REQUIRE_INTEGRATION=1`):_ `test_follow_up_ignores_the_client_scope_and_uses_the_persisted_one`

#### Scenario: un alcance no autorizado en el body de una repregunta no la rechaza

- **GIVEN** la misma conversación y un body de repregunta, de forma legal, que declara un área sin
  ningún grant
- **WHEN** se envía la repregunta
- **THEN** HTTP 200 contestada con `[Tecnología:{P}]` — el body no autoriza ni rechaza nada
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_an_unauthorized_scope_in_a_follow_up_body_does_not_reject_it`

#### Scenario: la re-autorización corre antes del retrieval y del LLM

- **GIVEN** una conversación con `[Tecnología:{C}]` cuyo usuario perdió `(Tecnología, C)` y no tiene
  otra carpeta de la selección
- **AND** un fake `LLMPort` que lanza `AssertionError` si se invoca y un spy sobre el retrieval
- **WHEN** repregunta
- **THEN** la respuesta es el rechazo de `revocacion-entre-turnos-degrada-y-avisa`
- **AND** ni el LLM ni el retrieval fueron invocados
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_follow_up_reauthorization_runs_before_retrieval_and_llm`

---

### Requirement: revocacion-entre-turnos-degrada-y-avisa

En una repregunta, cada parte del alcance persistido MUST clasificarse contra los grants actuales:

| Parte | No disponible si… |
|---|---|
| carpeta de una entrada de carpetas explícitas | el usuario ya no tiene esa sensibilidad en esa área (la carpeta no figura entre sus carpetas concedidas) |
| entrada de área completa | el usuario ya no tiene **ninguna** sensibilidad en esa área (el área no figura en su mapa de acceso) |

Es la misma regla que aplica `design.md` D3 sobre el `AccessProfile` del request: **ausente**
significa no disponible, y **presente sin colección clasificada** significa disponible con 0 chunks.

La reducción de las carpetas que una entrada de área completa resuelve —el área sigue con al menos
una sensibilidad— MUST NOT considerarse degradación: es el comportamiento dinámico de P2. General
MUST NOT degradar ni avisar nunca; un General con conjunto vacío conserva
`general-query-scope §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error`.

**Degradación (P4).** Si al menos una parte está disponible y al menos una no, la repregunta MUST
responderse con las partes disponibles y la respuesta MUST traer `scope_notice` con
`unavailable_folder_count` (carpetas explícitas no disponibles) y `unavailable_area_count` (áreas
completas no disponibles). Sin degradación, `scope_notice` MUST ser `null`. El aviso MUST NOT nombrar
las carpetas ni las áreas no disponibles ni incluir sus ids, y MUST NOT persistirse en el turno: el
estado vigente lo da el detalle de la conversación (`conversation-endpoints
§detalle-de-conversacion-con-turnos-acotados-por-limit`, `scope.entries[].available`).

**Rechazo (P4).** Si **ninguna** parte está disponible, la repregunta MUST rechazarse con **403** en
`application/problem+json` con un `type` **propio** de revocación de alcance, distinto del 403
genérico, para que el cliente muestre el mensaje claro de P4. MUST NOT invocarse retrieval ni LLM,
MUST NOT escribirse ningún turno y MUST NOT modificarse `updated_at` de la conversación. MUST NOT
responderse un 200 vacío con apariencia de válido. Una selección persistida sin ninguna entrada (no
debería existir) MUST tratarse igual: rechazo, nunca ensanchamiento.

Una entrada autorizada cuyo conjunto resuelto es vacío está **disponible** y aporta 0 chunks; no
cuenta para el aviso ni para el rechazo.

#### Scenario: perder una carpeta explícita degrada y avisa

- **GIVEN** una conversación con `[Tecnología:{P,C}, Marketing:toda]` y un usuario que pierde
  `(Tecnología, C)`
- **WHEN** repregunta
- **THEN** HTTP 200, el retrieval recibió `Tecnología/P` y las carpetas habilitadas de `Marketing`, y
  no `Tecnología/C`
- **AND** `scope_notice == {unavailable_folder_count: 1, unavailable_area_count: 0}`, sin ningún
  nombre ni id
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_losing_an_explicit_folder_degrades_and_warns_with_the_count`

#### Scenario: perder un área completa degrada y avisa

- **GIVEN** una conversación con `[Tecnología:toda, Marketing:{C}]` y un usuario que pierde todas las
  sensibilidades de `Tecnología`
- **WHEN** repregunta
- **THEN** HTTP 200 contestada con `Marketing/C`, y
  `scope_notice == {unavailable_folder_count: 0, unavailable_area_count: 1}`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_losing_a_whole_area_entry_degrades_and_warns_with_the_count`

#### Scenario: una reducción dentro de un área completa no avisa

- **GIVEN** una conversación con `[Tecnología:toda]` y un usuario que pierde `(Tecnología, C)` pero
  conserva `(Tecnología, P)`
- **WHEN** repregunta
- **THEN** HTTP 200 con `scope_notice: null`, y el retrieval no recibió `Tecnología/C`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_reduction_inside_a_whole_area_entry_does_not_warn`

#### Scenario: sin ninguna parte disponible la repregunta se rechaza y no escribe nada

- **GIVEN** una conversación con `[Tecnología:{C}]` y un usuario que pierde `(Tecnología, C)`
- **WHEN** repregunta
- **THEN** HTTP 403 en `application/problem+json` con el `type` propio de revocación de alcance,
  distinto del `type` del 403 genérico
- **AND** el detalle de la conversación tiene la misma cantidad de turnos y el mismo `updated_at` que
  antes
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación; requiere
  Docker y `KB_REQUIRE_INTEGRATION=1`):_ `test_no_available_part_rejects_the_follow_up_and_writes_nothing`

#### Scenario: General nunca degrada

- **GIVEN** una conversación General de un usuario que pierde todas sus sensibilidades de un área
- **WHEN** repregunta
- **THEN** HTTP 200 con `scope_notice: null`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_general_follow_up_never_carries_a_degradation_warning`

#### Scenario: una carpeta concedida sin colección clasificada cuenta como disponible

- **GIVEN** una conversación con `[Tecnología:{C}]` y un usuario que conserva `(Tecnología, C)`, pero
  sin ninguna colección clasificada en esa carpeta
- **WHEN** repregunta
- **THEN** HTTP 200 con 0 chunks y `scope_notice: null` — nunca el rechazo por revocación
- _Verificación pytest (unit, servicio):_ `test_a_granted_folder_without_a_collection_is_available_not_revoked`
