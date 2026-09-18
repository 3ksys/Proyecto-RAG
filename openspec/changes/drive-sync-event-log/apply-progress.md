# apply-progress: drive-sync-event-log

**Modo**: Strict TDD (`openspec/config.yaml` → `strict_tdd: true`).
**Rama**: `feat/drive-sync-event-log`, creada desde `origin/dev` actualizado (`2dadc79`).
**Alcance de este lote**: **Clúster 1** completo (1.1 – 1.7). Ningún otro clúster tocado.
**Entrega**: un solo PR con `size:exception` declarada (decisión del usuario registrada en el brief
del orquestador). Este lote aporta **770 líneas autoradas** sobre `apps/` (5 archivos, 0 borrados).

---

## Unidades y evidencia

### 1.1 + 1.2 + 1.3 — Vocabulario Python y guard de import-time

| | |
|---|---|
| **Comando dirigido** | `uv run pytest tests/unit/services/test_drive_sync_events.py -q --no-cov` (desde `apps/backend`) |
| **RED observado (1.1)** | `EXIT=2` — `ImportError: cannot import name 'drive_sync_events' from 'mobeats_kb.application.services'`. Es el rojo que la tarea declara ("el test falla porque el módulo no existe") |
| **GREEN** | `EXIT=0` — `8 passed in 4.65s` |
| **RED de 1.3, por mutación** | ver tabla de mutantes abajo: los tres murieron **por aserción** (`rc == 1`, `FAILED`, `Failed: DID NOT RAISE <class 'RuntimeError'>`), nunca por error de colección (`rc == 2`) |
| **Runtime harness** | **N/A justificado**: el módulo es una declaración pura sin I/O, sin base y sin red. Su frontera de runtime real —el `CHECK (code IN (...))` de Postgres— es la unidad **2.9**, y escribir un test de integración hoy pagaría la autoría entera para recibir cero señal (no hay tabla contra la cual insertar) |
| **Frontera de rollback** | Borrar `apps/backend/src/mobeats_kb/application/services/drive_sync_events.py` y `apps/backend/tests/unit/services/test_drive_sync_events.py`. **Nada del árbol los importa todavía** — verificado con `grep -rn "drive_sync_events" apps/backend/src` sin `head`: 1 sola coincidencia y es el `.pyc` del propio módulo. Del lado frontend, `grep` de `driveSyncEventCopy`/`DriveSyncEventCode`/`DriveSyncEventPage` excluyendo los tres archivos nuevos da **0** |
| **Commit** | `454eb76` |

**Mutantes, todos revertidos con `cp` desde backup y verificados por hash (`4a09b6f3…` antes y después):**

| Mutante | Test que murió | Cómo murió |
|---|---|---|
| `_UNDECLARED` deja de mirar `EVENT_PAYLOAD_KEYS` | `test_event_vocabulary_import_guard_rejects_a_code_without_payload_keys` | `rc=1`, `1 failed, 7 passed`, `Failed: DID NOT RAISE` |
| se borra el `raise` de `_UNKNOWN` | `test_..._rejects_a_key_the_code_list_does_not_have[severity]` **y** `[payload_keys]` | `rc=1`, `2 failed, 6 passed` |
| se borra el `raise` de `_DUPLICATED` | `test_event_vocabulary_import_guard_rejects_a_duplicated_code` | `rc=1`, `1 failed, 7 passed` |

### 1.4 + 1.5 — Tipos y copy del frontend

| | |
|---|---|
| **Comando dirigido** | `npm run typecheck` (desde `apps/frontend`) |
| **GREEN** | `RC=0` |
| **RED observado (1.5), a mano, una vez** | borrada la clave `unattributed` del `Record`: `RC=2` y `lib/driveSyncEventCopy.ts(44,14): error TS2741: Property 'unattributed' is missing in type '{…}' but required in type 'Record<DriveSyncEventCode, string>'`. Restaurado por `cp` desde backup, hash `4e4b0650…` idéntico antes y después, y `npm run typecheck` de vuelta en `RC=0` |
| **Runtime harness** | **N/A justificado**: son tipos borrados en compilación y un mapa puro `string → string`. No hay frontera de runtime hasta que la pantalla los consuma (clúster 6) |
| **Frontera de rollback** | Borrar `apps/frontend/lib/driveSyncEventCopy.ts` y revertir el bloque apendeado al final de `apps/frontend/types/api.ts` (104 líneas, 0 borrados — `git diff --stat` proporcional, sin reescritura de finales de línea) |
| **Commit** | `15dbdf7` |

### 1.6 + 1.7 — Contrato cruzado Python ↔ TypeScript

