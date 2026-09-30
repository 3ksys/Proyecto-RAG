# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`. Diseño autoritativo:
`openspec/changes/drive-sync-aislar-cambio-y-alertar/design.md` (D7–D10).

- **ADDED** `la-bitacora-publica-la-salud-de-las-corridas-de-corpus`: mismo molde que
  `la-bitacora-publica-la-frecuencia-del-sincronizador`, que agregó `sync_schedule` sin tocar
  `get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset`.
- **ADDED** `la-linea-de-auditoria-de-cambio-de-rol-tiene-una-sola-forma-para-sus-tres-origenes`: fija la
  excepción del actor para `via=bootstrap_cli`. No se modifica `put-users-admin-cambia-el-tipo-de-sujeto`:
  su "MUST llevar el actor" gobierna `via=put_admin_role`, donde sigue siendo verdad.

## ADDED Requirements

### Requirement: la-bitacora-publica-la-salud-de-las-corridas-de-corpus

La respuesta de `GET /drive-sync-events` MUST llevar `run_health`: una **lista** con **una entrada por
cada `drive_id` distinto** entre las colecciones autorizadas de la selección, ordenada por `drive_id`.
Cada entrada MUST llevar:

| Campo | Contenido |
|---|---|
| `drive_id`, `collection_ids` | la unidad y las colecciones de la selección que cubre |
| `consecutive_failures`, `failing_since` | corridas de corpus `failed` posteriores a la última `ok`, y el inicio de la más vieja (`null` sin racha) |
| `last_error_code` | la clase del error de la última corrida, o `null`; **nunca** texto crudo |
| `last_run_id`, `last_run_at`, `last_outcome` | la última corrida `ok` o `failed` de esa unidad; `last_outcome` ∈ {`ok`, `failed`} |
| `held_runs`, `cursor_held_since` | corridas de corpus `ok` que **empezaron** después de la última vez que el cursor avanzó, y ese instante (`drive_sync_cursor.last_drained_at`, o `created_at` si nunca drenó); sin fila de cursor, `0` y `null` |
| `failures_alerting` | `consecutive_failures ≥ 2` (`CONSECUTIVE_FAILURES_ALERT_THRESHOLD`) |
| `held_alerting` | `held_runs ≥ 4` (`CURSOR_HELD_ALERT_RUNS`, ≈1 h con el cron de 15 min) |
| `alerting` | `failures_alerting` **o** `held_alerting` |

Los tres booleanos se calculan en el servidor desde las mismas constantes que usa el worker; la
pantalla lee cada causa por separado y MUST NOT comparar un conteo contra un número propio.

- Las corridas `skipped_locked` y `deferred` MUST NOT contar en la racha ni reiniciarla.
- `held_runs` MUST contar sólo corridas `kind = 'corpus'` con resultado `ok` y `started_at` estrictamente
  posterior a `cursor_held_since`: la corrida que avanza el cursor escribe `last_drained_at = now()`, que
  en Postgres es el inicio de la transacción que toma el lock del cursor, posterior a su propio
  `started_at`, y no se cuenta (residuo de reloj mixto declarado en
  `drive-sync §la-corrida-de-corpus-avisa-cuando-el-cursor-queda-retenido`). Las `skipped_locked`, `deferred`,
  `failed` e `initial` MUST NOT contar.
- La lectura del cursor MUST nombrar la org del GUC: el rol de barrido lee `drive_sync_cursor`
  cross-tenant por diseño (policy `drive_sync_read_cursors`, `USING (true)`), así que RLS sola no la
  acota para ese rol.
- Una unidad sin ninguna corrida de corpus `ok` o `failed` MUST NOT tener entrada; sin ninguna, la
  lista MUST ser vacía.
- `run_health` MUST calcularse sobre el conjunto que devolvió la autorización, **igual** con `before`,
  con filtro por archivo y con `unattributed`: describe la unidad, no la página.
- Mismo gate (`require_admin_subject_many()`), ninguna clave de permiso nueva y ningún grant nuevo; el
  aislamiento por org lo da RLS.
- MUST ser **una** lectura adicional por request, y MUST recorrer el índice parcial de corridas de corpus.

#### Scenario: el listado lleva run_health de la selección autorizada

- **GIVEN** una selección autorizada de dos colecciones de la misma unidad con corridas de corpus
- **WHEN** `GET /drive-sync-events`
- **THEN** `run_health` tiene una entrada con esa unidad y los dos `collection_ids`
- _Verificación pytest:_ `test_the_listing_carries_run_health_for_the_authorized_selection` — **a crear** (`test_drive_sync_events_endpoint.py`)

