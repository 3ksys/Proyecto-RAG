# Delta: conversation-persistence — conversation-hard-delete

> **Idioma.** Español neutro, igual que `openspec/specs/conversation-persistence/spec.md`, por la
> misma razón declarada en la delta de `conversation-endpoints`: el bloque `MODIFIED` reemplaza texto
> normativo español y se mergea dentro de un archivo español al archivar. Keywords RFC 2119,
> encabezados de sección, `GIVEN/WHEN/THEN`, slugs y nombres de test quedan en inglés.
>
> **Modo testing:** integración con testcontainers contra un PostgreSQL real. **El daemon de Docker
> MUST estar arriba** y la corrida MUST usar `KB_REQUIRE_INTEGRATION=1`: sin el daemon los tests se
> auto-saltean y la suite reporta éxito, que es indistinguible de pasar. Verificar el daemon con
> `docker version`, nunca por puertos.
>
> **Base.** Alembic head `f7a8b9c0d1e2`; la migración de este cambio es `a8b9c0d1e2f3`.
>
> **Requirement revisado y NO modificado, con su razón:**
> `puerto-de-conversacion-corre-dentro-de-transaccion-ajena` exige el contrato de ciclo de vida en el
> docstring de "**cada** método" y sus escenarios dicen "cada uno de sus métodos", **sin nombrar
> cantidad**. El método nuevo del puerto queda cubierto sin modificar el bloque: no hay MUST colgado.
>
> **Nombres de test: se extienden, no se renombran — con una excepción argumentada.**
> `test_conversation_select_insert_update_are_granted` y `test_alembic_has_exactly_one_head` conservan
> su nombre. `test_conversation_delete_is_denied_by_grants` **sí** se renombra, y la razón está en el
> requirement `borrado-acotado-por-rls-en-los-dos-ejes-verificado-por-comportamiento`.

## MODIFIED Requirements

### Requirement: dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion

La migración `f7a8b9c0d1e2` (`down_revision = "e6f7a8b9c0d1"`) MUST crear `conversations` y
`conversation_messages` siguiendo la receta de RLS de `20260605_0001_b3c4d5e6f7a8`, en ese orden:
`CREATE TABLE` con `org_id uuid NOT NULL REFERENCES orgs(id)`; las constraints de cierre;
`GRANT SELECT, INSERT, UPDATE ON <tabla> TO mobeats_app`. Luego `ENABLE` **y**
`FORCE ROW LEVEL SECURITY` en las **dos** tablas; y **una política por tabla** con `USING` y
`WITH CHECK` idénticos.

**Estado compuesto vigente del grant.** Sobre esa base, la migración `a8b9c0d1e2f3` amplía el grant en
**exactamente un privilegio**: `GRANT DELETE ON <tabla> TO mobeats_app` en las dos tablas. El
privilegio vigente de `mobeats_app` sobre `conversations` y `conversation_messages` es por lo tanto
`SELECT, INSERT, UPDATE, DELETE`, y **ese estado compuesto es el contrato normativo** de esta
capacidad (detalle en `migracion-a8b9c0d1e2f3-amplia-el-grant-en-un-privilegio-sin-politica-nueva`).

**Nota histórica — por qué el grant empezó angosto.** `f7a8b9c0d1e2` omitió `DELETE` a propósito: el
borrado de conversaciones estaba fuera de alcance con una decisión de producto abierta (soft contra
hard), y que PostgreSQL rechazara el statement era una garantía más fuerte que una convención que
nadie relee. Su propia cláusula de escape decía que "cuando el borrado entre en alcance, el `GRANT` se
amplía en la migración de ese lote, no antes", que es exactamente lo que hizo `a8b9c0d1e2f3` una vez
tomada la decisión de producto (**borrado DURO**, 2026-08-21). Esto es **historia, no normativa
vigente**: ningún requirement de este corpus exige ya la ausencia de `DELETE`. El precedente de test
que se citaba —`tests/integration/test_reconciler_role_policy.py:293-300`,
`test_cannot_delete_or_insert`— sigue siendo válido para el rol del reconciler, que **no** es
`mobeats_app`.

(Previamente: el texto normativo exigía `GRANT SELECT, INSERT, UPDATE … TO mobeats_app` — **sin
`DELETE`** — y declaraba el borrado fuera de alcance con la decisión de producto abierta; esa cláusula
deja el texto normativo y pasa a ser nota histórica.)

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
- _Verificación pytest (existente, sin renombrar — su aserción de `DELETE` pasa de `False` a `True` y
  las otras tres se conservan, así que "concedieron todo por accidente" sigue sin poder pasar):_
  `test_conversation_select_insert_update_are_granted`

## ADDED Requirements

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

**Por qué acá sí se renombra un test pinneado.** El nombre viejo no aparece en ningún requirement de
`openspec/specs/` (sólo en el trail de auditoría de `openspec/changes/archive/`, que es inmutable), así
que el renombre **no cuelga ninguna referencia**; y después de la inversión el nombre viejo sería
directamente **falso**. El control positivo
`test_conversation_select_insert_update_are_granted`, en cambio, **conserva** su nombre y sólo cambia
su aserción de `DELETE`.

**La mina que este cambio activa, y su remedio obligatorio.** El guard vigente ejecuta
`DELETE FROM <tabla>` **sin `WHERE`** bajo los GUC del **propio caller**
(`apps/backend/tests/integration/test_conversations_migration.py:443-462`), y es inocuo hoy sólo
porque la denegación de privilegio aborta el statement. **Concedido el `DELETE`, esa misma línea borra
todas las filas que ese par de GUC posee — y el test pasa igual.** Su propio docstring ya anticipa la
confusión privilegio-contra-RLS, pero no esto. Por lo tanto el guard invertido MUST:

