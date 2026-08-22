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
>   misma persona. Fija el índice `(org_id, owner_sub, project_id, updated_at DESC)`.
> - **Q3 — pérdida de datos en el rollback: aceptada y declarada.** `downgrade()` NO vuelca a CSV.
>   Razón: la capacidad es nueva y no hay dato previo que preservar; un volcado agregaría superficie
>   real de DDL/DML a la migración y a su test de reversibilidad por valor cero.
> - **Q4 — turnos fallidos: se persisten con `answer` NULL.** Un turno visiblemente fallido que el
>   usuario puede reintentar es mejor que perderlo en silencio, que es exactamente lo que pasa hoy.
>   Por eso la columna es nullable.
> - **Q5 — sin techo de turnos en este lote.** El detalle se acota con `limit` y un máximo duro; la
>   paginación por cursor queda diferida con esa razón registrada.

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
`OrgId/ProjectId/SourceId/ChunkId/UserId`: dataclass frozen con `value: str`, guarda de no-vacío en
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
entidad. La angostura no es estilo: es precedente de seguridad vivo — `ActiveSourceRef` omite
`config` a propósito porque puede llevar un `api_key`
(`test_failed_source_row_carries_error_at_index5_and_hides_config_api_key`).

Aplicado a una conversación, la proyección de listado MUST exponer exactamente `id`, `title`,
`updated_at` y `message_count`, y MUST NOT exponer:

| Campo excluido | Por qué |
|---|---|
| `owner_sub` | Es el identificador de sujeto del IdP: identifica a una persona a través de sistemas. Publicarlo en un payload de listado convierte una identidad interna en dato visible por el cliente sin ninguna necesidad de producto — la UI no filtra por dueño, no puede ver lo ajeno |
| `org_id` | Identificador de tenant. El mismo criterio que ya fija `contrato-completo-post-query-json-schema`: viene del claim, no vuelve en la respuesta |
| `question` / `answer` | El listado necesita el título, no la transcripción. Devolver los cuerpos pondría el contenido completo de todas las conversaciones en la respuesta de una lista |

La proyección de detalle MUST exponer el turno (`id`, `turn_index`, `question`, `answer`,
`confidence`, `retrieval_agreement`, `sources`, `usage`, `created_at`) y MUST NOT exponer `owner_sub`
ni `org_id` tampoco.

#### Scenario: la proyección de listado expone exactamente cuatro campos

- **GIVEN** la dataclass de proyección de listado del puerto
- **WHEN** se enumeran sus campos
- **THEN** el conjunto es exactamente `{id, title, updated_at, message_count}`
- _Verificación pytest:_ `test_conversation_list_item_exposes_only_id_title_updated_at_message_count`

#### Scenario: ninguna proyección expone owner_sub ni org_id

- **GIVEN** todas las dataclasses de proyección del puerto de conversación
- **WHEN** se enumeran sus campos
- **THEN** ninguna declara `owner_sub` ni `org_id`
- _Verificación pytest:_ `test_conversation_projections_never_expose_owner_sub_or_org_id`

#### Scenario: las proyecciones son inmutables

- **GIVEN** una instancia de cada dataclass de proyección
- **WHEN** se intenta reasignar un campo
- **THEN** lanza `dataclasses.FrozenInstanceError`
- _Verificación pytest:_ `test_conversation_projections_are_frozen`

---

### Requirement: dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion

La migración `f7a8b9c0d1e2` (`down_revision = "e6f7a8b9c0d1"`) MUST crear `conversations` y
`conversation_messages` siguiendo la receta de RLS de `20260605_0001_b3c4d5e6f7a8`, en ese orden:
`CREATE TABLE` con `org_id uuid NOT NULL REFERENCES orgs(id)`; las constraints de cierre; `GRANT
SELECT, INSERT, UPDATE ON <tabla> TO mobeats_app` — sin `DELETE` en esta migración (ver nota
histórica abajo); luego `ENABLE` **y** `FORCE ROW LEVEL SECURITY` en las **dos** tablas; y
**una política por tabla** con `USING` y `WITH CHECK` idénticos.

