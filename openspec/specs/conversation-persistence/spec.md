# Spec: conversation-persistence

> **Capacidad nueva.** No existe `openspec/specs/conversation-persistence/spec.md` antes de este cambio: todo este archivo es originalmente `## ADDED Requirements` del delta en `openspec/changes/conversation-domain-backend/specs/conversation-persistence/spec.md`.
> **Origen:** `openspec/changes/conversation-domain-backend/proposal.md` (D1, D6, D7, D8, D9, D10,
> §Data model, §Fase 0). Insumo de mapeo de código: `openspec/changes/figma-conversation-domain/exploration.md` §2, §3, §4.
> **Alcance:** backend. Ningún requirement de este archivo toca `apps/frontend`.
> **Modo testing:** Strict TDD — `cd apps/backend && uv run pytest -v`. Los tests de integración se
> auto-saltean en local salvo `KB_REQUIRE_INTEGRATION=1`; en CI el gate está ON.
>
> **Resolución del question round de la propuesta (§Proposal question round), aplicada acá:**
> - **Q2 — alcance del aislamiento: por persona Y por proyecto.** Dos proyectos ⇒ dos listas para la
>   misma persona. Fija el índice `(org_id, owner_user_id, project_id, updated_at DESC)`.
> - **Q3 — pérdida de datos en el rollback: aceptada y declarada.** `downgrade()` NO vuelca a CSV.
>   Razón: la capacidad es nueva y no hay dato previo que preservar; un volcado agregaría superficie
>   real de DDL/DML a la migración y a su test de reversibilidad por valor cero.
> - **Q4 — turnos fallidos: se persisten con `answer` NULL.** Un turno visiblemente fallido que el
>   usuario puede reintentar es mejor que perderlo en silencio, que es exactamente lo que pasa hoy.
>   Por eso la columna es nullable.
> - **Q5 — sin techo de turnos en este lote.** El detalle se acota con `limit` y un máximo duro; la
>   paginación por cursor queda diferida con esa razón registrada.
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Renombro 1**: `el-eje-de-proyecto-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene` -> `el-eje-de-coleccion-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene`. **Modifico 3**: `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion`, `el-eje-de-coleccion-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene`, `proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion`. **Agrego 2**: `indices-de-actividad-en-forma-final-por-persona-y-por-proyecto-personal`, `conversations-admite-conversacion-sin-coleccion-y-agrupador-personal-opcional`.
> El unico escenario que cae de `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion` es *"el indice de actividad existe con las columnas renombradas"*, y **no se pierde**: lo reemplaza el requirement ADDED `indices-de-actividad-en-forma-final-por-persona-y-por-proyecto-personal`, que redefine el indice sin eje de agrupamiento. Su verificador viejo (`test_conversations_activity_index_covers_org_owner_project_updated_at`) **no existe**; el vivo es `test_conversations_activity_index_covers_org_owner_updated_at`.
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/conversation-persistence/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
>
> **Modificado por `streaming-e-hilo-de-conversacion`** (carril Grande, archivado el 2026-10-10). **Modificó 3**: `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion`, `proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion`, `cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`. **Agregó 4**: `las-columnas-de-feedback-son-lo-unico-actualizable-del-turno`, `la-proyeccion-de-detalle-del-turno-incluye-el-feedback`, `la-copia-al-compartir-no-arrastra-votos`, `el-downgrade-de-la-migracion-de-feedback-pierde-los-votos-y-restaura-el-grant`.
> Delta de origen: `openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/specs/conversation-persistence/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/streaming-e-hilo-de-conversacion/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.

---

## Requirements

### Requirement: alembic-un-solo-head-verificado-por-test

Existe **cero** cobertura de head único de Alembic en el árbol (`grep` de `alembic heads`: sin
resultados). Este cambio agrega la primera migración en meses sobre una rama que va a convivir con
`dev`, que es exactamente el momento en que aparece un segundo head en silencio y el
`alembic upgrade head` de un entorno falla sin explicación.

MUST existir un test que afirme que la cadena de revisiones de Alembic tiene **exactamente un
head**, y MUST estar escrito y en verde **antes** de que la migración `f7a8b9c0d1e2` exista (Strict
TDD: el guard va antes de la deuda que previene, no después). El test MUST resolver los heads desde
la configuración real (`alembic.ini` → `script_location`), MUST NOT requerir base de datos ni
contenedor, y por lo tanto MUST vivir en la suite unitaria — un guard que se auto-saltea en local
no protege a quien está creando el segundo head en su rama. El mensaje de fallo MUST enumerar los
heads encontrados, no sólo su cantidad.

#### Scenario: la cadena de migraciones tiene exactamente un head

- **GIVEN** la configuración real de Alembic del backend
- **WHEN** se resuelven los heads de la cadena de revisiones
- **THEN** hay exactamente uno
- **AND** el test no abre ninguna conexión a PostgreSQL ni levanta contenedores
- _Verificación pytest:_ `test_alembic_has_exactly_one_head`

#### Scenario: dos heads hacen fallar el guard con los heads enumerados

- **GIVEN** una cadena de revisiones con dos heads (dos migraciones con el mismo `down_revision`)
- **WHEN** corre el guard
- **THEN** falla
- **AND** el mensaje de fallo contiene los identificadores de revisión de los dos heads
- _Verificación pytest:_ `test_alembic_single_head_guard_reports_the_offending_revisions`

---

### Requirement: conversation-id-value-object-mismo-molde-que-los-cinco-existentes

`ConversationId` MUST vivir en `domain/value_objects/ids.py` con el mismo molde que
`OrgId/CollectionId/SourceId/ChunkId/UserId`: dataclass frozen con `value: str`, guarda de no-vacío en
`__post_init__`, classmethod `generate()` basado en `uuid.uuid4()`, y `__str__` que devuelve
`value`. MUST NOT introducir una forma nueva de identificador.

#### Scenario: generate produce un UUID válido y str devuelve el valor

- **GIVEN** `ConversationId.generate()`
- **WHEN** se inspecciona su `value` y su `str(...)`
- **THEN** `value` parsea como UUID y `str(cid) == cid.value`
- _Verificación pytest:_ `test_conversation_id_generate_returns_uuid4_string`

#### Scenario: un valor vacío es rechazado en construcción

- **GIVEN** `ConversationId(value="")`
- **WHEN** se construye
- **THEN** lanza el mismo error de valor vacío que los otros identificadores del módulo
- _Verificación pytest:_ `test_conversation_id_rejects_empty_value`

---

### Requirement: entidades-conversation-frozen-y-puras

`Conversation` y `ConversationMessage` MUST ser `@dataclass(frozen=True)` en `domain/entities/`,
construidas **sólo con stdlib**, con identificadores como value objects tipados y con los campos
con default declarados AL FINAL y con su razón en el docstring (precedente `domain/entities/source.py`).
`created_at` y `updated_at` MUST existir en la entidad y MUST NOT persistirse desde el caller: las
columnas los generan (`DEFAULT now()` y el trigger de `updated_at`), igual que `Source.created_at`.
Las entidades MUST NOT importar `sqlalchemy`, `asyncpg` ni ningún módulo de
`mobeats_kb.infrastructure` (contrato de pureza de import-linter, `apps/backend/pyproject.toml:227-313`).

#### Scenario: las entidades son inmutables

- **GIVEN** una instancia de `Conversation` y una de `ConversationMessage`
- **WHEN** se intenta reasignar cualquiera de sus campos
- **THEN** lanza `dataclasses.FrozenInstanceError`
- _Verificación pytest:_ `test_conversation_entities_are_frozen`

#### Scenario: la capa de dominio sigue pura

- **GIVEN** el módulo de entidades de conversación y `domain/value_objects/ids.py`
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 (ninguno importa `sqlalchemy`, `asyncpg` ni `mobeats_kb.infrastructure`)
- _Verificación pytest:_ `test_lint_imports_conversation_domain_stays_pure`

---

### Requirement: puerto-de-conversacion-corre-dentro-de-transaccion-ajena

`ports/conversation_repository_port.py` MUST ser `abc.ABC` con métodos async y MUST importar las
entidades **sólo** bajo `TYPE_CHECKING`. El puerto **MUST NOT nombrar `AsyncConnection` ni ningún
otro símbolo de `sqlalchemy`, en ninguna forma** — tampoco bajo `TYPE_CHECKING`.

**Corrección de una premisa falsa, medida durante el apply.** Una versión previa de este requirement
exigía importar `AsyncConnection` "sólo bajo `TYPE_CHECKING`", sobre el supuesto de que un import
guardado es invisible para import-linter. **Es falso**, y probado por mutación: agregar
`from sqlalchemy.ext.asyncio import AsyncConnection` dentro del bloque `if TYPE_CHECKING:` del puerto
lleva `uv run lint-imports` de `3 kept, 0 broken` a `2 kept, 1 broken`, con el mensaje
`mobeats_kb.ports is not allowed to import sqlalchemy`.

La causa: `include_external_packages = true` (`pyproject.toml:229`) y `exclude_type_checking_imports`
no está declarado, así que toma su default `False` — import-linter analiza los imports guardados como
cualquier otro. Y el precedente nunca hizo lo contrario: `source_repository_port.py` usa
`TYPE_CHECKING` únicamente para entidades de dominio, jamás para `sqlalchemy`.

Por eso el requirement pide la **aceptación** (`lint-imports` en verde) y no un mecanismo que no
existe: el puerto no nombra tipo de conexión alguno, igual que `SourceRepositoryPort`.

El contrato de ciclo de vida MUST repetirse en el docstring de **cada** método, con el texto del
precedente `SourceRepositoryPort`: el método corre **dentro de una transacción ya abierta y con el
GUC ya seteado**, y **el caller es dueño del ciclo de vida**. En consecuencia el adaptador
`infrastructure/persistence/postgres/conversation_repository.py` MUST NOT ejecutar `commit()` ni
`rollback()`, y MUST NOT invocar `set_tenant_guc` ni ejecutar `set_config`/`SET` de ningún GUC: si
el adaptador armara el GUC, el aislamiento dejaría de ser una propiedad del composition root y
pasaría a depender de que cada adaptador se acuerde.

El adaptador MUST usar constantes `sa.text(...)` a nivel de módulo y MUST NOT agregar modelos
declarativos de SQLAlchemy — no existe ninguno en el repo y `env.py:46` mantiene
`target_metadata = None`. El INSERT de conversación MUST devolver el id con `RETURNING id::text`
(corrección RISK-001): el id canónico se lee de la fila, no se reusa el string del caller.

#### Scenario: el adaptador nunca cierra la transacción del caller

- **GIVEN** el adaptador construido sobre una conexión espiada
- **WHEN** se ejecuta cada uno de sus métodos
- **THEN** no se registra ninguna llamada a `commit` ni a `rollback`
- _Verificación pytest:_ `test_conversation_repository_never_commits_or_rollbacks`

#### Scenario: el adaptador nunca setea el GUC

- **GIVEN** el adaptador construido sobre una conexión espiada
- **WHEN** se ejecuta cada uno de sus métodos
- **THEN** ningún statement ejecutado contiene `set_config` ni `SET LOCAL` de `app.current_*`
- _Verificación pytest:_ `test_conversation_repository_does_not_set_tenant_guc`

#### Scenario: el puerto no rompe los contratos de import-linter

- **GIVEN** el puerto de conversación, que no nombra `AsyncConnection` ni ningún símbolo de
  `sqlalchemy` en ninguna forma
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 y `Contracts: 3 kept, 0 broken`
- **AND** el puerto MUST NOT contener un import de `sqlalchemy` ni siquiera dentro de
  `if TYPE_CHECKING:` — la mutación que lo agrega MUST llevar el contrato a `1 broken`
- _Verificación pytest:_ `test_lint_imports_conversation_port_types_connection_under_type_checking`
- _Nota:_ el nombre del test se conserva por trazabilidad con la versión previa de este escenario,
  pero lo que afirma es el invariante real, no el mecanismo descartado

#### Scenario: el insert devuelve el id leído de la fila

- **GIVEN** una conversación insertada por el adaptador
- **WHEN** se compara el id devuelto contra el id persistido en la tabla
- **THEN** son iguales y el valor proviene del `RETURNING id::text`, no del string recibido
- _Verificación pytest:_ `test_insert_conversation_returns_id_from_returning_clause`

#### Scenario: no se agregan modelos declarativos

- **GIVEN** el árbol después de este cambio
- **WHEN** se inspecciona `env.py`
- **THEN** `target_metadata` sigue siendo `None`
- _Verificación pytest:_ `test_alembic_env_target_metadata_stays_none`

---

### Requirement: proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion

Las lecturas del puerto MUST devolver **dataclasses frozen angostas de proyección**, nunca la
entidad. Aplicado a una conversación, la proyección de listado MUST exponer exactamente `id`,
`title`, `updated_at`, `message_count`, `project_id` —el agrupador personal, **nullable**—,
`scope_kind`, `scope_entries` —la tupla de entradas de la selección, vacía en General, cada una con
`area_id`, `area_name` y `sensitivities` (nulo = área completa), en el orden de `position`— y
`access_state`. MUST NOT exponer `owner_user_id` (el identificador de usuario de la KB; publicarlo en
un listado no tiene necesidad de producto), `org_id`, ni `question`/`answer`, ni ningún identificador
de colección. La proyección de detalle MUST exponer el turno —o su marcador oculto— y MUST NOT
exponer `owner_user_id`, `org_id` ni `source_collection_ids` tampoco.

**Una excepción declarada: `ConversationHistoryTurn`** (`list_history`, streaming-e-hilo-de-conversacion).
Es la única proyección que MUST llevar `source_collection_ids`: la procedencia de una repregunta es la
unión de sus citas y la de cada turno del historial que entró a su prompt
(`§cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`), y esa unión necesita la procedencia
de cada turno leído. Es una lectura **sólo de servidor**: alimenta el armado del prompt y la unión,
MUST NOT llegar a ninguna respuesta ni a ningún prompt, y ningún módulo de `api/` MUST nombrarla. La
excepción se fija en el test en vez de ser un agujero en la guarda: todas las demás proyecciones
siguen sin poder declarar el campo.

**Por qué el eje de alcance entra, y por qué cada `area_name` se resuelve en la LECTURA.** El
historial del sidebar y el detalle de proyecto muestran el alcance de **cada fila** (Figma
`2395:20846`, P7), y la proyección es lo único con qué construirlo. Las entradas salen de
`conversation_scope_entries` (`§la-seleccion-se-persiste-con-integridad-referencial-al-area`) y cada
`area_name` es el `name` del área referenciada, resuelto **en la misma sentencia del listado**: MUST
NOT costar una consulta por fila (T6, `design.md` D9). `access_state` sale de la misma sentencia.

**Resolver el nombre en la lectura NO es denormalizar.** Denormalizar sería *persistir* el nombre en
la fila de la conversación, y eso sí dejaría nombres rancios tras un rename. Un join se evalúa en cada
lectura: renombrar un área se ve en el fetch siguiente, sin backfill ni invalidación. La alternativa
—que el cliente resuelva el nombre contra un catálogo— **no es construible**: el único catálogo de
Áreas es `GET /areas`, que `api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas`
gatea contra `asignar_area_subarea_nivel` (permiso de Admin) con la razón escrita —*"la lista de
Áreas y Sub-áreas de una organización es su organigrama"*—, y el sidebar lo usa **todo** usuario.

**Una conversación General MUST seguir apareciendo en el listado, y esto es normativo.** No nombra
ningún área, así que una lectura que exija al menos una entrada —el equivalente del `INNER JOIN` que
se prohibió sobre el eje viejo— la **haría desaparecer del historial**: la fila no se rompe ni avisa,
simplemente no viaja. Es omisión silenciosa —la misma clase de defecto que el techo de `limit` con
filtrado en cliente— y el escenario de abajo la cierra.

**Por qué `project_id` entra y `owner_user_id` sigue afuera — el criterio es el mismo, no una
excepción.** Lo que la exclusión protege es identidad ajena y transcripción, no "campos de más". El
`project_id` de una fila del listado es **del propio solicitante**: la RLS de propietario ya garantiza
que toda fila devuelta es suya, y un proyecto personal no es compartible
(`personal-projects §el-proyecto-es-estrictamente-personal-y-no-compartible`), así que el valor no
puede referirse a nada que el llamante no posea. Ningún identificador de colección entra: la columna
`collection_id` se retiró y los ids de colección no viajan al cliente (D7).

**Sin este campo, UC-P3 no es construible, y hay un escenario de este mismo cambio que ya lo asume.**
`conversation-endpoints §radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` afirma,
en su escenario de desagrupar, que la conversación *"aparece en `GET /conversations`, el historial
general de su dueño, **con `project_id` nulo**"*. Ese `THEN` es hoy inverificable: la proyección no
transporta el campo que la aserción lee. Es la clase de defecto que este repo ya registró con el
orden `created_at DESC` —un dato que el cliente no puede reconstruir porque no viaja— y cerrarla acá
es lo que evita el MUST colgado.
(Previamente: la proyección de listado exponía exactamente ocho campos —`id`, `title`, `updated_at`,
`message_count`, `project_id`, `scope_kind`, `area_id`, `area_name`—, con un único área resuelto por
un `LEFT JOIN` normativo contra `areas`, y citaba `§las-conversaciones-declaran-su-scope-con-la-forma-atada`,
requirement que no existe en ningún spec. Antes eran cinco campos, sin eje de scope; antes cuatro,
sin agrupador; y antes la columna excluida se llamaba `owner_sub`.)

#### Scenario: la proyección de listado expone exactamente sus campos

- **GIVEN** la dataclass de proyección de listado del puerto
- **WHEN** se enumeran sus campos
- **THEN** el conjunto es exactamente
  `{id, title, updated_at, message_count, project_id, scope_kind, scope_entries, access_state}`
- **AND** no incluye `collection_id`, `area_id` ni `area_name` como campos escalares de la fila
- _Verificación pytest:_ `test_conversation_list_item_exposes_exactly_the_projection_fields` —
  **reapuntado** desde `test_conversation_list_item_exposes_exactly_the_eight_projection_fields`

#### Scenario: una conversación General aparece en el listado, sin entradas

Control de la omisión silenciosa: es el único escenario que una lectura que exija entradas **no**
puede pasar, y su modo de falla es que la fila no aparezca — no que aparezca mal.

- **GIVEN** dos conversaciones del mismo dueño, una con `[Tecnología:toda]` y otra General
- **WHEN** se lee el listado del puerto
- **THEN** vienen **las dos** filas
- **AND** la primera trae una entrada con `area_id` poblado, `sensitivities` nulo y el `area_name`
  real del área
- **AND** la General trae `scope_kind == 'general'` y ninguna entrada
- _Verificación pytest (integración, Postgres real — requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_list_projection_keeps_general_conversations_with_no_entries` — **reapuntado** desde
  `test_list_projection_keeps_general_conversations_with_a_null_area_name`