| | |
|---|---|
| **Comando dirigido** | `npx vitest run tests/unit/lib/driveSyncEventsWireContract.test.ts` |
| **GREEN** | `RC=0` — `Tests 3 passed (3)` |
| **RED de 1.6, por mutación** | código agregado **sólo en Python** (`"ghost_only_in_python"` en la tupla): `rc=1`, `× test_drive_sync_event_codes_match_the_python_vocabulary_exactly`, `AssertionError: expected [ 'access_lost', …(24) ] to deeply equal [ 'access_lost', …(25) ]` |
| **RED de 1.7, por mutación** | parser vaciado (devuelve `[]`): `rc=1`, `× test_drive_sync_event_contract_parser_is_not_vacuous`, `AssertionError: expected [] to deeply equal [ 'discovered_initial', …(3) ]`. **Re-verificado contra el archivo final** después de la corrección de `matchAll` |
| **Runtime harness** | **N/A justificado**: el test ES el instrumento de cruce; lee los dos archivos del disco, que es su runtime |
| **Frontera de rollback** | Borrar `apps/frontend/tests/unit/lib/driveSyncEventsWireContract.test.ts`. No tiene consumidores |
| **Commit** | `15dbdf7` |

---

## Gates de este clúster (dirigidos, no la suite completa)

| Gate | Resultado |
|---|---|
| `uv run ruff check .` | `RC=0` — `All checks passed!` |
| `uv run ruff format --check .` | `RC=0` — `426 files already formatted` |
| `uv run mypy src` | `RC=0` — `Success: no issues found in 196 source files` |
| `uv run lint-imports` | `RC=0` — `Contracts: 3 kept, 0 broken.` |
| `npm run lint` | `RC=0` — `No ESLint warnings or errors` |
| `npm run typecheck` | `RC=0` |
| Guards transversales del frontend | `RC=0` — `Test Files 8 passed (8)`, `Tests 50 passed (50)`: `text-field`, `native-control-themed-background`, `no-hardcoded-colors`, `no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`, `token-contrast`, `token-ledger`, más el contrato nuevo |

Ninguna salida de runner fue pipeada: todas se redirigieron a archivo y se leyó el exit code real.

`commit-guard.sh --change drive-sync-event-log --range dev..HEAD`: los cinco checks OK salvo una
alerta — `openspec/metrics/sdd-cycle-times.jsonl` está modificado y **es ajeno a este lote** (lo
escribe el orquestador). Se deja sin commitear y se reporta, porque la mitad **trackeada** del
target de `review-start` se llena con cualquier archivo modificado y el manifest sólo cubre los
untracked.

---

## Desviaciones del diseño y de las tareas, declaradas

1. **El mecanismo de 1.1 no podía funcionar como estaba prescrito.** `tasks.md` 1.1 pedía
   `monkeypatch` sobre `EVENT_SEVERITY` + `importlib.reload`. Los tres mapas viven en el **mismo**
   módulo y `reload` vuelve a ejecutar la fuente, así que reconstruye los mapas reales y descarta el
   parche. El mold citado (`api/schemas/sources.py`) sí es parcheable porque su guard deriva de
   `LIVE_STATES`, importado de **otro** módulo. Se reemplazó por ejecutar una **copia doctoreada de
   la fuente** (`exec(compile(...))`), con `assert` sobre el match del reemplazo. Es estrictamente
   más fuerte: prueba que el fallo ocurre **al importar**, no al llamar a una función.

2. **Sede de los tests: `tests/unit/services/`, no `tests/unit/application/`.** `tasks.md` (1.1,
   8.5) cita `tests/unit/application/test_drive_sync_events.py`; **ese directorio no existe** en el
   árbol. La convención vigente para módulos de `application/services/` es `tests/unit/services/`
   (ahí viven `test_access_resolution.py`, `test_collection_classification.py`,
   `test_text_sanitization.py`). Se siguió el árbol. **Las citas de 8.5 quedan rancias y hay que
   corregirlas antes de la ronda de mutación B.**

3. **`EVENT_PAYLOAD_KEYS` no estaba especificado en ningún artefacto.** El spec exige que "el
   payload MUST limitarse a claves declaradas por código" y el guard exige que cada código las
   declare, pero ni `design.md` ni `spec.md` enumeran cuáles. Se derivaron **leyendo los 16
   `logger.*` de `sync_drive_corpus.py`**, tomando sólo los hechos que ya viajan en esas líneas y
   **excluyendo lo que es columna** (`org_id`, `run_id`, `collection_id`, `file_id`, `source_id`),
   porque repetirlos en el `jsonb` paga dos veces el mismo dato en la tabla de retención infinita.
   Un `frozenset()` vacío es declaración real, no omisión. **El clúster 4 debe contrastar cada sede
   contra este mapa y reportar si alguna necesita una clave que no está.**

4. **`MESSAGE_MAX_LENGTH = 2000` se declaró en este módulo**, aunque su uso es de la unidad 3.3. El
   spec habla de "un máximo declarado" y el módulo del vocabulario es su dueño natural; dejarlo para
   3.3 habría puesto el número en el emisor y en el `CHECK` sin una sola fuente.