**Nota histórica — por qué el grant empezó angosto.** `f7a8b9c0d1e2` omitió `DELETE` a propósito: el
borrado de conversaciones estaba fuera de alcance con una decisión de producto abierta (soft contra
hard), y que PostgreSQL rechazara el statement era una garantía más fuerte que una convención. Su
propia cláusula de escape decía que "cuando el borrado entre en alcance, el `GRANT` se amplía en la
migración de ese lote, no antes", que es exactamente lo que hizo `a8b9c0d1e2f3` una vez tomada la
decisión de producto (**borrado DURO**, 2026-08-21). Esto es **historia, no normativa vigente**: ningún
requirement de este corpus exige ya la ausencia de `DELETE`.

**Estado compuesto vigente del grant.** Sobre esa base, la migración `a8b9c0d1e2f3` amplía el grant en
**exactamente un privilegio**: `GRANT DELETE ON <tabla> TO mobeats_app` en las dos tablas. El
privilegio vigente de `mobeats_app` sobre `conversations` y `conversation_messages` es por lo tanto
`SELECT, INSERT, UPDATE, DELETE`, y **ese estado compuesto es el contrato normativo** de esta
capacidad (detalle en `migracion-a8b9c0d1e2f3-amplia-el-grant-en-un-privilegio-sin-politica-nueva`).

Las dos políticas MUST combinar los **dos ejes** — organización y persona — y cada término MUST ir
envuelto en `NULLIF(current_setting(..., true), '')`:

```sql
USING      (org_id = NULLIF(current_setting('app.current_org_id',  true), '')::uuid
        AND owner_sub = NULLIF(current_setting('app.current_user_sub', true), ''))
WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id',  true), '')::uuid
        AND owner_sub = NULLIF(current_setting('app.current_user_sub', true), ''))
```

El `NULLIF` de `owner_sub` **no** es defensa contra un cast que revienta —`text` no necesita cast—:
es que tras el reset de `SET LOCAL` en una conexión de pool el GUC devuelve **string vacío, no
NULL** (`20260603_0001:170-177`), y `owner_sub = ''` haría *match* con una fila cuyo dueño sea
literalmente la cadena vacía, mientras `owner_sub = NULL` es falso para todas. El `WITH CHECK` es lo
que impide **insertar** una conversación con dueño ajeno.

`conversation_messages` MUST llevar `owner_sub text NOT NULL` desnormalizado. Sin esa columna la
política de la hija sólo podría comprobar `org_id`, y un miembro de la misma organización podría
leer los turnos ajenos adivinando un id.

`conversations` MUST llevar `CHECK (owner_sub <> '')` y el índice
`(org_id, owner_sub, project_id, updated_at DESC)` — la tupla exacta de la consulta de listado, con
el proyecto dentro de la llave porque el aislamiento es por persona **y** por proyecto (Q2).

#### Scenario: RLS habilitada y forzada en las dos tablas

- **GIVEN** un PostgreSQL con la migración `f7a8b9c0d1e2` aplicada
- **WHEN** se consulta `pg_class` por `conversations` y `conversation_messages`
- **THEN** las dos tienen `relrowsecurity` y `relforcerowsecurity` en `true`
- _Verificación pytest:_ `test_rls_enabled_and_forced_on_conversation_tables`

#### Scenario: las dos políticas nombran los dos GUC con NULLIF

- **GIVEN** las definiciones de política en `pg_policies` para las dos tablas
- **WHEN** se inspecciona `qual` y `with_check` de cada una
- **THEN** las cuatro expresiones referencian `app.current_org_id` y `app.current_user_sub`
- **AND** cada `current_setting(...)` aparece envuelto en `NULLIF(..., '')`
- _Verificación pytest:_ `test_conversation_policies_reference_both_gucs_with_nullif`

#### Scenario: la política de la tabla hija incluye el término owner_sub

- **GIVEN** la política de `conversation_messages` en `pg_policies`
- **WHEN** se inspeccionan `qual` y `with_check`
- **THEN** las dos contienen el término sobre `owner_sub`, no sólo el de `org_id`
- _Verificación pytest:_ `test_conversation_messages_policy_includes_owner_sub_term`