#### Scenario: renombrar un área se ve en la lectura siguiente, sin backfill

Control positivo de que el nombre se resuelve en la lectura y no está persistido: una implementación
que copie el nombre al crear la conversación pasa el escenario de arriba idéntico.

- **GIVEN** una conversación con `[Tecnología:toda, Marketing:{C}]`
- **WHEN** se renombra `Tecnología` a `Tecnología y Datos` y se vuelve a leer el listado
- **THEN** la primera entrada trae `area_name == 'Tecnología y Datos'` y la segunda sigue con `Marketing`
- **AND** no se ejecutó ninguna escritura sobre `conversations` ni sobre sus entradas
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_list_projection_area_name_follows_the_area_rename_without_backfill`

#### Scenario: el listado resuelve nombres y estado sin una consulta por fila

- **GIVEN** veinte conversaciones del mismo dueño con selecciones de hasta tres entradas
- **WHEN** se lee el listado del puerto con un registrador de sentencias
- **THEN** se ejecuta una sola sentencia de listado, sin importar la cantidad de filas ni de entradas
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_list_projection_resolves_entry_names_and_access_state_in_one_statement`

#### Scenario: project_id es nullable y refleja la fila, no un default

Control positivo del anterior: un campo declarado pero siempre nulo —o siempre poblado— pasa la
enumeración de campos exactamente igual que la implementación correcta.

- **GIVEN** una conversación agrupada en un proyecto personal y otra sin agrupar, ambas del mismo dueño
- **WHEN** se leen las dos proyecciones de listado
- **THEN** la agrupada trae el `project_id` de su proyecto y la otra lo trae en `None`
- _Verificación pytest:_ `test_list_projection_project_id_is_null_when_ungrouped_and_set_when_grouped`

#### Scenario: ninguna proyección expone owner_user_id ni org_id

- **GIVEN** todas las dataclasses de proyección del puerto de conversación
- **WHEN** se enumeran sus campos
- **THEN** ninguna declara `owner_user_id` ni `org_id`, y ninguna salvo `ConversationHistoryTurn` declara `source_collection_ids`
- **AND** ningún archivo de `mobeats_kb/api/` nombra `ConversationHistoryTurn`
- _Verificación pytest:_ `test_conversation_projections_never_expose_owner_user_id_or_org_id`

#### Scenario: las proyecciones son inmutables

- **GIVEN** una instancia de cada dataclass de proyección
- **WHEN** se intenta reasignar un campo
- **THEN** lanza `dataclasses.FrozenInstanceError`
- _Verificación pytest:_ `test_conversation_projections_are_frozen`

### Requirement: dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion

La migración de S1 MUST renombrar `conversations.owner_sub` a `owner_user_id` y las dos políticas
MUST comparar contra `app.current_user_id` en vez de `app.current_user_sub`, con el mismo `NULLIF`.
`conversation_messages` MUST llevar `owner_user_id text NOT NULL` desnormalizado.
`conversations` MUST llevar `CHECK (owner_user_id <> '')`.