5. **Se agregó `DriveSyncEventSeverity` a `types/api.ts` y su comparación al test de contrato.** No
   estaba pedido explícitamente; la severidad viaja en cada fila y es un conjunto cerrado chico
   escrito a mano del lado TS, o sea la misma clase de deriva que el pie 3 existe para evitar.

6. **`matchAll` no compila con el `target` de este `tsconfig`** (`error TS2802`, pide
   `--downlevelIteration`). Se reemplazó por `String.match(/…/g)`. Vale la pena anotarlo porque
   `npm run typecheck` es gate y el patrón `[...x.matchAll()]` es el reflejo natural.

## Lo que este lote **no** verifica, dicho explícitamente

- El `CHECK (code IN (...))` de Postgres (pie 2 de los cuatro) **no existe todavía**: es la unidad
  **2.9**. Hoy el conjunto cerrado está sostenido por tres pies de cuatro.
- El test de contrato compara **el conjunto de códigos**, no el orden, ni las severidades por código,
  ni las claves de payload. Un reordenamiento de familias no rompe a ningún consumidor.
- Ningún código se **emite** todavía. Las 25 sedes de la tabla 0.2 son el clúster 4.

## Estado

**7 de 7 unidades del clúster 1 completas.** Checkpoint del orquestador: el clúster 1 bloqueaba a
los clústeres 2, 3 y 4, y queda desbloqueado.


---

# Clúster 2 — Migración, RLS, grants y retiro de columnas muertas

**Alcance de este lote**: **Clúster 2** completo (2.1 – 2.11). Ningún otro clúster tocado.
**Docker**: `docker version` ⇒ server **28.1.1**. Todo lo de abajo corrió con
`KB_REQUIRE_INTEGRATION=1`, o sea que **un salteo habría sido un fallo**; ninguna corrida reportó
skips.
**Ninguna salida de runner fue pipeada**: todas se redirigieron a archivo y se leyó el exit code
real.

## Unidades y evidencia

### 2.1 – 2.10 — La migración `d3e4f5a6b7c8` y sus verificadores

| | |
|---|---|
| **Comando dirigido** | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_rls.py tests/integration/test_drive_sync_event_log_rls.py -p no:randomly --no-cov -q` |
| **RED observado** | `EXIT=1` — `5 failed, 1 passed, 18 errors`. Las cuatro aserciones que fallaron, citadas: `test_new_drive_sync_tables_have_rls_enabled_and_forced` → `assert {'drive_file_..._sync_cursor'} == {'drive_file_...ve_sync_runs'}` (`test_drive_sync_rls.py:261`); `test_new_drive_sync_foreign_keys_are_composite_with_org_id` → `el catalogo devolvio ['drive_file_state', 'drive_folder_map']` (`:376`); `test_the_event_log_carries_exactly_the_three_declared_indexes` → `the log does not carry exactly the three indexes of D3: []`; `test_drive_sync_cursor_no_longer_carries_the_dead_health_columns` → `the dead health columns are still there: [('consecutive_failures',), ('last_dispatched_at',)]`. Los 18 `ERROR` son la fixture `seeded` contra tablas inexistentes (`UndefinedTableError: relation "drive_sync_runs" does not exist`) |
| **GREEN** | `EXIT=0` — `24 passed`, y `25 passed` tras agregar el test del `NULLIF` (ver más abajo) |
| **Runtime harness** | **La migración corrida en las dos direcciones contra base real**, dentro de `test_event_log_migration_downgrade_restores_the_cursor_columns`: `alembic downgrade c2d3e4f5a6b7` y `alembic upgrade head` como subprocesos, contra el testcontainer. Afirma que el downgrade **recrea** las dos columnas del cursor, **dropea** las dos tablas y **no** destruye la collection sembrada. Se suma `test_drive_sync_migration_downgrades_and_reupgrades_cleanly`, que baja hasta `f9a0b1c2d3e4` atravesando esta revisión |
| **Frontera de rollback** | `alembic downgrade c2d3e4f5a6b7` + borrar `20260918_0001_d3e4f5a6b7c8_drive_sync_event_log.py` y `tests/integration/test_drive_sync_event_log_rls.py`, y revertir los tres bloques de `test_drive_sync_rls.py`. **Ningún código de producción escribe ni lee las dos tablas todavía** — el emisor es el clúster 3/4 |

### 2.11 — Arrastre del retiro de `consecutive_failures` y `last_dispatched_at`

| | |
|---|---|
| **Comando dirigido** | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_repository.py tests/integration/test_drive_sync_status_endpoint.py -p no:randomly --no-cov -q` |
| **Resultado** | `EXIT=0` — `24 passed` |
| **Qué se tocó** | el dataclass `DriveSyncCursor` (`ports/drive_sync_repository_port.py`), `_CURSOR_COLUMNS`, el `consecutive_failures = 0` de `_ADVANCE_CURSOR` y el mapeo de `_to_cursor` (`drive_sync_repository.py`), y **el assert vacuo** `assert cursor.consecutive_failures == 0` (`test_drive_sync_repository.py:179`) |
| **Barrido de referencias, DESPUÉS del borrado y SIN `head`** | `grep -rn "consecutive_failures\|last_dispatched_at"` sobre `*.py/*.ts/*.tsx/*.sql/*.yaml/*.json`, excluyendo `node_modules`, `.venv` y `__pycache__`: **10 coincidencias, cero vivas**. Son la migración histórica que las creó (`20260916_0001:107-108`), la migración nueva (drop + recreación en el `downgrade`), tres docstrings que explican el retiro, y dos constantes de test. **Cero referencias de código que las lea o escriba** |
| **Barrido normativo** | `grep -rn` sobre `openspec/specs/` y `docs/`: **0 coincidencias**. Ningún MUST vivo las nombra, así que el borrado no deja un MUST colgado |
| **Frontera de rollback** | Revertir los tres archivos de `apps/backend`; el `downgrade` de la migración recrea las columnas con su tipo y default originales |