#### Scenario: el índice de actividad existe con las columnas esperadas

- **GIVEN** los índices de `conversations`
- **WHEN** se inspecciona la definición del índice de listado
- **THEN** cubre `(org_id, owner_sub, project_id, updated_at DESC)` en ese orden
- _Verificación pytest:_ `test_conversations_activity_index_covers_org_owner_project_updated_at`

#### Scenario: el grant compuesto de las dos tablas incluye DELETE

- **GIVEN** un PostgreSQL con las migraciones aplicadas hasta `a8b9c0d1e2f3`
- **WHEN** se consulta `has_table_privilege('mobeats_app', <tabla>, <privilegio>)` para `SELECT`,
  `INSERT`, `UPDATE` y `DELETE` en las dos tablas
- **THEN** los cuatro son `true` en las dos tablas
- _Verificación pytest (existente, sin renombrar):_ `test_conversation_select_insert_update_are_granted`

---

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
  `app.current_user_sub` del dueño A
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

### Requirement: el-eje-de-proyecto-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene

`conversation_messages` no tiene columna `project_id`. El aislamiento de proyecto (Q2) no es un
problema que RLS debe resolver: el eje de proyecto no es un atributo de la fila (cada turno
pertenece a UNA conversación, y esa conversación pertenece a UN proyecto), así que no hay proyección
de (`org_id`, `owner_sub`, `project_id`) en la tabla hija. **El eje de proyecto es cerrado en la
compuerta del borrado, no en la política.** Esto hace que un `DELETE` de turnos por solo
`conversation_id` nunca puede aplicar el filtro de `project_id`. Así, el orden de operaciones tiene
consecuencias: si el `project_id` errado llega a un `DELETE` sin compuerta previa, los turnos
desaparecen aunque la FK no matchee un proyecto.

#### Scenario: un turno sin project_id es imposible por la FK compuesta

- **GIVEN** la definición de FK en `conversation_messages`
- **WHEN** se inspecciona sus columnas
- **THEN** son exactamente `(conversation_id, org_id, owner_sub)` — **no incluye `project_id`**
- _Verificación pytest:_ `test_conversation_messages_still_has_no_project_id_column`

#### Scenario: borrado de turnos por conversation_id errada (pero válida en otro proyecto) no es acotado por RLS

- **GIVEN** una conversación en `proj-1` con un turno
- **AND** otra conversación en `proj-2` con el mismo `conversation_id` en otro ciclo de UUID
  (imposible bajo UUID v4 + guarded, pero conceptualmente: "¿qué pasa si...?")
- **AND** una conexión intentando borrar por `conversation_id` solo
- **WHEN** se ejecuta un `DELETE FROM conversation_messages WHERE conversation_id = :id` bajo los
  GUC de `proj-2`
- **THEN** puede afectar filas de ambos proyectos si no hay una compuerta
- **AND** **explicit ROLLBACK** cierra la transacción
- **Precisión:** Este escenario es una caracterización de la arquitectura bajo la siguiente
  suposición: `UUID v4` genera IDs únicos globales con probabilidad ~1, así que nunca se manifiesta
  en vivo. Persiste como MUST porque la ausencia de `project_id` en la hija es deliberada.
- _Verificación pytest:_ `test_child_delete_by_conversation_id_is_not_project_scoped`

---

### Requirement: aislamiento-por-organizacion-y-por-persona-verificado-por-comportamiento

El aislamiento MUST verificarse por **comportamiento** contra un PostgreSQL real (precedentes
`tests/integration/test_chunks_persistence_rls.py` y `tests/integration/test_list_sources_rls.py`),
no sólo inspeccionando el texto de la política. Los cuatro negativos MUST existir:

1. Organización A no ve las conversaciones de organización B.
2. **Dentro de la misma organización**, el dueño A no ve la conversación del dueño B.
3. Un INSERT con `owner_sub` ajeno es rechazado por `WITH CHECK`.
4. GUC de usuario ausente o vacío ⇒ **0 filas y ningún error**: RLS es contención y fail-closed en
   RLS significa cero filas, nunca un 500. El fallo ruidoso vive en el borde, no en la política
   (ver `guarda-de-sub-vacio-en-el-borde` en `conversation-endpoints`).