La cláusula del índice se retira de este requirement y pasa a
`indices-de-actividad-en-forma-final-por-persona-y-por-proyecto-personal`, porque la clave del
índice dejó de ser una consecuencia de esta migración: la fija el modelo de historial del MVP1.

El privilegio de `mobeats_app` sobre `conversations` MUST ser `SELECT`, `INSERT`, `UPDATE` y `DELETE`
de tabla. Sobre `conversation_messages` MUST ser `SELECT`, `INSERT` y `DELETE` de tabla, **sin**
`UPDATE` de tabla, más `UPDATE` **sólo** sobre las columnas `feedback_value`, `feedback_comment` y
`feedback_updated_at` (`§las-columnas-de-feedback-son-lo-unico-actualizable-del-turno`).

(Previously, `streaming-e-hilo-de-conversacion`: `mobeats_app` tenía `UPDATE` de tabla sobre las dos
tablas, y el escenario del grant exigía los cuatro privilegios en las dos.)
(Previously: el requirement cerraba exigiendo el índice
`(org_id, owner_user_id, project_id, updated_at DESC)`. Esa tupla es falsa desde la migración
`a4b5c6d7e8f9`.)

#### Scenario: RLS habilitada y forzada en las dos tablas

- **GIVEN** un PostgreSQL con la migración de S1 aplicada
- **WHEN** se consulta `pg_class` por `conversations` y `conversation_messages`
- **THEN** las dos tienen `relrowsecurity` y `relforcerowsecurity` en `true`
- _Verificación pytest:_ `test_rls_enabled_and_forced_on_conversation_tables` — test EXISTENTE, sin cambios

#### Scenario: las dos políticas nombran los dos GUC con NULLIF, con el nombre renombrado

- **GIVEN** las definiciones de política en `pg_policies` para las dos tablas
- **WHEN** se inspecciona `qual` y `with_check`
- **THEN** las cuatro expresiones referencian `app.current_org_id` y `app.current_user_id`
  (no `app.current_user_sub`), cada una envuelta en `NULLIF(..., '')`
- _Verificación pytest:_ `test_conversation_policies_reference_both_gucs_with_nullif` — test EXISTENTE, sin cambios

#### Scenario: la política de la tabla hija incluye el término owner_user_id

- **GIVEN** la política de `conversation_messages` en `pg_policies`
- **WHEN** se inspeccionan `qual` y `with_check`
- **THEN** las dos contienen el término sobre `owner_user_id`
- _Verificación pytest:_ `test_conversation_messages_policy_includes_owner_user_id_term` — test EXISTENTE, sin cambios

#### Scenario: el grant de las dos tablas, con UPDATE acotado a columnas en la hija

- **GIVEN** las migraciones aplicadas hasta head
- **WHEN** se consulta `has_table_privilege('mobeats_app', <tabla>, <privilegio>)` para `SELECT`,
  `INSERT`, `UPDATE`, `DELETE`, y `has_column_privilege('mobeats_app', 'conversation_messages', <columna>, 'UPDATE')`
- **THEN** los cuatro son `true` en `conversations`
- **AND** en `conversation_messages` `SELECT`, `INSERT` y `DELETE` son `true` y `UPDATE` de tabla es `false`
- **AND** `UPDATE` de columna es `true` exactamente para `feedback_value`, `feedback_comment` y `feedback_updated_at`, y `false` para `answer`, `question`, `sources`, `source_collection_ids`, `turn_index` y `owner_user_id`
- _Verificación pytest (integración):_ `test_conversation_select_insert_update_are_granted` — test EXISTENTE, **cuerpo modificado** (el `UPDATE` de la hija pasa a ser por columna)

### Requirement: migracion-a8b9c0d1e2f3-amplia-el-grant-en-un-privilegio-sin-politica-nueva

La migración `a8b9c0d1e2f3` (`down_revision = "f7a8b9c0d1e2"`) MUST contener **sólo**
`GRANT DELETE ON conversations TO mobeats_app` y
`GRANT DELETE ON conversation_messages TO mobeats_app`. MUST NOT crear ni alterar ninguna política,
MUST NOT alterar ninguna FK, y MUST NOT agregar ningún índice ni ninguna columna.

**Sin política nueva, y es una decisión, no un olvido.** Las políticas vigentes
`tenant_owner_isolation_conversations` y `tenant_owner_isolation_conversation_messages` son
`FOR ALL`, así que su `USING` de dos ejes **ya acota el DELETE**; `WITH CHECK` **nunca** se consulta
para un `DELETE`. Una segunda política PERMISSIVE `FOR DELETE` se OR-earía con la primera: redundante
en el mejor caso, y una **ampliación** silenciosa en el momento en que las dos expresiones divergen.

`alembic heads` MUST seguir devolviendo exactamente un head.

**Reversibilidad: la DDL es simétrica, los datos NO.** `downgrade()` MUST hacer `REVOKE DELETE` en las
dos tablas, hija antes que padre, por simetría con `f7a8b9c0d1e2`. Las filas ya borradas **no
vuelven**: por W3, `pg_dump` sobre estas tablas necesita un rol `BYPASSRLS` y `--enable-row-security`,
no disponibles en el deployment gestionado. **El enunciado honesto es que no hay camino de
restauración para una conversación borrada**, y este requirement MUST NOT insinuar lo contrario.

**Orden de rollback: primero revertir el código, después `alembic downgrade f7a8b9c0d1e2`.** Es el
inverso del contrato de `f7a8b9c0d1e2`, y a propósito: revocar `DELETE` con la ruta todavía desplegada
convierte cada borrado en un `permission denied` que sale como 500. No hay feature flag — **el
privilegio ES el flag**.

#### Scenario: el privilegio DELETE queda concedido en las dos tablas

- **GIVEN** un PostgreSQL con `alembic upgrade head` aplicado
- **WHEN** se consulta `has_table_privilege('mobeats_app', <tabla>, 'DELETE')` en las dos tablas
- **THEN** las dos devuelven `true`
- _Verificación pytest:_ `test_conversation_delete_privilege_is_granted_on_both_tables`

#### Scenario: la migración no agrega ni cambia ninguna política

- **GIVEN** `pg_policies` antes y después de aplicar `a8b9c0d1e2f3`
- **WHEN** se comparan las políticas de las dos tablas
- **THEN** sigue habiendo exactamente **una** política por tabla, con `cmd = ALL`
- **AND** `qual` y `with_check` de las dos son byte-idénticos a los de `f7a8b9c0d1e2`
- _Verificación pytest:_ `test_hard_delete_migration_adds_no_policy_and_leaves_qual_unchanged`

#### Scenario: la migración es reversible y el downgrade revoca sólo DELETE

- **GIVEN** un PostgreSQL en `head`
- **WHEN** `alembic downgrade f7a8b9c0d1e2` y después `alembic upgrade head`
- **THEN** tras el downgrade, `DELETE` es `false` en las dos tablas y `SELECT`, `INSERT` y `UPDATE`
  siguen en `true`
- **AND** tras el upgrade, los cuatro vuelven a `true`
- **AND** ninguna política, FK, índice ni columna cambió en el ciclo
- _Verificación pytest:_ `test_hard_delete_migration_is_reversible_and_downgrade_revokes_only_delete`

#### Scenario: la cadena de Alembic sigue con un solo head

- **GIVEN** la configuración real de Alembic con `a8b9c0d1e2f3` en el árbol
- **WHEN** se resuelven los heads
- **THEN** hay exactamente uno
- _Verificación pytest (existente, sin renombrar):_ `test_alembic_has_exactly_one_head`

---

### Requirement: borrado-acotado-por-rls-en-los-dos-ejes-verificado-por-comportamiento

Con `DELETE` concedido, el aislamiento del **borrado** MUST verificarse **por comportamiento** contra
un PostgreSQL real —los mismos precedentes que
`aislamiento-por-organizacion-y-por-persona-verificado-por-comportamiento`—, no inspeccionando el
texto de la política. Los **dos** ejes MUST tener su negativo, y MUST existir un **control positivo**
para que "cero filas" no pueda pasar en vacío:

1. Con los GUC de **otra organización**, un `DELETE` sobre la conversación y sus turnos afecta **0
   filas** y las filas siguen existiendo.
2. Con los GUC de **otro dueño de la misma organización**, ídem — el caso "adivinar el id".
3. **Control positivo**: con los GUC propios, el mismo `DELETE` afecta exactamente las filas
   esperadas.

**El guard de privilegio vigente se INVIERTE, nunca se borra.**
`test_conversation_delete_is_denied_by_grants` afirma hoy un fallo de **privilegio**
(`permission denied`); después de este cambio MUST afirmar un resultado de **política** (statement
aceptado, **0 filas**). Se re-pinnea como `test_conversation_delete_is_granted_and_filtered_by_rls`.
Borrar el guard sin delta dejaría al corpus afirmando lo contrario del código.

#### Scenario: borrado de otra organización afecta 0 filas

- **GIVEN** conversaciones y turnos de `org-A` persistidos
- **AND** una conexión de rol `mobeats_app` con los GUC de `org-B` y un dueño de `org-B`
- **WHEN** se intenta `DELETE` una conversación de `org-A` por su id exacto
- **THEN** cero filas son afectadas
- **AND** la fila de `org-A` sigue existiendo
- _Verificación pytest:_ `test_owner_a_cannot_delete_owner_b_conversation_or_messages_same_org`

#### Scenario: borrado en misma org pero otro dueño afecta 0 filas

- **GIVEN** una conversación del dueño B con un turno, en la misma organización que A
- **AND** los GUC seteados con `app.current_org_id` de la organización compartida y
  `app.current_user_id` del dueño A
- **WHEN** A hace `DELETE` sobre la conversación de B por su id exacto (caso "adivinar el id")
- **THEN** ambas consultas devuelven cero filas afectadas
- **AND** la conversación y el turno de B siguen existiendo
- **AND** **explicit ROLLBACK** cierra la transacción
- _Verificación pytest:_ `test_conversation_delete_is_granted_and_filtered_by_rls`

#### Scenario: borrado con GUC propio afecta exactamente lo esperado

- **GIVEN** una conversación propia con dos turnos
- **WHEN** se ejecuta `DELETE` con los GUC propios
- **THEN** el delete de turnos afecta **exactamente 2 filas**
- **AND** el delete de conversación afecta **exactamente 1 fila**
- _Verificación pytest:_ `test_own_delete_removes_exactly_the_owned_rows`

---

### Requirement: el-eje-de-coleccion-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene

`conversation_messages` MUST NOT tener columna `collection_id` **ni** columna `project_id`. El
aislamiento por colección no es un problema que RLS deba resolver: el eje de colección no es un
atributo de **propiedad** de la fila hija. Una conversación puede abarcar varias carpetas —una
selección de N entradas, o General—, así que no hay proyección de (`org_id`, `owner_user_id`,
`collection_id`) en la tabla hija. Un `DELETE` de turnos por sólo `conversation_id` nunca puede
aplicar el filtro de colección.