#### Scenario: run_health no depende de la página, el filtro ni el bucket

- **GIVEN** la misma selección
- **WHEN** se pide con `before`, con filtro por archivo y con `unattributed=true`
- **THEN** `run_health` es el mismo en los tres casos
- _Verificación pytest:_ `test_run_health_is_present_on_older_pages_file_filters_and_the_bucket` — **a crear**

#### Scenario: alerting sigue al umbral compartido

- **GIVEN** entradas con una y con dos corridas fallidas seguidas
- **WHEN** se serializan
- **THEN** `alerting` es falso con una y verdadero con dos
- _Verificación pytest:_ `test_run_health_alerting_follows_the_shared_threshold` — **a crear**

#### Scenario: un cursor retenido alerta por su cuenta desde la cuarta corrida

- **GIVEN** entradas con 3 y con 4 corridas `ok` retenidas, con y sin racha de fallas
- **WHEN** se serializan
- **THEN** `held_alerting` es falso con 3 y verdadero con 4, `failures_alerting` sigue a la racha, y
  `alerting` es verdadero con cualquiera de las dos causas
- _Verificación pytest:_ `test_run_health_alerting_is_either_cause_with_its_own_threshold` — **creado** (corrección RESILIENCE-001, `test_drive_sync_events_endpoint.py`, mutación exigida)

#### Scenario: held_runs cuenta sólo las corridas ok de corpus posteriores al último avance

- **GIVEN** un cursor que avanzó y, después, corridas `ok`, `skipped_locked`, `deferred`, `failed`, `ok` y una `initial` `ok`
- **WHEN** se lee `run_health`
- **THEN** `held_runs` es 2 y `cursor_held_since` es el `last_drained_at`
- _Verificación pytest:_ `test_held_runs_count_only_ok_corpus_runs_after_the_last_drain` — **creado** (`tests/integration/test_drive_sync_run_health.py`, mutación exigida)

#### Scenario: held_runs vuelve a cero cuando una corrida avanza el cursor

- **GIVEN** cuatro corridas `ok` y un `last_drained_at` igual al inicio de la última
- **WHEN** se lee `run_health`
- **THEN** `held_runs` es 0: la comparación es estricta
- _Verificación pytest:_ `test_held_runs_reset_when_a_run_advances_the_cursor` — **creado**

#### Scenario: sin cursor no hay nada retenido

- **GIVEN** corridas `ok` de una unidad sin fila de cursor
- **WHEN** se lee `run_health`
- **THEN** `held_runs` es 0 y `cursor_held_since` es `null`
- _Verificación pytest:_ `test_held_runs_is_zero_without_a_cursor` — **creado**

#### Scenario: un cursor que nunca drenó cuenta desde su creación

- **GIVEN** un cursor con `last_drained_at` nulo y cuatro corridas `ok`
- **WHEN** se lee `run_health`
- **THEN** `held_runs` es 4 y `cursor_held_since` es el `created_at` del cursor
- _Verificación pytest:_ `test_a_never_drained_cursor_is_held_since_its_creation` — **creado**

#### Scenario: el cursor leído es el de la propia org, también para el rol de barrido

- **GIVEN** dos orgs con cursor sobre el mismo `drive_id`
- **WHEN** leen la API (rol de app) y el worker (rol de barrido)
- **THEN** las dos leen el cursor de su org y el SQL devuelve una sola fila
- _Verificación pytest:_ `test_held_runs_read_the_own_org_cursor_for_both_roles` — **creado** (mutación exigida sobre el predicado de org)

#### Scenario: la racha cuenta las fallidas desde la última ok

- **GIVEN** corridas `ok`, `failed`, `failed` en ese orden
- **WHEN** se lee `run_health`
- **THEN** `consecutive_failures` es 2 y `failing_since` es el inicio de la primera fallida
- _Verificación pytest:_ `test_run_health_counts_failed_runs_since_the_latest_ok` — **a crear** (`tests/integration/test_drive_sync_run_health.py`)

#### Scenario: una corrida con lock tomado no corta la racha

- **GIVEN** corridas `failed`, `skipped_locked`, `failed`
- **WHEN** se lee `run_health`
- **THEN** `consecutive_failures` es 2
- _Verificación pytest:_ `test_run_health_ignores_skipped_locked_runs_in_the_streak` — **a crear** (mutación exigida)

#### Scenario: una corrida ok reinicia la racha