El escenario 2 es el que **falla si la política de la hija pierde el término `owner_sub`**: usa un
`conversation_id` y un `message_id` conocidos —el caso "adivinar el id"— y afirma 0 filas.

#### Scenario: organización A no ve las conversaciones de organización B

- **GIVEN** conversaciones y turnos de `org-B` persistidos
- **AND** una conexión de rol `mobeats_app` con los GUC de `org-A` y un dueño de `org-A`
- **WHEN** se listan conversaciones y turnos
- **THEN** no aparece ninguna fila de `org-B`
- _Verificación pytest:_ `test_conversations_rls_isolates_orgs`

#### Scenario: dentro de la misma organización el dueño A no ve lo del dueño B

- **GIVEN** una conversación del dueño B con un turno, en la misma organización que A
- **AND** los GUC seteados con `app.current_org_id` de la organización compartida y
  `app.current_user_sub` del dueño A
- **WHEN** A hace `SELECT` sobre `conversations` y sobre `conversation_messages` usando el
  `conversation_id` y el `message_id` exactos del dueño B (caso "adivinar el id")
- **THEN** las dos consultas devuelven 0 filas
- _Verificación pytest:_ `test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org`

#### Scenario: insertar con dueño ajeno es rechazado por WITH CHECK

- **GIVEN** los GUC seteados con el dueño A
- **WHEN** se intenta insertar una conversación con `owner_sub` del dueño B
- **THEN** PostgreSQL rechaza la escritura por violación de política
- **AND** el mismo rechazo ocurre al intentar insertar un turno con `owner_sub` ajeno
- _Verificación pytest:_ `test_insert_with_foreign_owner_sub_rejected_by_with_check`

#### Scenario: GUC de usuario ausente devuelve 0 filas y ningún error

- **GIVEN** conversaciones persistidas por el dueño A
- **AND** una conexión de rol `mobeats_app` con `app.current_org_id` seteado y
  `app.current_user_sub` **nunca** seteado
- **WHEN** se listan conversaciones y turnos
- **THEN** las dos consultas devuelven 0 filas
- **AND** ninguna levanta excepción
- _Verificación pytest:_ `test_conversations_without_user_sub_guc_returns_zero_rows_not_error`

#### Scenario: GUC de usuario en string vacío devuelve 0 filas

- **GIVEN** una conversación cuyo `owner_sub` es un `sub` real
- **AND** `app.current_user_sub` seteado explícitamente en `''` (el valor que devuelve el GUC tras el
  reset de `SET LOCAL` en una conexión de pool)
- **WHEN** se listan conversaciones
- **THEN** devuelve 0 filas y ninguna excepción
- _Verificación pytest:_ `test_conversations_with_empty_user_sub_guc_returns_zero_rows`

---

### Requirement: fk-compuesta-de-tres-columnas-cierra-los-dos-ejes

`conversations` MUST declarar `UNIQUE (id, org_id, owner_sub)` —la tupla exacta que la hija
referencia— y `FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)`.
`conversation_messages` MUST declarar
`FOREIGN KEY (conversation_id, org_id, owner_sub) REFERENCES conversations(id, org_id, owner_sub)`.

**Una sola constraint cierra los dos ejes**, y la validación de FK **no** está sujeta a RLS — es
exactamente el mecanismo que cierra R3/R7 en `20260605_0001:19-20,76-80` y que ya está fijado por
`test_foreign_key_composite_prevents_cross_tenant_chunk`. Es también lo que hace imposible que la
desnormalización de `owner_sub` en la hija derive en inconsistencia padre/hija.

#### Scenario: la FK de la tabla hija tiene exactamente tres columnas

- **GIVEN** las constraints de `conversation_messages`
- **WHEN** se inspecciona la foreign key hacia `conversations`
- **THEN** sus columnas son exactamente `(conversation_id, org_id, owner_sub)` y referencia
  `conversations(id, org_id, owner_sub)`
- _Verificación pytest:_ `test_conversation_messages_composite_fk_has_three_columns`