**`source_collection_ids` NO es ese eje.** El turno persiste las colecciones de sus citas
(`§cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`), pero es un dato de **lectura**
—decide qué ve cada lector— y no de propiedad ni de borrado: MUST NOT figurar en el predicado de la
compuerta, del `DELETE` de turnos ni del `DELETE` del padre, ni en ninguna política RLS de
`conversation_messages`. Ocultar turnos por RLS rompería el borrado (el `DELETE` de turnos no vería
los ocultos y el del padre fallaría con 23503) y la copia al compartir (`design.md` D8).

**El eje de colección NO se cierra en el borrado — ni en la política ni en la compuerta (PR3c).** Lo
que el borrado cierra es la identidad (`id`) bajo los dos ejes de la política
(`org_id`, `owner_user_id`), y **las dos mitades del borrado MUST llevar el mismo predicado de
identidad**. Esa simetría es la propiedad que impide la pérdida de datos, y es más fuerte que el eje
que reemplaza: el bug original nunca fue la ausencia del eje en la hija, fue el **desajuste** entre una
compuerta que lo llevaba y una hija que no puede llevarlo. Con un `collection_id` errado, los turnos se
destruían, el padre no matcheaba, la destrucción se commiteaba y la respuesta era 404. Sin el eje en
ninguna de las dos mitades el desajuste desaparece: la compuerta matchea, los dos `DELETE` corren sobre
la misma fila y el 204 es veraz. Retirarlo de una sola mitad —o devolverlo a la compuerta sin poder
devolverlo a la hija— reintroduce el bug; ver
`conversation-endpoints/compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo`.