- usar un probe con **GUC ajenos** para la aserción de 0 filas, nunca los propios;
- terminar en **ROLLBACK explícito**, porque ya no hay excepción que aborte la transacción por él;
- MUST NOT ejecutar ningún `DELETE` sin `WHERE` bajo los GUC propios en ninguna parte de la suite.

#### Scenario: otra organización borra cero filas y las filas sobreviven

- **GIVEN** una conversación de `org-B` con turnos, sembrada con el rol dueño
- **AND** una conexión de rol `mobeats_app` con los GUC de `org-A` y un dueño de `org-A`
- **WHEN** se ejecuta `DELETE` sobre esa conversación y sobre sus turnos por sus id exactos
- **THEN** los dos statements son **aceptados** (no hay `permission denied`) y afectan **0 filas**
- **AND** la conversación de `org-B` y sus turnos siguen existiendo
- **AND** la transacción del test termina en **ROLLBACK explícito**
- _Verificación pytest (guard invertido; antes `test_conversation_delete_is_denied_by_grants`):_
  `test_conversation_delete_is_granted_and_filtered_by_rls`

#### Scenario: otro dueño de la misma organización borra cero filas adivinando el id

- **GIVEN** una conversación del dueño B con un turno, en la misma organización que A
- **AND** los GUC seteados con la organización compartida y `app.current_user_sub` del dueño A
- **WHEN** A ejecuta `DELETE` sobre `conversations` y sobre `conversation_messages` usando el
  `conversation_id` y el `message_id` exactos del dueño B
- **THEN** los dos afectan **0 filas** y las filas de B siguen existiendo
- _Verificación pytest:_ `test_owner_a_cannot_delete_owner_b_conversation_or_messages_same_org`

#### Scenario: control positivo — con los GUC propios el borrado afecta exactamente lo propio

- **GIVEN** dos conversaciones del dueño A con dos turnos cada una
- **AND** los GUC propios de A
- **WHEN** A borra una de las dos, hija y después padre
- **THEN** el statement de la hija afecta exactamente **2** filas y el del padre exactamente **1**
- **AND** la conversación hermana y sus dos turnos siguen existiendo
- _Verificación pytest:_ `test_own_delete_removes_exactly_the_owned_rows`

#### Scenario: el guard invertido no destruye las filas que sembró

- **GIVEN** las filas sembradas por el guard invertido antes de que corra
- **WHEN** el guard termina
- **THEN** todas esas filas siguen existiendo
- _Verificación pytest:_ `test_inverted_delete_guard_rolls_back_and_leaves_seeded_rows_intact`
- _Nota:_ este escenario es el que falla si alguien deja un `DELETE` sin `WHERE` corriendo bajo los
  GUC propios, que es exactamente la mina que el `GRANT DELETE` activa

---

### Requirement: el-eje-de-proyecto-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene

`conversation_messages` MUST seguir **sin** columna `project_id` y sin FK a `projects`: hereda el
proyecto a través de su FK compuesta `(conversation_id, org_id, owner_sub)`, y la ausencia es
deliberada (`…/postgres/versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py:69`). Este cambio
MUST NOT agregar esa columna.

**Consecuencia normativa que este cambio vuelve crítica:** las políticas de RLS cierran **dos** ejes
(`org_id` y `owner_sub`); el **eje de proyecto no está cubierto por RLS en ninguna de las dos
tablas**. Por lo tanto **ningún statement destructivo filtrado sólo por `conversation_id` puede estar
acotado por proyecto**, y el eje de proyecto MUST cerrarse **antes** de cualquier destrucción, en la
compuerta sobre `conversations` especificada por
`conversation-endpoints/compuerta-de-tres-ejes-con-for-update-antes-de-cualquier-statement-destructivo`.

El `UNIQUE (conversation_id, turn_index)` vigente **ya sirve** el predicado `conversation_id` del
borrado de la hija: este cambio MUST NOT agregar ningún índice para el borrado.

#### Scenario: la tabla hija sigue sin columna project_id

- **GIVEN** las columnas de `conversation_messages` después de este cambio
- **WHEN** se enumeran
- **THEN** no existe ninguna columna `project_id`
- **AND** la FK hacia `conversations` sigue siendo exactamente
  `(conversation_id, org_id, owner_sub)`
- _Verificación pytest:_ `test_conversation_messages_still_has_no_project_id_column`

#### Scenario: un borrado de turnos por conversation_id no está acotado por proyecto

- **GIVEN** una conversación propia en `proj-1` con **tres** turnos, y los GUC propios del dueño
- **WHEN** se ejecuta `DELETE FROM conversation_messages WHERE conversation_id = <id>` **sin**
  compuerta previa, con la intención puesta en otro proyecto
- **THEN** el statement afecta los **tres** turnos igual: RLS no lo detiene, porque el proyecto no es
  uno de sus ejes
- **AND** el test MUST terminar en **ROLLBACK explícito**, sin commitear la destrucción
- _Verificación pytest:_ `test_child_delete_by_conversation_id_is_not_project_scoped`
- _Nota:_ este escenario existe para **fijar el peligro**, no para bendecirlo: es la prueba de por qué
  la compuerta de tres ejes es obligatoria y por qué un futuro "simplificar a dos statements" es una
  regresión de pérdida de datos, no un refactor