#### Scenario: un turno con dueño distinto al de su conversación es imposible

- **GIVEN** una conversación del dueño A
- **WHEN** se intenta insertar un turno con ese `conversation_id` y `org_id` pero con `owner_sub`
  del dueño B
- **THEN** PostgreSQL rechaza la escritura por violación de foreign key
- _Verificación pytest:_ `test_composite_fk_prevents_message_with_foreign_owner_sub`

#### Scenario: un turno cross-tenant es imposible aun con el id correcto

- **GIVEN** una conversación de `org-A`
- **WHEN** se intenta insertar un turno con ese `conversation_id` y `org_id` de `org-B`
- **THEN** PostgreSQL rechaza la escritura por violación de foreign key
- _Verificación pytest:_ `test_composite_fk_prevents_cross_tenant_message`

#### Scenario: turn_index es único por conversación

- **GIVEN** una conversación con un turno en `turn_index = 0`
- **WHEN** se intenta insertar otro turno con `turn_index = 0` en la misma conversación
- **THEN** PostgreSQL rechaza la escritura por violación de la constraint única
  `(conversation_id, turn_index)`
- _Verificación pytest:_ `test_duplicate_turn_index_rejected_by_unique_constraint`

---

### Requirement: guc-app-current-user-sub-aterriza-con-politica-que-lo-consume

`set_tenant_guc` MUST setear un **tercer** GUC, `app.current_user_sub`, tomado de `claims.sub`, con
`set_config(..., true)` (semántica `SET LOCAL`). MUST NOT usarse un `SET` global: con pool de
conexiones la request siguiente heredaría la identidad de la anterior — la misma clase de fuga
(R7) que `test_guc_does_not_leak_across_pooled_connections` custodia para `app.current_org_id`.
El valor MUST pasarse como parámetro bindeado, nunca interpolado.

**Un GUC nuevo aterriza SÓLO con una política que lo consume (D7).** El repo tiene un precedente
cautelar: `app.current_project_ids` se setea en cada request (`tenant_guc.py:38,59-62`) y
**ninguna política lo consume** — es decorativo. Para que `app.current_user_sub` no corra la misma
suerte, la política que lo consume MUST viajar en la **misma migración** que la columna, y MUST
existir un test negativo que falla si esa política se cae o pierde su término.

Agregar un tercer GUC es aditivo: `rls-multitenancy:124` dice "el `org_id` y **opcionalmente** los
`project_ids`", y ningún requirement de `guc-runtime-wiring` enumera el conjunto cerrado de GUCs.

#### Scenario: set_tenant_guc setea el tercer GUC con semántica SET LOCAL

- **GIVEN** unos `Claims` verificados con `sub`, `org_id` y `project_ids`
- **WHEN** se invoca `set_tenant_guc(conn, claims)`
- **THEN** `current_setting('app.current_user_sub', true)` devuelve el `sub` de los claims
- **AND** el statement usa `set_config(..., true)` con el valor bindeado, no un `SET` global ni
  interpolación de string
- _Verificación pytest:_ `test_set_tenant_guc_sets_current_user_sub_as_set_local`

#### Scenario: el GUC de usuario no se filtra entre conexiones de pool

- **GIVEN** una transacción que setea `app.current_user_sub` para el dueño A y termina
- **WHEN** una transacción siguiente reusa la conexión física del pool sin setear el GUC
- **THEN** `current_setting('app.current_user_sub', true)` no devuelve el `sub` del dueño A
- **AND** una consulta de conversaciones devuelve 0 filas
- _Verificación pytest:_ `test_user_sub_guc_does_not_leak_across_pooled_connections`

#### Scenario: el GUC nuevo no queda decorativo

- **GIVEN** el catálogo de políticas después de la migración
- **WHEN** se buscan políticas cuyo `qual` o `with_check` referencie `app.current_user_sub`
- **THEN** hay al menos una, y cubre las dos tablas de conversación
- **AND** el test falla si la política se elimina, quedando el GUC sin consumidor
- _Verificación pytest:_ `test_current_user_sub_guc_is_consumed_by_at_least_one_policy`

---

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