## Ronda de mutación — siete mutantes, y **dos sobrevivientes que cambiaron el diseño de los tests**

Backup re-tomado inmediatamente antes de cada ronda y verificado por hash las dos veces
(`18c9732157308449575b17545b120373` antes de mutar y después de revertir, en las dos rondas).
Revertido siempre con `cp` desde backup, nunca con `git checkout --`.

| Mutante | Resultado | Test que lo mató, y **cómo** |
|---|---|---|
| **A** — agregar `TO mobeats_app` a la policy | **muerto** (`rc=1`) | `test_sweep_role_inserts_events_only_when_the_org_guc_is_set`: `InsufficientPrivilegeError: new row violates row-level security policy for table "drive_sync_file_events"` |
| **B** — olvidar el `GRANT INSERT` | **muerto** (`rc=1`) | el mismo test: `InsufficientPrivilegeError: permission denied for table drive_sync_file_events`. Y además `test_event_log_tables_grant_no_update_or_delete_to_any_role` **por aserción**: `missing [('mobeats_drive_sync', 'drive_sync_file_events', 'INSERT'), …]` |
| **C** — quitar el `WITH CHECK` entero | **SOBREVIVIÓ** (`rc=0`, `24 passed`) | **No es un agujero de cobertura: es un mutante equivalente.** Ver abajo |
| **D** — quitar el `NULLIF` | **sobrevivió en la primera ronda**, **muerto en la segunda** | ver abajo |
| **E** — quitar el `CHECK (code IN (…))` | **muerto** (`rc=1`) | `test_file_event_check_constraint_rejects_an_unknown_code`: `Failed: DID NOT RAISE <class 'sqlalchemy.exc.IntegrityError'>` |
| **F** — agregar el `UNIQUE (id, org_id)` de la plantilla | **muerto** (`rc=1`) | `test_the_event_log_carries_exactly_the_three_declared_indexes`, **por aserción**: `the log does not carry exactly the three indexes of D3: ['…_file', '…_id_org', '…_listing', '…_run']` |
| **G** — degradar el `WITH CHECK` a `true` | **muerto** (`rc=1`) | los **tres** tests de escritura: `test_sweep_role_inserts_events_only_when_the_org_guc_is_set`, `test_sweep_role_cannot_write_events_cross_tenant` y `test_event_log_insert_with_a_foreign_org_is_rejected`, los tres con `Failed: DID NOT RAISE <class 'sqlalchemy.exc.DBAPIError'>` |

**Ningún mutante murió con `rc=2`.** La distinción importa: `rc=2` es error de colección y no prueba
nada; los seis muertos salieron con `rc=1` y con `FAILED` nombrando el test.

### Sobreviviente C — el `WITH CHECK` del spec **no tiene mutante**

`spec.md` dice que `test_event_log_insert_with_a_foreign_org_is_rejected` "mata al mutante que quita
el `WITH CHECK`". **Eso es falso, y no por un defecto del test.** En una policy `FOR ALL`, si se
omite `WITH CHECK`, Postgres usa el `USING` **también** como check de las filas nuevas. Quitar la
cláusula es por lo tanto un **no-op semántico**: no hay conducta que cambie, así que no hay nada que
matar.

Lo que sí se puede probar es que el predicado de escritura está vivo, y eso es el mutante **G**:
degradarlo a `true` mata los tres tests de escritura. La cláusula se conserva **explícita** porque es
la convención de las cinco policies anteriores del repo y porque deja de ser redundante en cuanto
alguien parta la policy por comando (`FOR INSERT` sí exige `WITH CHECK` propio).

### Sobreviviente D — **el `NULLIF` no lo estaba verificando nadie, en ninguna de las cinco tablas**