La prohibición MUST cubrir los **dos** nombres. Desde `a4b5c6d7e8f9` la palabra `project_id`
designa el agrupador **personal** —un eje distinto, opcional y no compartible— así que una guarda
que sólo nombre uno de los dos deja al otro libre de aparecer sin que nada lo diga.
(Previously: decía que *"esa conversación pertenece a a lo sumo UNA colección"*, falso desde la
selección de varias entradas, y no distinguía la procedencia por turno, que no existía. Antes: el
requirement hablaba del "eje de proyecto" cuando ese nombre designaba el agrupador de contenido, y su
escenario prohibía únicamente la columna `project_id`; y por **PR3c** decía "El eje de colección se
cierra en la compuerta del borrado, no en la política".)

#### Scenario: un turno sin eje de colección es imposible por la FK compuesta

- **GIVEN** la definición de FK en `conversation_messages`
- **WHEN** se inspeccionan sus columnas
- **THEN** son exactamente `(conversation_id, org_id, owner_user_id)` — **no incluye `collection_id` ni `project_id`**
- _Verificación pytest:_ `test_conversation_messages_still_has_no_project_id_column` — test EXISTENTE, **modificado**: ahora asevera la ausencia de los dos nombres

#### Scenario: borrado de turnos por conversation_id errada no es acotado por RLS

- **GIVEN** dos conversaciones del mismo dueño, cada una con un turno
- **AND** una conexión intentando borrar por `conversation_id` solo
- **WHEN** se ejecuta un `DELETE FROM conversation_messages WHERE conversation_id = :id` con un id
  que no es el de la conversación pretendida
- **THEN** afecta los turnos del id nombrado, sea cual sea su alcance, si no hay una compuerta
- **AND** un **ROLLBACK explícito** cierra la transacción
- **Precisión:** es una caracterización de la arquitectura, no un caso que se manifieste en vivo.
  Persiste como MUST porque la ausencia del eje en la hija es deliberada.
- **Reencuadre (PR3c), no retiro:** el escenario NO se borra —borrarlo sería perder la propiedad que
  verifica— pero lo que se concluye de él cambia. Sigue siendo cierto que la hija no puede acotarse por
  colección; lo que ya no se sigue es que la compuerta deba llevar el eje. La conclusión correcta es la
  simétrica: **si la hija no puede llevarlo, la compuerta tampoco debe llevarlo.**
- _Verificación pytest:_ `test_child_delete_by_conversation_id_is_not_project_scoped` — test
  EXISTENTE, **fixture modificado** (ya no siembra conversaciones "en `col-1`/`col-2`": la columna
  se retiró)

#### Scenario: la ausencia del eje en la hija obliga a su ausencia en la compuerta

Es el escenario que convierte el reencuadre de arriba en algo verificable. Sin él, la asimetría —la
forma exacta que tenía el bug de pérdida de datos— puede volver sin que nada se ponga rojo.

- **GIVEN** los statements del borrado de conversación
- **WHEN** se inspecciona su texto SQL
- **THEN** la compuerta y el `DELETE` del padre identifican la fila por `id`, y ninguno nombra
  `collection_id`, `project_id` ni `source_collection_ids`
- **AND** el `DELETE` de turnos identifica por `conversation_id` solo
- _Verificación pytest:_ `test_delete_gate_and_parent_delete_share_the_same_identity_predicate`

### Requirement: aislamiento-por-organizacion-y-por-persona-verificado-por-comportamiento

El aislamiento MUST verificarse por comportamiento. Los cuatro negativos MUST existir sobre las
columnas/GUC renombrados: organización A no ve conversaciones de B; el dueño A no ve la conversación
del dueño B; un INSERT con `owner_user_id` ajeno es rechazado por `WITH CHECK`; GUC de usuario
ausente o vacío ⇒ 0 filas y ningún error.

> **Los nombres de test con `_sub` de los dos últimos escenarios son deliberados — NO renombrar.**
> El rename `owner_sub → owner_user_id` (D9) se aplicó a las columnas y los GUC, pero estos tests
> siguen viviendo con `_sub` en `tests/integration/test_conversation_persistence_rls.py` y
> `tests/integration/test_guc_runtime_wiring.py`. Se decidió corregir la CITA al nombre real en vez
> de renombrar el test, porque el spec archivado
> `openspec/changes/archive/conversation-domain-backend/specs/conversation-persistence/spec.md`
> (registro histórico inmutable) los cita textualmente: renombrar el test convertiría esas citas
> archivadas en referencias colgantes nuevas.

#### Scenario: organización A no ve las conversaciones de organización B

- **GIVEN** conversaciones y turnos de `org-B` persistidos
- **WHEN** A lista con sus GUC
- **THEN** no aparece ninguna fila de `org-B`
- _Verificación pytest:_ `test_conversations_rls_isolates_orgs`

#### Scenario: dentro de la misma organización el dueño A no ve lo del dueño B

- **GIVEN** una conversación del dueño B con un turno, misma organización que A
- **WHEN** A hace `SELECT` con el `conversation_id`/`message_id` exactos de B
- **THEN** las dos consultas devuelven 0 filas
- _Verificación pytest:_ `test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org`

#### Scenario: insertar con dueño ajeno es rechazado por WITH CHECK

- **GIVEN** los GUC seteados con el dueño A (`app.current_user_id`)
- **WHEN** se intenta insertar una conversación con `owner_user_id` del dueño B
- **THEN** PostgreSQL rechaza la escritura
- _Verificación pytest:_ `test_insert_with_foreign_owner_user_id_rejected_by_with_check`

#### Scenario: GUC de usuario ausente devuelve 0 filas y ningún error

- **GIVEN** `app.current_user_id` nunca seteado
- **WHEN** se listan conversaciones
- **THEN** 0 filas, ninguna excepción
- _Verificación pytest:_ `test_conversations_without_user_sub_guc_returns_zero_rows_not_error`

#### Scenario: GUC de usuario en string vacío devuelve 0 filas

- **GIVEN** `app.current_user_id` seteado en `''`
- **WHEN** se listan conversaciones
- **THEN** 0 filas
- _Verificación pytest:_ `test_conversations_with_empty_user_sub_guc_returns_zero_rows`

---

### Requirement: fk-compuesta-de-tres-columnas-cierra-los-dos-ejes

`conversations` MUST declarar `UNIQUE (id, org_id, owner_user_id)` y
`FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)`.
`conversation_messages` MUST declarar
`FOREIGN KEY (conversation_id, org_id, owner_user_id) REFERENCES conversations(id, org_id,
owner_user_id)`.

#### Scenario: la FK de la tabla hija tiene exactamente tres columnas renombradas

- **GIVEN** las constraints de `conversation_messages`
- **WHEN** se inspecciona la FK hacia `conversations`
- **THEN** sus columnas son exactamente `(conversation_id, org_id, owner_user_id)`
- _Verificación pytest:_ `test_conversation_messages_composite_fk_has_three_columns`

#### Scenario: un turno con dueño distinto al de su conversación es imposible

- **GIVEN** una conversación del dueño A
- **WHEN** se intenta insertar un turno con `owner_user_id` del dueño B
- **THEN** PostgreSQL rechaza por violación de FK
- _Verificación pytest:_ `test_composite_fk_prevents_message_with_foreign_owner_user_id`

#### Scenario: turn_index es único por conversación

- **GIVEN** una conversación con un turno en `turn_index = 0`
- **WHEN** se inserta otro turno con `turn_index = 0`
- **THEN** rechazado por `(conversation_id, turn_index)`
- _Verificación pytest:_ `test_duplicate_turn_index_rejected_by_unique_constraint`

---

### Requirement: guc-app-current-user-id-aterriza-con-politica-que-lo-consume

`set_tenant_guc` MUST setear el tercer GUC como `app.current_user_id` (antes `app.current_user_sub`),
tomado de `claims.sub` — que tras D9 contiene el id de usuario de la KB, no el subject del IdP —
con `set_config(..., true)`. El GUC MUST viajar en la misma migración que la política que lo
consume.

(Previamente: `app.current_user_sub`. Renombrado en la misma migración de S1 que renombra la
columna, por la regla del repo de no dejar un nombre que miente.)

#### Scenario: set_tenant_guc setea el GUC renombrado con semántica SET LOCAL

- **GIVEN** `Claims` verificados
- **WHEN** se invoca `set_tenant_guc(conn, claims)`
- **THEN** `current_setting('app.current_user_id', true)` devuelve el valor de `claims.sub`
- _Verificación pytest:_ `test_set_tenant_guc_sets_current_user_id_as_set_local`

#### Scenario: el GUC de usuario no se filtra entre conexiones de pool

- **GIVEN** una transacción que setea `app.current_user_id` para A y termina
- **WHEN** una transacción siguiente reusa la conexión sin setear el GUC
- **THEN** no devuelve el valor de A, y una consulta de conversaciones devuelve 0 filas
- _Verificación pytest:_ `test_user_sub_guc_does_not_leak_across_pooled_connections`

#### Scenario: el GUC renombrado no queda decorativo

- **GIVEN** el catálogo de políticas tras la migración
- **WHEN** se buscan políticas que referencien `app.current_user_id`
- **THEN** hay al menos una, y cubre las dos tablas de conversación
- _Verificación pytest:_ `test_current_user_id_guc_is_consumed_by_at_least_one_policy`

### Requirement: updated-at-por-trigger-mas-touch-explicito-del-padre

`updated_at` de `conversations` MUST mantenerlo un TRIGGER, no cada escritor: una columna que cada
escritor debe recordar tocar va a estar mal en silencio (razón textual del precedente
`20260816_0001_e6f7a8b9c0d1:96-117`). MUST crearse el par específico de la tabla —función
`conversations_touch_updated_at()` y trigger `conversations_set_updated_at BEFORE UPDATE ON
conversations FOR EACH ROW WHEN (pg_trigger_depth() = 0)`— siguiendo el precedente
`sources_touch_updated_at()` / `sources_set_updated_at`. La guarda `pg_trigger_depth() = 0` MUST
estar: hoy es un no-op, y es un riesgo de recursión el día que otro trigger aterrice en la tabla.

**Gotcha que el precedente NO cubre y este requirement fija:** un INSERT en
`conversation_messages` **no** dispara el `BEFORE UPDATE` de `conversations`. Por lo tanto, para que
la lista se ordene por actividad, la persistencia de un turno MUST emitir, **en la misma
transacción**, un `UPDATE conversations SET updated_at = now() WHERE id = :conversation_id`. El
trigger recalcula el mismo valor y `pg_trigger_depth() = 0` lo mantiene idempotente.

#### Scenario: un UPDATE avanza updated_at sin que el escritor lo toque

- **GIVEN** una conversación persistida
- **WHEN** se actualiza su `title` sin mencionar `updated_at` en el statement
- **THEN** `updated_at` queda mayor que su valor anterior
- _Verificación pytest:_ `test_conversation_update_advances_updated_at_via_trigger`

#### Scenario: el trigger está guardado por pg_trigger_depth

- **GIVEN** la definición del trigger en el catálogo
- **WHEN** se inspecciona su cláusula `WHEN`
- **THEN** contiene `pg_trigger_depth() = 0`
- **AND** el trigger es `BEFORE UPDATE ... FOR EACH ROW`
- _Verificación pytest:_ `test_conversation_updated_at_trigger_is_depth_guarded`

#### Scenario: insertar un turno por sí solo NO avanza el updated_at del padre

- **GIVEN** una conversación persistida y su `updated_at` registrado
- **WHEN** se inserta un turno en `conversation_messages` **sin** el `UPDATE` explícito del padre
- **THEN** `updated_at` de la conversación no cambió
- _Verificación pytest:_ `test_message_insert_alone_does_not_advance_parent_updated_at`

#### Scenario: el orden del listado refleja un turno nuevo en la conversación más vieja

- **GIVEN** dos conversaciones del mismo dueño en el mismo proyecto, C1 más vieja que C2
- **WHEN** se persiste un turno nuevo en C1 a través del adaptador
- **THEN** el listado ordenado por `updated_at DESC` devuelve C1 antes que C2
- _Verificación pytest:_ `test_list_orders_by_activity_after_new_turn_on_older_conversation`

---

### Requirement: turno-persistido-conserva-los-dos-campos-de-confianza-y-admite-respuesta-nula

Un turno persistido MUST guardar `question`, `sources` (jsonb, default `'[]'`), `usage` (jsonb,
default `'{}'`) y **los dos** campos de confianza: `confidence` **y** `retrieval_agreement`.
`confidence` está deprecado pero **no se puede quitar**: `api/schemas/query.py:84-103` documenta la
cadena de fallo exacta (una pestaña ya abierta recibe el campo ausente como `undefined`, la guarda
`confidence !== null` es verdadera, y `confidence.toFixed(2)` revienta) y
`apps/frontend/tests/unit/ChatPanel.test.tsx` la fija. Un turno persistido MUST seguir emitiendo los
dos campos.

`answer` MUST ser nullable (Q4): si el pipeline RAG no produjo respuesta, el turno se persiste con
`answer = NULL` y queda visible y reintentable, en vez de perderse en silencio como hoy.
`confidence` y `retrieval_agreement` MUST admitir NULL por el mismo motivo.

#### Scenario: un turno con respuesta guarda los dos campos de confianza

- **GIVEN** un turno persistido con `confidence = 0.78`
- **WHEN** se lee la fila y la proyección de detalle
- **THEN** las dos llevan `confidence` y `retrieval_agreement` con el mismo valor
- _Verificación pytest:_ `test_persisted_turn_keeps_confidence_and_retrieval_agreement`

#### Scenario: un turno fallido se persiste con answer nulo

- **GIVEN** una pregunta cuyo pipeline no produjo respuesta
- **WHEN** se persiste el turno con `answer = None`
- **THEN** la escritura tiene éxito
- **AND** la proyección de detalle devuelve ese turno con `answer` nulo y su `turn_index` en la
  secuencia
- _Verificación pytest:_ `test_persist_turn_with_null_answer_succeeds_and_is_readable`

---

### Requirement: titulo-derivado-de-la-primera-pregunta-truncado-sin-llm

El título MUST derivarse de la **primera pregunta** de la conversación, de forma determinista y
**sin invocar el LLM** (D8): generar una etiqueta con el modelo agrega costo, latencia y una
modalidad de falla nueva al endpoint más caro del sistema, y el renombrado inline ya le da control
al usuario.

Reglas exactas, para que el truncado sea testeable y no quede a criterio del apply:

| Caso | Resultado |
|---|---|
| Pregunta (recortada de espacios en los extremos) de largo ≤ 80 | El título es la pregunta recortada, verbatim |
| Pregunta más larga que 80 | Se corta en el último límite de palabra que cabe en 79 y se agrega `…`, de modo que el título completo mide ≤ 80 |
| El primer token ya excede 79 | Se corta en el límite de carácter (79) y se agrega `…`: 80 en total |

El título MUST NOT quedar vacío, y la constante de fallback es lo único que lo garantiza.

**Corrección de una premisa falsa de este documento.** Una versión previa de este requirement decía
que `QueryRequest.question` "ya está validada como no vacía". Es **falso** contra el árbol:
`api/schemas/query.py:54` declara `question: str` sin `min_length`, y el módulo entero no tiene
ningún `field_validator`. Una pregunta en blanco es alcanzable hoy por `POST /query`.

Por eso el fallback a la constante **no es defensivo, es portante**: es el único camino que impide
un título vacío. Y por eso este lote **NO** agrega `min_length` a `question` — eso cambiaría el
contrato de un endpoint vivo, lo que pertenece a un delta de `api-endpoints` con su propia decisión,
no a una corrección incidental de esta capability.

La elipsis MUST agregarse **sólo** cuando hubo truncado, y MUST contar **dentro** de la cota: el
título derivado MUST NOT exceder 80 caracteres, elipsis incluida.

**Por qué la elipsis cuenta adentro (corrección C2 del review acotado).** Una versión previa de esta
tabla cortaba en 80 y después agregaba la elipsis, o sea devolvía 81 caracteres, mientras
`RenameConversationRequest.title` declara `max_length = 80`. El servidor persistía un título que su
propio endpoint de renombrado rechazaba con 422 —el flujo natural de un formulario de renombrado
precargado que el usuario envía sin acortar—, contradiciendo el requirement
`renombrado-autoriza-con-action-read-desvio-declarado`, que exige el **mismo** máximo de largo que el
título derivado. Se corrige en la derivación y no en el schema, para que 80 sea la **única** cota en
el título derivado, en el schema de renombrado y en este spec, en lugar de dos números que alguien
tenga que reconciliar más tarde. Perder un carácter de una cadena de display es inmaterial; una fila
que el sistema escribe y después no puede validar, no.

#### Scenario: una pregunta corta se convierte en título verbatim

- **GIVEN** la pregunta `"  ¿Qué es un acorde?  "`
- **WHEN** se deriva el título
- **THEN** es `"¿Qué es un acorde?"`, sin elipsis
- _Verificación pytest:_ `test_title_from_short_question_is_trimmed_verbatim`

#### Scenario: una pregunta larga se corta en límite de palabra con elipsis

- **GIVEN** una pregunta de más de 80 caracteres con espacios
- **WHEN** se deriva el título
- **THEN** su largo total, elipsis incluida, es ≤ 80, termina en una palabra completa y lleva `…`
- _Verificación pytest:_ `test_title_from_long_question_cuts_at_word_boundary_with_ellipsis`

#### Scenario: un token único más largo que el máximo se corta por carácter

- **GIVEN** una pregunta de 200 caracteres sin ningún espacio
- **WHEN** se deriva el título
- **THEN** su largo total es exactamente 80: 79 caracteres de texto más la elipsis
- _Verificación pytest:_ `test_title_from_single_long_token_cuts_at_character_boundary`

#### Scenario: derivar el título no invoca ningún puerto de LLM

- **GIVEN** un `LLMPort` espiado
- **WHEN** se crea una conversación derivando el título de la primera pregunta
- **THEN** el puerto no registra ninguna invocación
- _Verificación pytest:_ `test_conversation_title_derivation_does_not_invoke_llm_port`

---

### Requirement: reversibilidad-de-la-migracion-a-revision-explicita-con-perdida-declarada

`downgrade()` MUST revertir en orden inverso: políticas → trigger y función → índices → tablas en
orden de FK (`conversation_messages` **antes** de `conversations`).

La reversibilidad MUST verificarse con un test que baje a la revisión **EXPLÍCITA**
`alembic downgrade e6f7a8b9c0d1` —nunca `-1`— y vuelva a `alembic upgrade head`, siguiendo
`tests/integration/test_vector_persistence.py:348` (baja explícita en `:385`, vuelve a head en
`:435`). La razón del target explícito está escrita en el docstring de ese precedente: un `-1`
relativo significa "revertí lo que sea el head en este momento" y falla apuntando a nada el día que
aterriza cualquier migración no relacionada.

**Pérdida de datos aceptada y declarada (Q3):** bajar la migración **borra las conversaciones
persistidas**. `downgrade()` MUST NOT volcar el dato a CSV ni intentar preservarlo: la capacidad es
nueva, no hay dato previo, y un volcado agregaría superficie real de DDL/DML a la migración y a su
test de reversibilidad por valor cero. El orden de rollback importa y MUST respetarse: primero
`alembic downgrade e6f7a8b9c0d1`, después el revert de código.

#### Scenario: downgrade explícito borra todo y upgrade head lo restaura

- **GIVEN** un PostgreSQL con la migración `f7a8b9c0d1e2` aplicada
- **WHEN** corre `alembic downgrade e6f7a8b9c0d1`
- **THEN** no existen las tablas `conversations` ni `conversation_messages`, ni sus políticas, ni el
  trigger `conversations_set_updated_at`, ni la función `conversations_touch_updated_at`
- **AND** después de `alembic upgrade head` las dos tablas, las dos políticas, el trigger y la
  función vuelven a existir con RLS habilitada y forzada
- _Verificación pytest:_ `test_conversation_migration_downgrade_removes_everything_and_upgrade_restores`

#### Scenario: la pérdida de datos del rollback es un hecho declarado, no un accidente

- **GIVEN** una conversación con un turno persistidos antes del downgrade
- **WHEN** corre `alembic downgrade e6f7a8b9c0d1` y luego `alembic upgrade head`
- **THEN** las tablas existen y están vacías: el dato no vuelve
- _Verificación pytest:_ `test_conversation_downgrade_loses_persisted_rows_by_design`

---

### Requirement: compartir-copia-preserva-la-secuencia-de-turn-index-sin-reusar-el-writer-normal

El `INSERT … SELECT` que copia los turnos al compartir MUST preservar `turn_index` verbatim, y
MUST NOT reusar el cálculo `COALESCE(MAX(turn_index) + 1, 0)` del writer de turno normal —
renumeraría la copia y rompería la paginación por cursor. `created_at`/`updated_at` de la copia
MUST dejarse a la BD (DEFAULT/trigger), igual que el writer existente.

#### Scenario: la copia preserva la secuencia exacta de turn_index

- **GIVEN** una conversación original con turnos `turn_index` 0, 1, 2
- **WHEN** se comparte y se copia
- **THEN** la copia tiene turnos con `turn_index` 0, 1, 2 — en esa secuencia, no renumerados
- _Verificación pytest (integración):_ `test_shared_conversation_copy_preserves_turn_index_sequence`

#### Scenario: un turno con answer NULL se copia como tal

- **GIVEN** un turno original con `answer = NULL`
- **WHEN** se copia
- **THEN** el turno copiado también tiene `answer = NULL`
- _Verificación pytest:_ `test_shared_conversation_copy_preserves_null_answer_turn`

---

### Requirement: shared-by-user-id-columna-de-procedencia-en-la-copia

`conversations` MUST ganar `shared_by_user_id uuid NULL` con
`FOREIGN KEY (shared_by_user_id, org_id) REFERENCES users(id, org_id)`. `NULL` significa "mía, no
compartida". La copia de una conversación compartida MUST poblar esta columna con el id del dueño
original. MUST NOT agregarse una columna `copied_from` apuntando a la conversación original (sería
permanentemente illegible para su portador bajo RLS — la columna decorativa que este repo evita).

#### Scenario: la copia registra quién la compartió

- **GIVEN** el dueño A comparte una conversación con el destinatario B
- **WHEN** se lee la copia de B
- **THEN** `shared_by_user_id` es el id de A
- _Verificación pytest:_ `test_shared_conversation_copy_records_shared_by_user_id`

#### Scenario: una conversación propia nunca compartida tiene shared_by_user_id nulo

- **GIVEN** una conversación creada directamente por su dueño
- **WHEN** se lee
- **THEN** `shared_by_user_id` es `NULL`
- _Verificación pytest:_ `test_own_never_shared_conversation_has_null_shared_by_user_id`

### Requirement: indices-de-actividad-en-forma-final-por-persona-y-por-proyecto-personal

`conversations` MUST llevar **dos** índices de actividad, y MUST crearse en su forma final en la
misma migración que renombra la tabla:

1. `ix_conversations_owner_activity` sobre `(org_id, owner_user_id, updated_at DESC)`. La clave
   MUST NOT incluir ningún eje de agrupamiento: el historial del MVP1 es por **persona** y abarca
   todas las áreas y el modo General, así que un índice keyeado por colección no puede servirlo.
2. `ix_conversations_project_activity` sobre
   `(org_id, owner_user_id, project_id, updated_at DESC)`, **parcial** con
   `WHERE project_id IS NOT NULL`. Sirve el detalle de un Proyecto personal, que es una consulta
   distinta.

El predicado parcial es normativo, no una optimización: sin él el índice cubriría **todas** las
conversaciones —hoy la totalidad, porque ninguna fila lleva proyecto hasta PR4— y dejaría de
distinguir el conjunto que dice cubrir.

Los dos MUST crearse en la migración del rename y MUST NOT recrearse en PR4: recrear dos veces el
mismo índice sobre la misma tabla es precisamente lo que la restricción de "forma final, una sola
vez" existe para evitar.

#### Scenario: el índice de actividad es por persona, sin eje de agrupamiento

- **GIVEN** los índices de `conversations` tras `alembic upgrade head`
- **WHEN** se inspecciona la definición de `ix_conversations_owner_activity`
- **THEN** cubre `(org_id, owner_user_id, updated_at DESC)` en ese orden, y **no** nombra
  `collection_id` ni `project_id`
- _Verificación pytest:_ `test_conversations_activity_index_covers_org_owner_updated_at` — **reapuntado** desde `test_conversations_activity_index_covers_org_owner_project_updated_at`

#### Scenario: el índice del proyecto personal existe y es parcial

- **GIVEN** los índices de `conversations`
- **WHEN** se inspecciona la definición de `ix_conversations_project_activity`
- **THEN** cubre `(org_id, owner_user_id, project_id, updated_at DESC)` en ese orden
- **AND** su definición incluye `WHERE (project_id IS NOT NULL)`
- _Verificación pytest:_ `test_conversations_project_activity_index_is_partial_on_project_id`

#### Scenario: el listado sigue leyéndose caminando el índice, sin nodo de agregación

- **GIVEN** al menos 200 conversaciones sembradas de una misma persona y `ANALYZE` corrido
- **AND** `SET LOCAL enable_seqscan = off`
- **WHEN** se pide el `EXPLAIN (FORMAT JSON)` de la consulta de listado
- **THEN** la cadena externa del plan es `Limit → … → Index Scan` sobre
  `ix_conversations_owner_activity`, sin ningún nodo `Aggregate`/`HashAggregate` en el medio
- _Verificación pytest:_ `test_list_conversations_plan_scans_activity_index_without_aggregate_node` — test EXISTENTE, sin cambios

### Requirement: conversations-admite-conversacion-sin-coleccion-y-agrupador-personal-opcional

`conversations` MUST NOT tener columna `collection_id` ni columna `area_id`: se retiraron en
`consulta-multi-area-coleccion` —`collection_id` por el alcance agrupado (regla 5), porque ningún
camino de escritura la poblaba desde Addendum 2 (`query.py:95-98`); `area_id` porque el área vive
ahora en `conversation_scope_entries` (`§la-seleccion-se-persiste-con-integridad-referencial-al-area`)—,
y con ellas el CHECK `conversations_scope_shape`. `conversations` MUST seguir llevando
`project_id uuid NULL`, el agrupador personal; su clave foránea es la que ya fija `personal-projects`
y este cambio no la toca.

`scope_kind` MUST tener `CHECK (scope_kind IN ('general','selection'))` y DEFAULT `'general'`, y el
guard `LEGAL_KINDS = ("general", "selection")` del dominio MUST espejar ese conjunto contra el texto
de la migración.
(Previously: tras la Migración 1, `conversations.collection_id` MUST ser **nullable**; `project_id`
nacía sin FK hasta PR4; y el eje de scope eran las columnas `scope_kind` —`CHECK IN ('area','general')`,
DEFAULT `'general'`— y `area_id`, atadas por `conversations_scope_shape` y con FK compuesta a `areas`.)

#### Scenario: el conjunto de columnas de conversations ya no tiene collection_id ni area_id

- **GIVEN** las migraciones aplicadas
- **WHEN** se enumeran las columnas de `conversations`
- **THEN** el conjunto incluye `project_id` y `scope_kind`, **no** incluye `collection_id` ni
  `area_id`, y no incluye ninguna columna de borrado lógico
- _Verificación pytest:_ `test_conversation_tables_have_no_soft_delete_column` — test EXISTENTE,
  **modificado** (su conjunto exacto deja de declarar `collection_id` y `area_id`)

#### Scenario: el conjunto de valores de scope_kind coincide entre migración y dominio

- **GIVEN** las migraciones aplicadas y el guard `LEGAL_KINDS`
- **WHEN** se compara el CHECK de `scope_kind` con `LEGAL_KINDS`
- **THEN** los dos son exactamente `{'general', 'selection'}` y el DEFAULT es `'general'`
- _Verificación pytest:_ `test_the_legal_shapes_are_exactly_the_ones_the_database_check_allows`
  (`tests/unit/test_conversation_scope.py`, contra el texto de la migración nueva) —
  test EXISTENTE, **modificado**; mata al mutante que agrega o quita un kind en un solo lado

#### Scenario: una conversación creada sin declarar scope nace General

`'general'` es la dirección segura de forma permanente: una conversación cuyo alcance nadie declaró
MUST NOT reclamar en silencio un área o una carpeta que no tiene. En General el conjunto puede ser
vacío y eso degrada a 0 chunks sin error, que es lo que `general-query-scope` fija.

- **GIVEN** las migraciones aplicadas
- **WHEN** se inserta una conversación sin nombrar `scope_kind` ni ninguna entrada
- **THEN** la fila queda General y sin entradas
- **AND** el INSERT no es rechazado
- _Verificación pytest:_ `test_a_conversation_created_without_declaring_a_scope_defaults_to_general`
  — test EXISTENTE

#### Scenario: las conversaciones anteriores al cambio conservan su significado

- **GIVEN** conversaciones General y de área existentes antes de la migración de este cambio
- **WHEN** se aplica la migración
- **THEN** las General quedan General y las de área quedan `selection` con una entrada de área completa
- _Verificación pytest:_ `test_migration_keeps_the_resolved_collections_of_every_legacy_conversation`
  (`§la-migracion-conserva-el-significado-de-cada-conversacion-legacy`)

### Requirement: la-seleccion-se-persiste-con-integridad-referencial-al-area

El alcance de una conversación MUST persistirse en `conversation_scope_entries`, **una fila por
área** de la selección, con `position` (orden enviado, desde 0), `area_id` y `sensitivities text[]`
(`NULL` = área completa, dinámica; si no, entre 1 y 3 de los literales `publico_interno`,
`restringido`, `confidencial`):

- una conversación General MUST tener **cero** entradas; una de selección MUST tener **una o más**.
  Los dos únicos escritores —`POST /query` y la copia al compartir— MUST NOT dejar una General con
  entradas ni una selección sin entradas; un lector que encuentre una selección sin entradas MUST
  fallar cerrado (`query-scope-selection §revocacion-entre-turnos-degrada-y-avisa`);
- `PRIMARY KEY (conversation_id, area_id)`: una misma área MUST NOT figurar dos veces;
  `UNIQUE (conversation_id, position)`;
- FK compuesta `(conversation_id, org_id, owner_user_id) → conversations` y FK compuesta
  `conversation_scope_entries_area_id_org_id_fkey (area_id, org_id) → areas`, de modo que la base
  rechace borrar un área que alguna selección nombra
  (`api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso`, eje `conversaciones`);
- un `CHECK` de forma sobre `sensitivities`; los repetidos dentro del arreglo los impide el dominio,
  que es el único escritor;
- RLS habilitada y forzada con la política de propietario de dos ejes (`rls-multitenancy
  §rls-en-las-tablas-nuevas-de-la-seleccion-de-consulta`);
- las entradas son **inmutables** (P5): el rol de app MUST tener `SELECT`, `INSERT` y `DELETE` y MUST
  NOT tener `UPDATE` sobre la tabla;
- borrar la conversación MUST borrar sus entradas con un `DELETE` explícito en la misma transacción;
  la FK hacia `conversations` es `NO ACTION`, nunca `ON DELETE CASCADE`
  (`conversation-endpoints §compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo`);
- ninguna entrada MUST guardar un identificador de colección (D7).

#### Scenario: una selección persiste sus entradas en orden

- **GIVEN** un `POST /query` sin `conversation_id` con `[Marketing:{C}, Tecnología:toda]`
- **WHEN** se leen las entradas persistidas por SQL
- **THEN** son exactamente dos: `position 0` `Marketing` con `{confidencial}` y `position 1`
  `Tecnología` con `sensitivities IS NULL`
- _Verificación pytest (integración, Postgres real — requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_selection_persists_its_entries_in_order`

#### Scenario: la base rechaza la misma área dos veces y un arreglo vacío o desconocido

- **GIVEN** una conversación de selección existente
- **WHEN** se inserta por SQL una segunda entrada para un área que ya tiene, luego una con
  `sensitivities = '{}'`, y luego una con `'{secreto}'`
- **THEN** los tres `INSERT` fallan por restricción de integridad
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_selection_entries_reject_a_repeated_area_and_an_illegal_sensitivity_array`

#### Scenario: el rol de app no puede modificar una entrada

- **GIVEN** una conversación con una entrada, y una sesión como `mobeats_app` con los GUC del dueño
- **WHEN** se ejecuta un `UPDATE` sobre esa entrada
- **THEN** falla por falta de privilegio, y la entrada no cambió
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`; mata al mutante que
  agrega `UPDATE` al GRANT):_ `test_the_app_role_cannot_update_a_scope_entry`

#### Scenario: la FK compuesta impide borrar un área nombrada por una selección

- **GIVEN** una conversación con `[Tecnología:{C}]` de cualquier dueño
- **WHEN** se intenta borrar el área `Tecnología` directamente por SQL
- **THEN** el borrado falla por violación de `conversation_scope_entries_area_id_org_id_fkey` y el
  área sigue existiendo
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_selection_entry_blocks_the_deletion_of_its_area_by_foreign_key`

#### Scenario: borrar la conversación borra sus entradas

- **GIVEN** una conversación con dos entradas
- **WHEN** su dueño la borra con `DELETE /conversations/{id}`
- **THEN** HTTP 204, y después de la transacción no queda ninguna entrada de esa conversación
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_deleting_a_conversation_deletes_its_selection_entries`

### Requirement: cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas

Todo turno escrito después de este cambio MUST persistir, en la misma transacción que el turno,
`conversation_messages.source_collection_ids`: el conjunto ordenado y sin repetidos de las
colecciones de las que provienen los chunks que cita en `sources`, **unido** —en una repregunta— a
la procedencia de cada turno del historial que llegó al prompt del generador
(`query-answering §el-historial-del-hilo-respeta-d8-y-saltea-turnos-fallidos`; sólo los turnos que
efectivamente entraron, después del filtro D8, del límite y de omitir las respuestas vacías). El
modelo puede reformular una respuesta previa: un turno que sólo registrara sus propias citas podría
guardar contenido de la colección X bajo `{Y}` o bajo `'{}'`, y sobreviviría a la revocación de X y a
una copia compartida a quien no lee X. Como cada turno del historial era visible para el lector, la
unión nunca excede su conjunto legible. Una repregunta **sin citas pero con historial** MUST
persistir la procedencia del historial, nunca `'{}'`. Un turno sin citas y sin historial —una
primera pregunta sin contexto, el rechazo agregado (estático, no usa historial) y el turno fallido
(sin respuesta)— MUST persistir `'{}'`. Si algún chunk citado llega sin
`collection_id`, el turno MUST persistir el **conjunto autorizado entero** de esa pregunta: un
superconjunto seguro, porque el chunk salió necesariamente de ahí. La semántica de lectura es la de
`conversation-endpoints §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`:
`'{}'` visible siempre, `NULL` oculto siempre, no vacío visible sii contenido en el conjunto legible.

La procedencia MUST vivir sólo en el servidor: MUST NOT exponerse en ninguna respuesta de la API
(`QueryResponse`, el turno del detalle) ni en ningún atributo de span (D7), y MUST NOT agregarse a
`sources`, que viaja al cliente. MUST NOT participar del predicado de identidad de ningún borrado
(`§el-eje-de-coleccion-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene`). No lleva FK: una colección
borrada deja un id que ningún perfil contiene, y el turno queda oculto.

#### Scenario: un turno nuevo registra las colecciones de sus citas

- **GIVEN** un `POST /query` cuya respuesta cita chunks de `Tecnología/P` y `Marketing/C`
- **WHEN** se lee `source_collection_ids` del turno por SQL
- **THEN** es exactamente el par de ids de esas dos colecciones, ordenado y sin repetidos
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_new_turn_records_the_collections_of_its_citations`

#### Scenario: un turno sin citas registra una procedencia vacía, no NULL

- **GIVEN** un `POST /query` sin contexto (`sources` vacío)
- **WHEN** se lee `source_collection_ids` del turno
- **THEN** es `'{}'`, no `NULL`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_turn_without_citations_records_an_empty_provenance`

#### Scenario: un chunk citado sin colección hace persistir el conjunto autorizado

- **GIVEN** una pregunta autorizada sobre `{Tecnología/P, Tecnología/C}` cuyo único chunk citado
  llega con `collection_id` vacío
- **WHEN** se persiste el turno
- **THEN** `source_collection_ids` es el par de ids de `Tecnología/P` y `Tecnología/C`
- _Verificación pytest (unit, router o use case — cubierta también por mutación):_
  `test_a_cited_chunk_without_collection_persists_the_whole_authorized_set`

#### Scenario: la procedencia no viaja en ninguna respuesta

- **GIVEN** un turno con procedencia `{Tecnología/C}`
- **WHEN** se inspeccionan la respuesta de `POST /query` y el detalle de la conversación
- **THEN** ninguna contiene el id de la colección `Tecnología/C`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_turn_provenance_never_appears_in_an_api_response`

#### Scenario: una repregunta registra sus citas unidas a la procedencia de su historial

- **GIVEN** una repregunta cuyos fragmentos vienen de `C` y un turno de historial con procedencia `{P}`
- **WHEN** se calcula la procedencia que se escribe en T2
- **THEN** es `{P, C}`; con cero fragmentos y el mismo historial es `{P}`, nunca `'{}'`; una primera pregunta registra sólo sus citas
- _Verificación pytest (unit, por el grafo real):_ `test_a_follow_up_stores_its_citations_and_the_provenance_of_its_history`,
  `test_a_follow_up_without_citations_stores_the_provenance_of_its_history`,
  `test_a_first_question_stores_only_the_provenance_of_its_citations`

#### Scenario: revocar la colección del historial oculta la repregunta, también en la copia compartida

- **GIVEN** un turno 1 que cita sólo `Tecnología/C` (X) y una repregunta que recupera sólo `Marketing/C` (Y), de un lector con X e Y
- **WHEN** se lee la procedencia de la repregunta, y después el lector pierde X
- **THEN** la repregunta tiene `{X, Y}`; el detalle la muestra oculta; `list_history` con `readable = {Y}` no devuelve ningún turno del hilo
- **AND** compartida a un receptor que sólo lee Y, la copia muestra los dos turnos ocultos
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_follow_up_inherits_the_provenance_of_its_history_end_to_end`

### Requirement: la-copia-preserva-la-procedencia-de-cada-turno

La copia que crea `POST /conversations/{id}/share` MUST copiar `source_collection_ids` de cada turno
**verbatim**, turno por turno —un `NULL` se copia como `NULL` y un `'{}'` como `'{}'`—, y MUST copiar
el alcance de la conversación —General, o cada entrada de `conversation_scope_entries` con su
`position` y sus `sensitivities`— verbatim, con `owner_user_id` = receptor. La copia MUST NOT
recalcular ni fabricar procedencia.

#### Scenario: la copia lleva la misma procedencia y el mismo alcance

- **GIVEN** una conversación con `[A1:toda, A2:{C}]` y dos turnos con procedencia `{A1/P}` y `{A2/C}`
- **WHEN** se comparte
- **THEN** la copia tiene `[A1:toda, A2:{C}]` en ese orden, y sus dos turnos la misma procedencia
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_shared_copy_preserves_scope_entries_and_turn_provenance`

#### Scenario: una procedencia NULL se copia como NULL

- **GIVEN** una conversación con un turno legacy cuya procedencia quedó `NULL` en la migración
- **WHEN** se comparte
- **THEN** el turno copiado tiene `source_collection_ids IS NULL` y el receptor lo ve oculto
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_shared_copy_keeps_a_null_provenance_null`

### Requirement: la-migracion-conserva-el-significado-de-cada-conversacion-legacy

La migración de este cambio (una revisión, en una sola transacción) MUST convertir cada conversación
existente sin cambiar su significado (P2):

- una conversación General MUST quedar General, sin entradas;
- una conversación `scope_kind = 'area'` MUST quedar `scope_kind = 'selection'` con **una** entrada
  `position 0`, `sensitivities NULL` (área completa) sobre esa misma área.

Para el mismo usuario y los mismos grants, el conjunto de colecciones que resuelve cada conversación
legacy MUST ser idéntico antes y después de migrar.

La misma migración MUST retirar `conversations.area_id`, `conversations.collection_id` y el CHECK
`conversations_scope_shape`. El retiro MUST NOT cambiar ninguna respuesta de la API salvo las que
este cambio redefine: `collection_id` no viaja en el cable (`api/schemas/conversations.py:92`).

**Backfill de la procedencia de los turnos existentes (Q2, `design.md` D6).** La migración MUST
calcular `source_collection_ids` de cada turno existente **una vez**:

| Turno legacy | `source_collection_ids` |
|---|---|
| `sources` vacío | `'{}'` (visible siempre) |
| cada `source_url` citado coincide con exactamente **una** colección entre las fuentes **vivas** (`deleted_at IS NULL`) de la misma organización | la unión de esas colecciones |
| algún `source_url` citado coincide con **cero** colecciones (fuente borrada, `source_url` vacío) o con **más de una** | `NULL` (oculto para todo lector) |

La migración MUST registrar en el log cuántos turnos quedaron en cada caso.

**Lo que el backfill congela, declarado.** La correspondencia fuente → colección se fija el día de la
migración; la **clasificación** de cada colección y los grants del lector se siguen evaluando en vivo
en cada lectura. En consecuencia, una fuente que se borra **después** de la migración **no** oculta
los turnos legacy que la citaban: el turno queda atado a la colección de la que salió, y sólo se oculta
si el lector pierde acceso a esa colección o si la colección misma se borra. Es el mismo
comportamiento que tienen los turnos nuevos, cuya procedencia se registra al responder.

La migración MUST dejar un solo head de Alembic (`§alembic-un-solo-head-verificado-por-test`).

#### Scenario: una conversación legacy de área resuelve las mismas colecciones antes y después

- **GIVEN** una base en la revisión anterior con una conversación de área `Tecnología` y otra General,
  de un usuario con `(Tecnología, P)` y `(Marketing, C)`, en dos organizaciones
- **WHEN** se resuelve el conjunto de colecciones de cada una, se aplica la migración y se resuelve otra vez
- **THEN** los dos conjuntos de cada conversación son idénticos
- **AND** la de área quedó `scope_kind = 'selection'` con `[Tecnología:toda]`, y la General sin entradas
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_migration_keeps_the_resolved_collections_of_every_legacy_conversation`

#### Scenario: el backfill resuelve una fuente única y deja NULL lo incierto

- **GIVEN** cuatro turnos legacy: uno con `sources = []`; uno que cita un `source_url` presente en
  exactamente una colección viva; uno que cita un `source_url` cuya única fuente está borrada
  lógicamente; y uno que cita un `source_url` presente en dos colecciones
- **WHEN** se aplica la migración
- **THEN** quedan, en ese orden, `'{}'`, el id de esa colección, `NULL` y `NULL`
- **AND** el log de la migración informa 2 visibles o sin citas y 2 ocultos por incierto
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_migration_backfills_legacy_turn_provenance_with_the_q2_rule`

#### Scenario: borrar la fuente después de migrar no oculta el turno legacy

- **GIVEN** un turno legacy cuyo backfill resolvió `{Marketing/R}`, y un lector con `(Marketing, R)`
- **WHEN** después de la migración se borra la fuente citada, y el lector abre el detalle
- **THEN** el turno sigue visible
- **AND** si el lector pierde `(Marketing, R)`, la lectura siguiente lo oculta
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_deleting_a_source_after_the_migration_does_not_hide_a_backfilled_turn`

#### Scenario: la migración retira collection_id y area_id

- **GIVEN** la migración aplicada
- **WHEN** se enumeran las columnas de `conversations`
- **THEN** ni `collection_id` ni `area_id` están entre ellas
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_conversation_tables_have_no_soft_delete_column` — test EXISTENTE, **conjunto exacto
  modificado**

### Requirement: el-downgrade-se-niega-ante-alcances-no-representables

El `downgrade()` de esta migración MUST negarse —fallar con un mensaje que nombre la causa y el
conteo, sin alterar ningún dato ni esquema— si existe alguna conversación cuyo alcance no se puede
representar como `(scope_kind, area_id)`: con **dos o más** entradas, o con una entrada de
`sensitivities` **no nulo**. Mismo patrón que `test_collections_rename_downgrade_guard`.

Si todas son representables, el `downgrade()` MUST reconstruir `('area', area_id)` desde la única
entrada de área completa y `'general'` desde cero entradas, recrear `area_id` con su FK,
`collection_id` como columna nullable y **vacía** (los valores legacy se pierden: pérdida declarada,
sin lector semántico, C5) y el CHECK viejo, y descartar `conversation_scope_entries` y
`source_collection_ids` (vuelve a regir el snapshot del código revertido). La reversibilidad MUST
verificarse bajando a la revisión **explícita** anterior, nunca con `-1`
(`§reversibilidad-de-la-migracion-a-revision-explicita-con-perdida-declarada`).

#### Scenario: el downgrade se niega con una selección de varias entradas

- **GIVEN** la migración aplicada y una conversación con `[A1:toda, A2:toda]`
- **WHEN** corre `alembic downgrade` a la revisión explícita anterior
- **THEN** falla, nombrando la causa y el conteo
- **AND** el esquema y las entradas siguen exactamente como antes
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_downgrade_refuses_a_conversation_with_several_entries`

#### Scenario: el downgrade se niega con carpetas explícitas

- **GIVEN** la migración aplicada y una conversación con `[A1:{C}]`
- **WHEN** corre el downgrade explícito
- **THEN** falla y no altera nada
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_downgrade_refuses_a_conversation_with_explicit_folders`

#### Scenario: con todo representable, el downgrade reconstruye el par

- **GIVEN** la migración aplicada, una conversación con `[A1:toda]` y otra General
- **WHEN** corre el downgrade explícito
- **THEN** la primera queda `scope_kind = 'area'`, `area_id = A1`, y la General queda `'general'` sin área
- **AND** `conversations.collection_id` existe, es nullable y está vacía en las dos
- **AND** `alembic upgrade head` vuelve a dejar `[A1:toda]` y General
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_downgrade_rebuilds_the_single_area_pair_when_every_scope_is_representable`

---

### Requirement: las-columnas-de-feedback-son-lo-unico-actualizable-del-turno

Una migración con `down_revision = "a6b7c8d9e0f1"` MUST agregar a `conversation_messages`:

- `feedback_value text NULL` con `CHECK (feedback_value IN ('up', 'down'))`
- `feedback_comment text NULL` con `CHECK (char_length(feedback_comment) BETWEEN 1 AND 1000)`
- `CHECK (feedback_comment IS NULL OR feedback_value = 'down')`
- `feedback_updated_at timestamptz NULL`

y MUST ejecutar `REVOKE UPDATE ON conversation_messages FROM mobeats_app` seguido de
`GRANT UPDATE (feedback_value, feedback_comment, feedback_updated_at) ON conversation_messages TO mobeats_app`.
MUST NOT crear ni alterar ninguna política RLS (la política `FOR ALL` de dos ejes ya cubre el
`UPDATE`), ni tocar ninguna otra tabla, FK o índice. Los turnos existentes MUST quedar con las tres
columnas en `NULL` (sin voto).

El adaptador MUST exponer la escritura del voto como un método del puerto que corre dentro de la
transacción ajena (`§puerto-de-conversacion-corre-dentro-de-transaccion-ajena`) y cuyo `UPDATE` lleva
en el mismo `WHERE` la identidad (`id`, `conversation_id`), el predicado de visibilidad D8 contra el
conjunto legible recibido y `answer IS NOT NULL`, devolviendo si afectó una fila
(`answer-feedback §un-turno-no-votable-responde-404-indistinguible`). MUST NOT ejecutar un `UPDATE`
sobre `conversations`.

#### Scenario: el rol de la app no puede reescribir la respuesta ni la procedencia de un turno

- **GIVEN** una conexión como `mobeats_app` con el GUC del dueño y un turno propio
- **WHEN** ejecuta `UPDATE conversation_messages SET answer = 'x' WHERE id = :id`, y luego lo mismo con `source_collection_ids = '{}'`
- **THEN** las dos fallan con permiso denegado (`42501`) y la fila no cambió
- **AND** control positivo: `UPDATE … SET feedback_value = 'up' WHERE id = :id` afecta 1 fila
- _Verificación pytest (integración, como rol `mobeats_app`, mutación obligatoria del GRANT por columna):_ `test_app_role_cannot_update_answer_or_provenance_only_feedback_columns`

#### Scenario: las columnas nacen nulas y con sus CHECK

- **GIVEN** la migración aplicada sobre una base con turnos previos
- **WHEN** se leen los turnos y se inspecciona `pg_constraint`
- **THEN** los tres campos son `NULL` en todos los turnos previos, y existen los tres CHECK descriptos
- _Verificación pytest (integración):_ `test_feedback_migration_adds_nullable_columns_with_checks`

#### Scenario: el UPDATE de feedback lleva identidad, visibilidad y respuesta no nula en un solo WHERE

- **GIVEN** el texto SQL del método de escritura del voto
- **WHEN** se inspecciona
- **THEN** su `WHERE` nombra `id`, `conversation_id`, el predicado de visibilidad compartido y `answer IS NOT NULL`, y el statement no toca `conversations`
- _Verificación pytest (unit):_ `test_set_feedback_sql_carries_identity_visibility_and_non_null_answer`

#### Scenario: el adaptador de feedback no commitea ni setea el GUC

- **GIVEN** el adaptador sobre una conexión espiada
- **WHEN** se ejecuta el método de escritura del voto
- **THEN** no hay `commit`, `rollback` ni `set_config`
- _Verificación pytest:_ `test_conversation_repository_never_commits_or_rollbacks` y `test_conversation_repository_does_not_set_tenant_guc` — tests EXISTENTES, **cobertura ampliada** al método nuevo

---

### Requirement: la-proyeccion-de-detalle-del-turno-incluye-el-feedback

La proyección de detalle de un turno **visible** MUST incluir `feedback`: `{value, comment}` cuando
hay voto, `None` cuando no lo hay. La de un turno **oculto** MUST traer `feedback = None`, anulado en
la propia consulta SQL junto con el resto del contenido. `feedback_updated_at` MUST NOT exponerse.

#### Scenario: un turno oculto no expone su voto

- **GIVEN** un turno votado `down` con comentario cuya procedencia el lector ya no puede leer
- **WHEN** se lee la proyección de detalle
- **THEN** el turno es un marcador oculto con `feedback is None`, y el comentario no aparece en ninguna columna devuelta por la consulta
- _Verificación pytest (integración):_ `test_hidden_turn_projection_nulls_feedback_in_sql`

---

### Requirement: la-copia-al-compartir-no-arrastra-votos

El `INSERT … SELECT` que copia los turnos al compartir MUST listar sus columnas explícitamente y MUST
NOT incluir `feedback_value`, `feedback_comment` ni `feedback_updated_at`: la copia nace sin votos.
Las demás garantías de la copia (`turn_index` verbatim, procedencia verbatim, `answer` nulo copiado
como nulo) no cambian.

#### Scenario: la copia nace con las columnas de feedback nulas

- **GIVEN** una conversación con un turno votado `down` con comentario
- **WHEN** se comparte
- **THEN** el turno copiado tiene las tres columnas de feedback en `NULL`, y el original las conserva
- _Verificación pytest (integración):_ `test_shared_copy_insert_does_not_copy_feedback_columns`

---

### Requirement: el-downgrade-de-la-migracion-de-feedback-pierde-los-votos-y-restaura-el-grant

`downgrade()` de la migración de feedback MUST eliminar las tres columnas y sus CHECK y MUST
restaurar `GRANT UPDATE ON conversation_messages TO mobeats_app` de tabla, dejando el privilegio
como estaba en `a6b7c8d9e0f1`. **Pérdida declarada:** los votos y comentarios se pierden; MUST NOT
volcarse a otro lado. La reversibilidad MUST verificarse bajando a la revisión **explícita**
`a6b7c8d9e0f1` —nunca `-1`— y volviendo a `head`.

#### Scenario: downgrade explícito borra los votos y restaura el UPDATE de tabla

- **GIVEN** la migración aplicada y un turno votado
- **WHEN** `alembic downgrade a6b7c8d9e0f1` y luego `alembic upgrade head`
- **THEN** tras el downgrade las columnas no existen y `has_table_privilege('mobeats_app', 'conversation_messages', 'UPDATE')` es `true`
- **AND** tras volver a head las columnas existen, el turno no tiene voto y el `UPDATE` vuelve a ser sólo por columna
- _Verificación pytest (integración):_ `test_feedback_migration_downgrade_loses_votes_and_restores_the_table_grant`