- **GIVEN** corridas `failed`, `failed`, `ok`
- **WHEN** se lee `run_health`
- **THEN** `consecutive_failures` es 0 y `last_outcome` es `ok`
- _Verificación pytest:_ `test_run_health_resets_after_an_ok_run` — **a crear**

#### Scenario: una entrada por unidad con sus colecciones

- **GIVEN** tres colecciones seleccionadas, dos de la unidad A y una de la B
- **WHEN** se lee `run_health`
- **THEN** hay dos entradas, cada una con sus `collection_ids`
- _Verificación pytest:_ `test_run_health_is_one_entry_per_drive_with_its_collections` — **a crear**

#### Scenario: una unidad sin corridas de corpus no tiene entrada

- **GIVEN** una colección seleccionada cuya unidad nunca corrió
- **WHEN** se lee `run_health`
- **THEN** no hay entrada para esa unidad
- _Verificación pytest:_ `test_run_health_omits_drives_without_corpus_runs` — **a crear**

#### Scenario: run_health no sale de la org

- **GIVEN** otra org con corridas fallidas sobre el mismo `drive_id`
- **WHEN** se lee `run_health` bajo el GUC de la primera
- **THEN** sus corridas no cuentan
- _Verificación pytest:_ `test_run_health_is_tenant_scoped` — **a crear**

#### Scenario: la lectura recorre el índice parcial

- **GIVEN** el mismo SQL compuesto que ejecuta la lectura
- **WHEN** se lo mide con `EXPLAIN`
- **THEN** el plan usa el índice parcial de corridas de corpus
- _Verificación pytest:_ `test_run_health_query_uses_the_partial_corpus_index` — **a crear**

#### Scenario: los campos del cable coinciden con el esquema de Python

- **GIVEN** el esquema de Python de la entrada y la interfaz TypeScript
- **WHEN** el test de contrato los compara
- **THEN** los campos son exactamente los mismos
- _Verificación vitest:_ `test_drive_sync_run_health_fields_match_the_python_schema` — **a crear** (`driveSyncEventsWireContract.test.ts`)

### Requirement: la-linea-de-auditoria-de-cambio-de-rol-tiene-una-sola-forma-para-sus-tres-origenes

La línea `admin_role_changed` (INFO, `mobeats_kb.audit`, después del commit) MUST tener **una sola
forma** para sus tres orígenes —`via=put_admin_role`, `via=post_users` y `via=bootstrap_cli`— con
organización, actor, objetivo, tipo anterior y posterior, Nivel y Sub-área anteriores, y sólo
identificadores. El tipo anterior de una fila recién creada MUST ser `absent`.

**El actor.** En `put_admin_role` y `post_users` el actor MUST ser el id del llamante autenticado.
**Única excepción:** con `via=bootstrap_cli` no hay sujeto autenticado, y la línea MUST decir
`actor_id=none`. MUST NOT fabricarse un actor —ni el id del objetivo ni un usuario de sistema— y
ningún otro origen MUST emitir `actor_id=none`.

**El piso de revocación** de los tres escritores MUST ser el mismo: el segundo entero siguiente del
reloj de la app.

#### Scenario: la línea representa absent, none y bootstrap_cli

- **GIVEN** el formateador de la línea de auditoría
- **WHEN** recibe una fila creada, sin actor y con `via=bootstrap_cli`
- **THEN** la línea dice `before_is_admin=absent`, `actor_id=none` y `via=bootstrap_cli`
- _Verificación pytest:_ `test_audit_line_renders_absent_none_and_bootstrap_cli` — **a crear** (`tests/unit/services/test_admin_role_audit.py`)

#### Scenario: el piso compartido es el segundo entero siguiente

- **GIVEN** el reloj de la app congelado en un instante con fracción
- **WHEN** se calcula el piso
- **THEN** es el segundo siguiente, con fracción cero
- _Verificación pytest:_ `test_revocation_floor_is_the_next_whole_second` — **a crear**
- _Verificación pytest:_ `test_put_admin_role_floor_is_the_next_whole_second` — **EXISTENTE**, cambia sólo el punto de monkeypatch del reloj

#### Scenario: los orígenes de la API siguen nombrando al actor

- **GIVEN** el logging real configurado
- **WHEN** un Admin promueve a un Miembro
- **THEN** la línea lleva su id como actor y `via=put_admin_role`
- _Verificación pytest:_ `test_admin_role_change_emits_one_audit_line_after_commit` — **EXISTENTE**, sin cambios