Las cinco migraciones de este repo llevan el comentario "el `NULLIF` no es adorno: con pool el GUC
vuelve cadena vacía y `''::uuid` da 500". **Medido: quitarlo dejaba el módulo entero en verde.**

La razón es concreta y vale la pena dejarla escrita.
`test_new_drive_sync_tables_fail_closed_without_guc` abre una conexión **nueva**, que nunca seteó el
GUC, y ahí `current_setting('app.current_org_id', true)` devuelve **NULL**, no `''`. La cadena vacía
sólo aparece en una conexión donde el GUC **sí** se seteó dentro de una transacción y el COMMIT lo
revirtió — que es exactamente lo que hace un pool.

Se agregó `test_the_empty_guc_left_by_a_pooled_connection_still_fails_closed`, que reproduce esa
secuencia sobre **la misma** conexión: setea el GUC en una transacción, confirma que lee sus filas,
commitea, **assertea que el GUC quedó en `''`** (no en NULL, que sería un test que no prueba lo que
dice) y recién entonces cuenta filas. Con el `NULLIF` da 0; sin él,
`InvalidTextRepresentationError: invalid input syntax for type uuid: ""` — el 500 que el diseño
predice, ahora observado.

## Gates de este lote

| Gate | Resultado |
|---|---|
| `uv run ruff check .` | `All checks passed!` (hubo un `E501` en el `downgrade`, corregido) |
| `uv run ruff format --check .` | `428 files already formatted` |
| `uv run mypy src` | `Success: no issues found in 197 source files` |
| `uv run lint-imports` | `Contracts: 3 kept, 0 broken.` |
| Set dirigido backend (11 archivos: los dos RLS, repositorio, endpoint de estado, suspensión, worker, corpus, máquina de estados, puerto, adapter y el vocabulario) | `EXIT=0` — **176 passed**, 0 skipped |
| Guards transversales del frontend (`token-ledger`, `text-field`, `contrast`, `no-light-mode`, `no-viewport-height-in-app-shell-pages`, + el contrato de wire del clúster 1) | `RC=0` — `Test Files 6 passed (6)`, `Tests 46 passed (46)` |

La **suite completa NO se corrió**: va una sola vez por cambio, en el clúster 8.

## Desviaciones del diseño, de las tareas y del brief, declaradas

1. **El `WITH CHECK` no tiene mutante** (detalle arriba). El spec `rls-multitenancy` afirma que un
   test lo mata y eso no es cierto contra la semántica de Postgres. **La propiedad sigue verificada**
   —por el mutante G— pero la frase del spec habría que corregirla en el archivado.
2. **El `NULLIF` exigía un test que las tareas no pedían** (detalle arriba). La tarea 2.7 decía
   "mutante: quitar el `NULLIF` ⇒ 500" y con los tests prescritos el mutante **sobrevivía**. El test
   nuevo es una unidad no planificada, y cubre un hueco que **las tres tablas anteriores también
   tienen**.
3. **La migración NO importa `EVENT_CODES`**, aunque el import sería legal (import-linter no pone a
   `infrastructure` en la pila de capas). Una migración que importa código de aplicación vivo cambia
   **retroactivamente** lo que significa una revisión ya aplicada: al agregarse un código 26, una
   base recién creada tendría un `CHECK` distinto al de una base migrada **con el mismo
   `version_num`**. La lista va congelada en la migración y
   `test_the_event_log_check_lists_exactly_the_python_vocabulary` mantiene honesta la copia
   comparando el `pg_get_constraintdef` contra `EVENT_CODES`.
4. **`test_event_log_insert_with_a_foreign_org_is_rejected` apunta a `drive_sync_runs`**, no a
   `drive_sync_file_events`. El spec no dice cuál, y con las dos sobre la misma tabla el segundo test
   era una copia del primero. Separados, cubren **las dos** policies — que es donde un `WITH CHECK`
   se pierde: en el segundo pegado.
5. **Los tests de "nadie puede editar ni borrar" son dos**, no uno: el rol de app y el rol de barrido
   fallan por razones distintas y el interesante es el segundo. El del catálogo compara el **acl
   completo** contra un conjunto exacto en vez de filtrar `UPDATE`/`DELETE`, así que también delata
   un `TRUNCATE` o un `REFERENCES` que el requirement no nombra.
6. **El catálogo de privilegios se lee con el rol OWNER, no con el de app.**
   `information_schema.role_table_grants` sólo muestra las filas en las que el usuario actual
   participa: preguntándole a `mobeats_app` "¿quién tiene UPDATE?" la respuesta sólo puede hablar de
   `mobeats_app`, y habría dado vacío con otro rol teniendo el grant. Se lee `pg_class.relacl` con
   `aclexplode` desde el owner.
7. **El clúster va en UN commit, no en dos.** Partirlo en "tablas nuevas" y "retiro de columnas"
   dejaría al commit intermedio con `drive_sync_repository.py` haciendo `SELECT` de columnas ya
   dropeadas — un árbol roto, que es justo lo que la regla de unidad de trabajo existe para evitar.
   El drop y su arrastre son una sola unidad.
8. **`test_the_empty_guc_left_by_a_pooled_connection_still_fails_closed` assertea `>= 1`, no `== 1`**
   en su mitad de no-vacuidad: otros tests del módulo escriben eventos de ORG_A, y fijar el número
   exacto ataría el test al orden de ejecución.

## Lo que este lote **no** verifica, dicho explícitamente

- **Nadie escribe todavía en las dos tablas**: el emisor, `record_run` y el truncado del mensaje son
  los clústeres 3 y 4. Lo que está verificado es que **puede** escribir el rol correcto, atado a su
  org, y que **no puede** ninguno de los otros caminos.
- El `CHECK (length(message) <= 2000)` existe pero **no tiene test propio**: su verificador es
  `test_event_message_is_truncated_to_the_declared_maximum`, unidad **3.3**.
- `events_emitted`, `listed` y los contadores de `drive_sync_runs` son columnas con default `0` y
  **ningún escritor**; su verificador es `test_run_row_reports_the_number_of_events_emitted` (3.x).
- Las citas por número de línea de `design.md` (`test_drive_sync_repository.py:179`,
  `drive_sync_repository.py:94/321-322`) describen el árbol **antes** de este cambio y quedan rancias
  a propósito: son el registro de la verificación que llevó a D6. Corregirlas o anotarlas es trabajo
  de archivado.

## Estado

**11 de 11 unidades del clúster 2 completas.** Checkpoint del orquestador: el clúster 2 bloqueaba a
los clústeres 3 y 4, y queda desbloqueado.

---

# Clúster 3 — Puerto, repositorio y lectura keyset

**Alcance de este lote**: **Clúster 3** completo (3.1 – 3.7). Ningún otro clúster tocado.
**Docker**: server **28.1.1** (verificado por el orquestador). Todo lo de integración corrió con
`KB_REQUIRE_INTEGRATION=1`, o sea que **un salteo habría sido un fallo**; ninguna corrida reportó
skips.
**Ninguna salida de runner fue pipeada**: todas se redirigieron a archivo y se leyó el exit code
real.
**Tres unidades de trabajo, tres commits**: `9e4c0c2` (puerto + cursor), `5b442fe` (emisor),
`3eb16bb` (lectura keyset).

## Unidades y evidencia

### 3.1 + 3.4 — El puerto y el cursor opaco · commit `9e4c0c2`

| | |
|---|---|
| **Comando dirigido** | `uv run pytest tests/unit/test_drive_sync_event_log_port.py --no-cov -q` |
| **RED observado** | `EXIT=2` — `ModuleNotFoundError: No module named 'mobeats_kb.ports.drive_sync_event_log_port'`. Es el rojo de "el módulo todavía no existe", el único caso en que un `rc=2` es la señal buscada; los mutantes de abajo murieron con `rc=1` |
| **GREEN** | `EXIT=0` — `24 passed in 4.18s` |
| **Runtime harness** | **N/A justificado**: el módulo es un contrato abstracto más dos funciones puras (`encode_cursor`/`decode_cursor`). No abre conexión, no toca red y no tiene frontera de runtime propia. Su frontera real —que el cursor decodificado navegue el índice— se ejerce en 3.5 contra Postgres real |
| **Frontera de rollback** | Borrar `apps/backend/src/mobeats_kb/ports/drive_sync_event_log_port.py` y `apps/backend/tests/unit/test_drive_sync_event_log_port.py`. Al momento del commit nada del árbol los importaba |

### 3.2 + 3.3 — El emisor: un `INSERT` por lote y el truncado · commit `5b442fe`

| | |
|---|---|
| **Comando dirigido** | `uv run pytest tests/unit/adapters/test_drive_sync_event_log_repository.py --no-cov -q` |
| **RED observado** | `EXIT=2` — `ModuleNotFoundError: No module named 'mobeats_kb.infrastructure.persistence.postgres.drive_sync_event_log_repository'` |
| **GREEN** | `EXIT=0` — `7 passed in 2.87s` |
| **Runtime harness** | Sí, y en el mismo clúster: `test_the_emitted_batch_and_its_run_summary_persist_under_the_real_roles` escribe con el rol `mobeats_drive_sync` real contra Postgres real y lee con el rol de app. Cubre que el lote persiste bajo la policy y que el truncado del emisor es lo que impide que el `CHECK (length(message) <= 2000)` voltee la transacción entera |
| **Frontera de rollback** | Borrar el adapter y su test de unidad. `list_events` quedó como `NotImplementedError` hasta el commit siguiente, a propósito: escribir la lectura sin su rojo previo habría sido TDD de mentira |

### 3.5 + 3.6 + 3.7 — La lectura keyset · commit `3eb16bb`

| | |
|---|---|
| **Comando dirigido** | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_event_log_listing.py --no-cov -q` |
| **RED observado** | `EXIT=1` — `7 failed`, todos con `NotImplementedError` en `drive_sync_event_log_repository.py:230`. **0 skipped**: el contenedor arrancó (12,84 s) |
| **GREEN** | `EXIT=0` — `8 passed, 0 skipped` en 11,87 s (7 al momento del GREEN, más el test que agregó la ronda de mutación) |
| **Runtime harness** | Es el harness: dos roles reales (`mobeats_drive_sync` escribe, `mobeats_app` lee), RLS activa, los tres índices reales y `touch_file_state` moviendo una columna de OTRA tabla |
| **Frontera de rollback** | Revertir `3eb16bb` deja el adapter con `emit`/`record_run` vivos y `list_events` sin implementar. No toca ningún otro archivo |

## Ronda de mutación — cinco mutantes muertos, y **el prescrito por 3.5 sobrevivió**

Backup re-tomado **inmediatamente antes de cada ronda** y verificado por `md5sum` antes de mutar y
después de revertir; revertido siempre con `cp`, nunca con `git checkout --`. Cada reemplazo llevó
`assert` sobre el match (un `.replace()` que no matchea se ve igual que uno exitoso).

| Mutante | Test que murió | Cómo murió |
|---|---|---|
| A — `decode_cursor` degrada: el `except` del base64 devuelve un cursor por defecto | `test_a_malformed_cursor_raises_instead_of_restarting_the_listing[not-base64]`, `[not-utf8]` y `test_the_decoder_has_no_branch_that_swallows_a_failure` | `rc=1`, `3 failed, 21 passed`, `assert not True` |
| B1 — `emit` hace una ida y vuelta por archivo | `test_initial_discovery_emits_events_in_batches` | `rc=1`, `AssertionError: the batch produced 200 INSERTs instead of one` |
| B2 — se saca el truncado del emisor | `test_event_message_is_truncated_to_the_declared_maximum` | `rc=1`, `assert 2500 == 2000` |
| C2 — `seq` fuera del **predicado** (`occurred_at < :before_at`) | `test_keyset_page_boundary_...`, `test_the_page_is_ordered_newest_first_across_the_boundary` y el test nuevo | `rc=1`, `3 failed, 5 passed`, `Right contains one more item: 'orden-0'` — la tercera fila se pierde |
| D — `ORDER BY` por `last_seen_at` (el mutante que nombra el design) | `test_event_log_order_does_not_follow_last_seen_at` | `rc=1`, `assert ['viejo', 'nuevo', 'medio'] == ['nuevo', 'medio', 'viejo']` |
| E — se cae el filtro por `file_id` | `test_drive_sync_events_can_be_filtered_by_file_id` | `rc=1`, `assert ['otro', 'mirado', ...] == ['mirado'] * 3` |

### Sobreviviente C1 — `seq` fuera del `ORDER BY`, y **el código estaba bien por accidente del plan**

La tarea 3.5 pedía dos mutantes y **el primero sobrevivió** a los siete tests originales: `rc=0`,
`7 passed`. Medido con `EXPLAIN`, no razonado:

    Limit
      ->  Index Scan using ix_drive_sync_file_events_listing on drive_sync_file_events
            Index Cond: ((org_id = (NULLIF(current_setting('app.current_org_id', true), ''))::uuid)
                         AND (collection_id = '...'::uuid))

El listado sin filtro lo contesta `ix_drive_sync_file_events_listing`, **cuya cuarta clave es
`seq DESC`**, así que las filas empatadas vuelven ordenadas por el desempate aunque la consulta no
lo pida. Verificado también el orden devuelto bajo el mutante: `[('p-2', 3), ('p-1', 2), ('p-0', 1)]`.

O sea: la propiedad se cumplía **por el plan, no por el código**, y Postgres no garantiza nada sobre
el orden de filas empatadas. Cualquier plan que no camine ese índice —un `Sort` después de un seq
scan cuando la tabla crezca, un filtro distinto, un índice que alguien cambie— vuelve el borde
arbitrario **en silencio**.

El test que lo mata es nuevo y no estaba en las tareas:
`test_the_page_boundary_holds_when_the_filter_changes_the_plan`. Lee el mismo lote empatado **a
través del filtro por archivo**, que lo contesta el OTRO índice —`(org_id, file_id,
occurred_at DESC)`, **sin `seq`**—. Ahí el mutante muere por aserción con el síntoma exacto que D4
le atribuye al `OFFSET`:

    AssertionError: the tied batch did not survive the boundary under this plan:
    ['discovered_feed', 'dispatched', 'discovered_feed']

Una fila duplicada y otra perdida. **Un mutante que sobrevive es más informativo que uno que
muere**: destapó que el verificador prescrito medía el índice, no la consulta.

## Gates de este lote

| Gate | Resultado |
|---|---|
| `uv run ruff check src tests` | `All checks passed!` (`RC=0`) |
| `uv run ruff format --check src tests` | `RC=0` — `422 files already formatted` |
| `uv run mypy src` | `Success: no issues found in 199 source files` |
| `uv run lint-imports` | `Contracts: 3 kept, 0 broken` |
| Set dirigido backend (10 módulos: los dos nuevos, los dos RLS de sync, repositorio de sync, worker, vocabulario, cabeza de alembic y el guard de imports), con `KB_REQUIRE_INTEGRATION=1` | `EXIT=0` — **114 passed**, **0 skipped** |
| Guards transversales del frontend (`token-ledger`, `text-field`, `no-hardcoded-colors`, `no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`, `native-control-themed-background`, + el contrato de wire del clúster 1) | `EXIT=0` — `Test Files 7 passed (7)`, `Tests 35 passed (35)` |

La **suite completa NO se corrió**: va una sola vez por cambio, en el clúster 8.

## Desviaciones del diseño, de las tareas y del brief, declaradas

1. **`list_events` lleva `org_id`, que la firma de `design.md` no tiene.** El sketch del design es
   `list_events(*, collection_id, limit, before)`. El adapter **es dueño de su transacción** y tiene
   que nombrar el tenant con `set_config('app.current_org_id', ..., true)`, igual que los quince
   métodos de `DriveSyncRepositoryPort`. Sin `org_id` en la firma, "¿alguien seteó el GUC?" vuelve a
   ser una convención que cada llamador tiene que recordar.
2. **`list_events` lleva `file_id`**, que el design dejaba fuera del alcance mínimo (Q3) y el spec
   exige. **Gana el spec**, como indicó el brief. Beneficio colateral no previsto: es el filtro el
   que expuso al sobreviviente C1, porque cambia el plan.
3. **La severidad viaja en `DriveSyncEvent` en vez de derivarse de `EVENT_SEVERITY` en el emisor.**
   Considerado y descartado: `ports/` está **debajo** de `application/` en el contrato de capas y no
   puede importar el vocabulario, y —más importante— un emisor que buscara la severidad por código
   levantaría `KeyError` ante un código desconocido, dejando **inalcanzable** el `CHECK` de la tabla
   que es el mecanismo del rollback de la transición (tarea 4.7). El adapter tampoco valida el
   código, por la misma razón. **Consecuencia para el clúster 4**: las 25 sedes deben construir el
   evento con `severity=EVENT_SEVERITY[code]`, y no hay guarda que lo obligue.
4. **`DriveSyncEventPage.events` es una tupla, no una lista.** El puerto entrega proyecciones
   inmutables como el resto del repo; el serializador de la API la recorre igual.
5. **`test_initial_discovery_emits_events_in_batches` vive en unidad, no en integración.** La
   propiedad es "UNA sentencia con N tuplas": una base real no la puede mostrar —200 filas llegan
   igual desde una sentencia o desde doscientas— así que un contenedor contestaría "las filas están"
   a una pregunta sobre **cómo** llegaron. La otra mitad (que el motor llame a `emit` por lote y no
   por archivo) es del clúster 4.
6. **Se agregaron cuatro tests que las tareas no pedían**, cada uno con mutante propio o con una
   propiedad que ningún otro test cubría: el borde bajo el plan del filtro (mata a C1), el alcance
   por colección (mata al mutante que borra el `WHERE`), `next_cursor is None` al agotar la página, y
   la persistencia bajo los roles reales (que es el harness de runtime de 3.2/3.3).

## Lo que este lote **no** verifica, dicho explícitamente

- **Nadie llama todavía a este puerto.** La emisión desde el motor y `record_run` por corrida son el
  clúster 4; el endpoint que traduce `InvalidEventCursor` a **422** y valida el techo de `limit` es
  el clúster 5. Lo verificado acá es que el adapter **puede** escribir y leer con los roles reales.
- **`InvalidEventCursor` ⇒ 422 no está probado**: no hay endpoint todavía. Lo que sí está probado es
  que `decode_cursor` **levanta** y no degrada, que es la mitad que el clúster 5 no podría arreglar.
- **El techo de `limit` no vive acá**: lo valida Pydantic en el endpoint (D4). `list_events` pide
  `limit + 1` y confía en el schema, igual que el resto de los repositorios del repo.
- **`drive_sync_runs` sólo se ejerce con `kind='initial'` y `outcome='ok'`.** El resto de los
  `CHECK` de esa tabla los cubre el clúster 4, que es quien produce corridas `failed`,
  `skipped_locked` y `deferred`.

## Estado

**7 de 7 unidades del clúster 3 completas.** Checkpoint del orquestador: el clúster 3 bloqueaba al
clúster 4 (emisión desde el motor) y al 5 (endpoint), y los dos quedan desbloqueados.
