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


---

# Clúster 4 — Emisión desde el motor, resumen de corrida y SFV-002

**Alcance de este lote**: **Clúster 4** completo (4.1 – 4.10). Ningún otro clúster tocado.
**Modo**: Strict TDD. **Docker**: server 28.1.1, verificado por el orquestador; la 4.7 corrió con
`KB_REQUIRE_INTEGRATION=1` contra Postgres real.
**Commits**: `40b19fa` (motor + cron + settings + tests de unidad), `39b13d7` (la integración del
rollback). Este archivo va en el tercero.

---

## Unidades y evidencia

### 4.1 + 4.2 + 4.3 — el doble verificador, los tres fallos terminales y `unattributed`

| | |
|---|---|
| **Comando dirigido** | `uv run pytest tests/unit/test_drive_sync_event_emission.py -q --no-cov` |
| **RED observado** | `EXIT=1` — `3 failed`. 4.2: `AssertionError: assert {} == {'f-big': 'too_large', 'f-fetch': 'fetch_failed', 'f-native': 'export_unsupported'}`. 4.3: `ValueError: not enough values to unpack (expected 1, got 0)` sobre `log.of("unattributed")`. Ninguno fue error de colección (`rc == 2`) |
| **GREEN** | `EXIT=0` — `3 passed` |
| **Runtime harness** | **N/A justificado**: las tres ramas son decisiones del motor y su frontera de runtime —el `CHECK` de la tabla— es la unidad 4.7, que sí corre contra Postgres |
| **Frontera de rollback** | Borrar los cuatro `await self._emit(...)` de `_record_intention`, `_fail_drive_fetch`, `_fail_unsupported` y `_fail_too_large`; nada más los referencia |

**4.1 vive en `tests/support/drive_sync_doubles.py`, no en un archivo propio.** Las tareas dicen
"vive en `tests/unit/.../doubles`"; ese directorio no existe. La convención vigente del repo es
`tests/support/drive_sync_doubles.py`, que es exactamente donde el clusterE extrajo los otros cinco
dobles y por el mismo motivo declarado ahí: dos copias de un doble son dos definiciones de "así se
comporta la base", libres de divergir sin que nada lo note.

**El doble es un VERIFICADOR, no un grabador.** `FakeEventLog.emit` levanta si la severidad no es la
que declara `EVENT_SEVERITY` o si el payload lleva una clave que `EVENT_PAYLOAD_KEYS` no declara
para ese código. Es la respuesta al punto 1 del brief: en producción **nada** obliga a las 27 sedes
a leer el mapa, y no puede obligarlas (ver desviación 2). El borde por donde pasan todos los eventos
de todos los tests del motor, sí.

**4.3 es la ganancia neta más barata y no se diluyó.** Tiene test propio y assertea las **dos**
mitades: que emite `unattributed` con severidad `warning` y sin `collection_id`, **y** que sigue sin
escribir fila de estado. Un emisor que de paso escribiera estado convertiría un archivo ajeno al
corpus en uno pendiente de despacho, que es peor que el agujero que se está tapando.

### 4.4 — las 25 sedes, por familia

| | |
|---|---|
| **Comando dirigido** | mismo archivo; 18 tests nuevos |
| **RED observado** | `EXIT=1` — `18 failed, 3 passed`, todos por aserción o por `ValueError` de desempaque sobre `log.of(...)` vacío |
| **GREEN** | `EXIT=0` — `21 passed` |
| **Runtime harness** | **N/A justificado**: son 25 decisiones del motor contra dobles; la mitad que necesita base real es 4.7 |
| **Frontera de rollback** | `DRIVE_SYNC_EVENT_LOG_ENABLED=false` apaga las 27 sedes en caliente sin tocar el schema |

**Sedes resueltas por nombre de símbolo, y ninguna cita por número de línea.** Se insertaron ~27
bloques en un archivo de 1582 líneas, así que toda cita por línea que estuviera debajo quedó
corrida. El re-grep posterior encontró **una** cita viva rancia (ver desviación 1) y las de
`design.md`, que ya estaban declaradas como no normativas por el propio spec ("los puntos de emisión
MUST resolverse por nombre de símbolo, MUST NOT por número de línea").

**Las dos sedes dobles de §0.3, verificadas contra el árbol y con test propio cada una**:
`test_discovered_feed_is_emitted_from_both_of_its_two_call_sites` y
`test_a_trashed_file_emits_removed_in_drive_from_its_own_branch`.

**Los tres veredictos salen de UNA función.** `_apply_removed_verdict` deriva el código del
veredicto (`"removed_in_drive" if verdict.cuts_content else "access_lost"`, y `undetermined` en su
rama propia) en vez de tener tres sedes: el docstring de esa función ya decía "act on the three-way
verdict, and on exactly one of the three".

### 4.5 + 4.6 — pureza del módulo de decisiones y correlación por corrida

| | |
|---|---|
| **Comando dirigido** | mismo archivo |
| **RED** | **No hubo RED por aserción**, y se declara: la instrumentación de 4.5/4.6 llegó después de que las sedes ya emitían, así que los tests pasaron al escribirse. El rojo se produjo **por mutación**, que en este repo es el estándar más fuerte (ver tabla de mutantes) |
| **GREEN** | `EXIT=0` — `26 passed` |
| **Runtime harness** | **N/A justificado**: 4.5 es una propiedad de AUSENCIA (el módulo puro no tiene efectos) y 4.6 cuenta escrituras contra eventos, las dos observables con dobles |
| **Frontera de rollback** | borrar los cuatro tests; no tocan producción |

**4.5 se verifica con un escaneo de fuente, y es a propósito.** "Estas funciones no tienen efectos"
es una ausencia, y ninguna llamada en runtime la puede demostrar: un doble que quedara vacío después
de invocarlas probaría que **esa** llamada no emitió, no que la función no puede. Lo que sí se
verifica es que el módulo no menciona el vocabulario ni el puerto y no tiene una sola `async def`
por donde un `await` pudiera entrar.

**4.6 cuenta contra las escrituras REALES del repositorio, no contra un número escrito a mano.** Un
literal sería mi creencia sobre cuántas transiciones hay, y lo que el test tiene que cazar es
justamente una sede de la que me olvidé. Para eso `FakeSyncRepository` acumula ahora **cada**
`upsert_file_state` en `self.upserts`: `file_states` es un dict, así que dos transiciones del mismo
archivo en un tick dejaban una sola entrada y contar sobre él habría sido contar archivos.

### 4.7 — el rollback, contra Postgres real

| | |
|---|---|
| **Comando dirigido** | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_event_rollback.py -v --no-cov` |
| **Resultado exacto** | `2 passed, 1 warning in 8.65s` — **0 skipped** |
| **Runtime harness** | Postgres real por testcontainers (`pgvector/pgvector:pg16`), `alembic upgrade head`, y los **dos roles** reales: `mobeats_drive_sync` escribe la bitácora, `mobeats_app` escribe el estado y lee |
| **Frontera de rollback** | borrar el archivo; no toca producción |

**El primer intento pasaba por la razón equivocada, y lo delató un mutante que sobrevivió.** La
versión inicial envenenaba **todos** los códigos. `run_initial_sync` emite `folder_listing` **antes**
de listar, así que esa primera emisión reventaba, el listado nunca corría, y la fila de estado
quedaba intacta **porque nadie la había tocado**: el test pasaba idéntico con el emisor puesto
DESPUÉS de la escritura. El assert de anti-vacuidad que yo había escrito (`assert log.attempted`)
también pasaba trivialmente, con `["folder_listing"]` adentro. Envenenando **sólo**
`discovered_initial` el motor llega hasta la transición y la pregunta vuelve a ser la del spec; el
assert pasó a ser `assert "discovered_initial" in log.attempted`.

Va con su **control**: el mismo escenario sin veneno escribe la fila **y** el evento. Sin él, "la
fila no cambió" sería compatible con un escenario que nunca podía cambiarla.

### 4.8 — la palanca y las dos cotas de página

| | |
|---|---|
| **Comando dirigido** | `uv run pytest tests/unit/test_settings_drive_sync_event_log.py -q --no-cov` |
| **Resultado exacto** | `EXIT=0` — `3 passed` |
| **Runtime harness** | **N/A justificado**: son settings; su frontera de runtime es el emisor, cubierto por `test_disabled_event_log_writes_no_rows_and_the_run_still_succeeds` |
| **Frontera de rollback** | borrar las tres settings y el parámetro `event_log_enabled`; el emisor queda siempre prendido |

Lo que el test fija **no** es el valor por defecto —eso sería copiar la línea de arriba— sino que el
**nombre de la variable de entorno funciona** (un `DRIVE_SYNC_EVENTLOG_ENABLED` mal escrito en un
manifiesto deja la palanca inerte para siempre, sin error de arranque) y que el default de página
**no puede pasarse de su propio techo**, que son dos settings y nada las ata.

### 4.9 + 4.10 — el resumen de corrida y SFV-002

| | |
|---|---|
| **Comando dirigido** | `uv run pytest tests/unit/test_drive_sync_worker.py -q --no-cov` |
| **RED observado** | `EXIT=1` — `15 failed, 6 passed`; entre ellos `TypeError: _FakeRuntime.run_initial() missing 1 required keyword-only argument: 'run_id'` y los seis tests nuevos fallando por `runtime.recorded` inexistente |
| **GREEN** | `EXIT=0` — `21 passed` |
| **Runtime harness** | **N/A justificado en esta capa**: `_FakeRuntime` es el doble del cron por diseño del archivo (el motor real se ejerce en `test_sync_drive_corpus.py`). La escritura real de `drive_sync_runs` con el rol de barrido la cubre el clúster 3 (`test_drive_sync_event_log_rls.py`) |
| **Frontera de rollback** | quitar los cuatro `await _record(...)` de `run_drive_sync` y el de `initial_sync`; la bitácora de archivos no depende de ellos |

**El `run_id` lo acuña el BARRIDO, no el motor**, y `run_corpus`/`run_initial` lo reciben como
keyword obligatorio. Es la única forma de que la fila `failed` de una corrida que explotó nombre la
misma corrida que sí emitió eventos: acuñarlo después del fallo daría un id que ningún evento lleva.

**Los contadores de una corrida `failed` son cero, y eso es una semántica declarada, no una
medición.** El motor levantó antes de devolverlos. Lo que la fila sí afirma es que la corrida ocurrió
y cómo terminó — y como el `run_id` se acuñó en el barrido, los eventos que alcanzó a emitir están a
una consulta.

**SFV-002 con un `except` POR CONSULTA.** Un `except` único alrededor de las dos no cumple el
requirement: dejaría de correr el barrido por un fallo que no lo toca. Y `corpora` queda ligada
antes del `try` porque el `return` la lee: sin eso, degradar produce un `UnboundLocalError`, que es
un fallo distinto disfrazado del mismo. El test que lo fija mata los dos mutantes.

---

## Ronda de mutación — 8 mutantes, 8 muertos **por aserción** (`rc == 1`)

Backup re-tomado inmediatamente antes de cada ronda, revert con `cp` (nunca `git checkout --`), y
hash verificado **las dos veces**: antes de mutar y después de revertir. Un mutante que muere por
error de colección sale con `rc == 2` y no prueba nada; los ocho salieron con `rc == 1`.

| # | Mutante | Test que lo mata | rc |
|---|---|---|---|
| M1 | se borra la **segunda** sede de `discovered_feed` | `test_every_state_transition_has_its_file_event` | 1 |
| M2 | el emisor ignora `DRIVE_SYNC_EVENT_LOG_ENABLED` | `test_disabled_event_log_writes_no_rows_and_the_run_still_succeeds` | 1 |
| M3 | el módulo puro menciona el vocabulario | `test_pure_transition_functions_emit_no_events` | 1 |
| M4 | una sede escribe `severity="info"` a mano | `test_terminal_failure_events_carry_the_severity_the_vocabulary_declares` | 1 |
| M5 | el `run_id` se acuña por evento y no por corrida | `test_all_events_of_a_tick_share_the_same_run_correlation` | 1 |
| M6 | el descubrimiento inicial emite un evento por archivo | `test_initial_discovery_emits_events_in_batches` | 1 |
| R1 | el emisor queda **después** del `upsert_file_state` | `test_file_event_failure_rolls_back_the_state_transition` | 1 |
| R2 | el emisor se envuelve en `try/except` | idem | 1 |

**R1 sobrevivió la primera vez.** Es el hallazgo más informativo del clúster y está explicado arriba
en 4.7. La mutación se corrió **al final**, contra el código que se embarca.

---

## Desviaciones del diseño, del spec, de las tareas y del brief — declaradas

1. **`_record_initial_intention` ya no existe, y el spec lo nombraba normativamente.** El pie 2 de
   `retencion-sin-limite` exige un `INSERT` multi-fila por lote; decidir-y-escribir en la misma
   función hacía imposible juntar la página antes de emitir. Quedó partido en
   `_plan_initial_intention` (decide, no escribe) y `_write_initial_intentions` (emite el lote y
   **después** escribe las filas). Se corrigió la cita en
   `specs/drive-sync/spec.md` y en la tabla §0.2 de `tasks.md`, con nota declarada en el spec. Las
   citas de `design.md` son por **número de línea** y el propio spec ya las declara no normativas.

2. **El spec pide "la misma transacción" y EL ÁRBOL NO LA PUEDE DAR.** Esta es la contradicción
   central del clúster y no se resolvió en silencio. Cada método de `PostgresDriveSyncRepository` y
   de `PostgresDriveSyncEventLogRepository` abre su propia transacción con `engine.begin()`; no
   existe ninguna unidad de trabajo compartida que el motor pueda sostener, y construirla es un
   refactor de quince métodos que ninguna tarea de este ciclo pide. Lo implementado es la forma más
   fuerte que el árbol admite: **cada sede emite ANTES de escribir su transición**, sin
   `try/except`. Eso satisface **palabra por palabra** el escenario que el spec enuncia
   (`la fila de estado queda exactamente como estaba`) y la propiedad "ninguna transición sin su
   evento". La dirección que **no** queda cubierta es la contraria —un evento persistido cuya
   transición después falla—, y es la mitad barata: ahí el log afirma de más, no de menos. D9 existe
   contra la amnesia, no contra el exceso. **Decisión para el orquestador**: o se relaja el texto del
   spec a "el evento se escribe antes que su transición, sin `except`", o se abre una unidad de
   trabajo para una unidad de trabajo compartida.

3. **El MUST bidireccional del spec contradice su propio vocabulario de 25 códigos.** "MUST NOT
   existir ... ni un evento persistido sin su transición" es falso por construcción para al menos
   nueve códigos que el mismo spec enumera: `unattributed` (cuyo requirement propio exige
   explícitamente **no** escribir estado), `budget_starved` (no tiene ni archivo), `cursor_held`, los
   cuatro de la familia Carpeta, `tombstoned_skipped` y `cut_deferred_in_flight`. `TRANSITION_CODES`
   en el test nombra los doce códigos que **sí** acompañan una escritura, y el invariante se fija
   sobre ese conjunto.

4. **Los eventos de CARPETA se emiten DESPUÉS de su escritura de estado**, al revés que los de
   archivo. `listando` es un callejón sin salida salvo que algo escriba la vuelta, así que un emisor
   que corriera primero y fallara dejaría la carpeta ahí —el defecto de SFV-001, reintroducido para
   proteger el log—. Los estados de carpeta no son transiciones de `drive_file_state`, así que nada
   de D9 los cubre. La tabla §0.2 ya decía "tras `set_folder_sync_state`".

5. **Ninguna sede necesitó una clave de payload que `EVENT_PAYLOAD_KEYS` no declare** (punto 2 del
   brief). Una omisión sí: `discovered_feed` desde `_route_tracked_file` llevaría sólo `file_name` si
   no se le pasara el `DriveFile`. Se resolvió cambiando la firma a
   `_route_tracked_file(existing, attribution, file)` —el llamador ya lo tenía— en vez de emitir un
   payload incompleto. Lo mismo con `_free_name(state, name)` en lugar de `(collection_id, name)`:
   `name_collision` necesita `org_id` y `file_id`, que la firma vieja no tenía.

6. **`event_log` es un parámetro REQUERIDO del caso de uso, sin default.** Un no-op por omisión sería
   exactamente la vía de olvido silencioso que D9 existe para cerrar; la palanca es una decisión
   configurada que alguien puede leer de un entorno, no una omisión en un call site que nadie mira.
   Consecuencia: los cuatro sitios de integración que construyen el caso de uso a mano pasan un
   `FakeEventLog()`.

7. **El escritor de la bitácora corre con el motor de barrido, no con el de aplicación, y eso ACOPLA
   dos cosas que D25 había separado.** `mobeats_app` sólo tiene `SELECT` sobre las dos tablas (D10),
   así que el único rol capaz de escribir es `mobeats_drive_sync` — o sea que
   `DRIVE_SYNC_DATABASE_URL`, que hasta hoy sólo condicionaba el **cron**, ahora condiciona también
   la bitácora del job `initial_sync`. Sin ese DSN el log **se apaga a sí mismo, ruidosamente** (un
   `logger.warning` por motor construido) en vez de fallar cada escritura con un error de permisos
   que abortaría transiciones reales. **Esto merece decisión explícita del usuario.**

8. **Los timestamps del resumen de corrida salen del reloj del PROCESO, no del servidor.** El
   docstring del adapter prefiere `now()` del servidor para `started_at`, y esa preferencia es
   correcta para una fila escrita al empezar; ésta se escribe al **terminar**, así que un `now()` de
   servidor reportaría una corrida que empezó cuando terminó. Un solo reloj de proceso para los dos
   extremos es internamente consistente, y la cronología autoritativa de la bitácora sigue siendo
   `occurred_at` (D11).

9. **`_record` (la escritura del resumen) es el ÚNICO `try/except` de este clúster**, y la asimetría
   es el punto. D9 prohíbe tragarse el fallo de un evento de archivo porque ese evento es la
   evidencia de una transición; esta fila no es evidencia de nada —resume una corrida cuyos eventos
   ya son durables—, y dejar que aborte el tick significaría que un contador deshace trabajo que ya
   salió bien.

10. **Los tests de emisión viven en `tests/unit/test_drive_sync_event_emission.py`**, archivo nuevo,
    y no dentro de `test_sync_drive_corpus.py` como sugiere el comando dirigido de la unidad B. Son
    25 códigos en 27 sedes; meterlos en un archivo de 1579 líneas haría irrevisable tanto este diff
    como el siguiente que toque cualquiera de los dos. Es el mismo criterio con el que el clusterE
    extrajo `test_drive_file_state_machine.py`. **El comando dirigido de la unidad B hay que
    ampliarlo** con este archivo, `test_settings_drive_sync_event_log.py` y
    `tests/integration/test_drive_sync_event_rollback.py`.

---

## Riesgo residual, dicho explícitamente

- **`source_id` en el evento y la FK compuesta a `sources`.** Los eventos llevan
  `state.source_id`, y `drive_sync_file_events` tiene `FOREIGN KEY (source_id, org_id) REFERENCES
  sources(id, org_id)`. Hoy es seguro porque ADR-021 es soft-delete-only y la fila nunca desaparece.
  Si algún día un purgado físico borra filas de `sources`, un evento sobre esa fuente violaría la FK
  y —por D9— abortaría la transición que lo acompaña. No es un defecto de este clúster; es una
  dependencia que conviene que esté escrita.
- **`_emit` no valida que el payload sean claves declaradas.** Lo valida el doble, en todos los
  tests del motor. En producción no hay guarda, por la misma razón por la que no hay validación de
  código: cualquier validación en Python dejaría inalcanzable el pie del `CHECK`. Lo que la base sí
  acota es el ancho del `message` y el conjunto de códigos.

## Lo que este lote **no** verifica

- **El endpoint no existe todavía**: `drive_sync_event_page_size` / `_max` se declararon acá (tarea
  4.8) pero quien los valida con Pydantic es el clúster 5.
- **La suite completa NO se corrió**: va una sola vez por cambio, en el clúster 8.
- **`_ProductionRuntime` no tiene test propio.** Su cableado —que el log use el motor de barrido— es
  composición pura y el archivo lo declara como tal desde el clusterF; lo que sí está testeado es la
  política (`run_drive_sync` / `initial_sync`) contra `_FakeRuntime`.

## Estado

**10 de 10 unidades del clúster 4 completas.** Checkpoint del orquestador: el clúster 4 dependía de
1, 2 y 3, y bloquea al 5 (el endpoint ya tiene qué leer) y al 6.


---

# Clúster 5 — Endpoint de lectura (5.1 – 5.6)

**Modo**: Strict TDD. **Rama**: `feat/drive-sync-event-log`, clústeres 1–4 cerrados.
**Alcance de este lote**: sólo el clúster 5. **Docker**: server 28.1.1, integración corrida con
`KB_REQUIRE_INTEGRATION=1`. **Líneas autoradas**: 1.184 adiciones / 2 borrados sobre `apps/`
(7 archivos, 4 nuevos), dentro de la `size:exception` ya declarada.

## Unidades y evidencia

### 5.1 — Schemas: default 50, techo 200, y el `Literal` del servicio

| | |
|---|---|
| **Comando dirigido** | `uv run pytest tests/unit/test_drive_sync_events_endpoint.py -q --no-cov` |
| **RED observado** | `EXIT=1` — `3 failed`, `ModuleNotFoundError` / `ImportError: cannot import name 'drive_sync_events' from 'mobeats_kb.api.schemas'` |
| **GREEN** | `EXIT=0` — `3 passed in 9.45s` |
| **RED sobre HTTP (cae en 5.2)** | `test_drive_sync_events_page_size_is_capped` quedó rojo hasta que el router existió; se declara acá porque el test es de 5.1 y el verde lo aporta 5.2 |
| **Runtime harness** | **N/A justificado**: un modelo Pydantic no tiene frontera de runtime propia. La que sí tiene —el 422 sobre el cable— está abajo, en 5.2/5.4 |
| **Frontera de rollback** | Borrar `api/schemas/drive_sync_events.py`. Sólo lo importa el router del mismo commit |

**Los dos topes salen de `Settings.model_fields[...].default`, no de un literal.** Una restricción de
Pydantic se fija al definir la clase, así que no puede seguir a una variable de entorno de ninguna
manera; leerla del *default* del campo al menos hace imposible que el esquema y la configuración
deriven en código. **Consecuencia declarada, y es una deuda honesta**: bajar
`DRIVE_SYNC_EVENT_PAGE_MAX` por entorno **no** aprieta el techo duro. Si algún despliegue lo
necesita, hay que agregar un chequeo en el handler; está escrito en el docstring del módulo.

### 5.2 — Router, registro y provider

| | |
|---|---|
| **Comando dirigido** | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_events_api.py -v --no-cov` |
| **RED observado** | `EXIT=1` — `7 failed, 3 passed`; `ImportError: cannot import name 'get_drive_sync_event_log' from 'mobeats_kb.api.dependencies'`, y `AssertionError: the listing route is not registered in api/main.py` |
| **GREEN (unit)** | `EXIT=0` — `10 passed in 3.48s` |
| **GREEN (integración)** | `EXIT=0` — `2 passed, 0 skipped in 12.60s`, con `KB_REQUIRE_INTEGRATION=1` |
| **Runtime harness** | `TestClient` contra la app real + Postgres real (testcontainer + `alembic upgrade`), rol `mobeats_app` leyendo y rol `mobeats_drive_sync` escribiendo. El cursor de continuación viaja **de vuelta por el cable** y la segunda página lo consume |
| **Frontera de rollback** | Quitar el `include_router` de `api/main.py` deja la ruta sin publicar sin tocar nada más; borrar los 2 archivos nuevos de `api/` y el provider de `dependencies/__init__.py` la quita entera |

**El 422 del cursor NO es `HTTPException(422)`, y esto es un hallazgo del árbol, no una preferencia.**
`_http_exception_handler` suprime a propósito el `detail` (puede llevar rutas internas, ids o nombres
de tabla) y 422 **no está** en su whitelist, así que un `HTTPException(422, detail="…cursor…")` llega
al cliente como un `"HTTP Error"` pelado. Con eso, el cuerpo de un cursor roto es indistinguible del
de un `limit` fuera de techo — o sea que el test que el brief pide ("assertá el cuerpo, no el
estado") **no se podía escribir**. Se levanta `RequestValidationError`, que enruta a
`_validation_error_handler`, cuyo detalle es específico POR DISEÑO porque le dice al cliente qué
corregir.

### 5.3 — Alcance por colección, con los dos mutantes

| | |
|---|---|
| **Comando dirigido** | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_events_api.py::test_drive_sync_events_are_scoped_to_the_callers_collection -q --no-cov` |
| **GREEN** | `RC=0`, incluido en los `2 passed` de arriba |
| **RED** | por **mutación**, abajo: la conducta ya existía en el commit anterior de este mismo lote, así que el rojo honesto es el del mutante, no un módulo faltante |
| **Runtime harness** | dos colecciones del **MISMO org**, eventos escritos con el rol de barrido, leídos por HTTP |
| **Frontera de rollback** | Borrar el archivo de test; no toca producción |

**Dos colecciones del mismo org, que es lo que hace al test capaz de fallar.** Con dos orgs filtra RLS
y el `WHERE collection_id` se podría borrar con todo en verde.

**Mutantes (backup por `cp`, hash verificado antes y después — `69a24c1c…` el repositorio,
`fc31e03a…` el router, idénticos al revertir):**

| # | Mutante | Cómo murió | rc |
|---|---|---|---|
| M1 | el filtro por colección se neutraliza (`WHERE (collection_id = … OR TRUE)`) | `AssertionError: the two events of this collection must be there`, `assert 3 == 2` — vino `ajeno-1`, el evento del vecino | 1 |
| M2 | `Depends(require())` → `Depends(get_current_claims)` (autenticación sin RBAC) | `AssertionError: assert 200 == 403`, y el cuerpo trae `ajeno-1` | 1 |

**M1 murió primero por el motivo equivocado y hubo que rehacerlo.** La primera versión borraba el
predicado entero (`WHERE TRUE`), y asyncpg reventó con `IndeterminateDatatypeError: could not
determine data type of parameter $1` ⇒ **500**, no la fuga que el test persigue. Un mutante que muere
por un error de tipo prueba exactamente nada; la versión final **conserva el parámetro tipado** y
sólo neutraliza el filtro.

### 5.4 — Cursor malformado: 422, nunca la página 1

| | |
|---|---|
| **Comando dirigido** | `uv run pytest tests/unit/test_drive_sync_events_endpoint.py -q --no-cov` |
| **RED observado** | `EXIT=1` — `ImportError: cannot import name 'get_drive_sync_event_log'` (el test no podía ni construir el cliente) |
| **GREEN** | `EXIT=0` — `10 passed` |
| **Runtime harness** | **N/A justificado**: la decisión es del handler y el doble del puerto es lo que permite afirmar que **no hubo consulta**. La ruta real con cursor válido está cubierta en 5.2 (integración) |
| **Frontera de rollback** | `_decoded` en el router es la única función involucrada |

**Tres aserciones, y la del medio es la que importa**: (1) 422 **y el cuerpo nombra el cursor**, no
`limit`; (2) `log.calls == []` — no se produjo ningún listado, que es lo que distingue "422" de
"degradó a la primera página y algo más falló"; (3) el **mismo** pedido con un cursor bien formado
contesta 200. El cursor llega al puerto como `EventCursor` tipado
(`test_the_cursor_reaches_the_port_decoded_and_never_as_text`), así que no queda cadena que
interpolar.

### 5.5 — Sin total y sin configuración de credencial

| | |
|---|---|
| **Comando dirigido** | `uv run pytest tests/unit/test_drive_sync_events_endpoint.py -q --no-cov` |
| **GREEN** | `EXIT=0` — `10 passed` |
| **Runtime harness** | **N/A justificado**: es la **forma** del cuerpo, y el doble permite inyectar un evento de fallo con diagnóstico. El cuerpo real está asertado igual en 5.2/5.3 (integración) |
| **Frontera de rollback** | `DriveSyncEventPageResponse` / `DriveSyncEventOut` en `api/schemas/` |

**Por qué no es vacuo**: el conjunto de claves está asertado **cerrado** (top-level exactamente
`{events, next_cursor}`; evento exactamente 10 campos), así que agregar `total`, `estimated_total` o
cualquier otro campo lo pone rojo. Además hay un barrido **recursivo** por nombre de clave contra
`total|count|estimate|rows`, para que un estimado con otro nombre tampoco pase.

### 5.6 — El guardrail cubre la ruta, corrido y no asumido

| | |
|---|---|
| **Comando dirigido** | `uv run pytest "tests/unit/test_require_dependency.py::test_no_protected_endpoint_allows_optional_project_id" -v --no-cov` |
| **Resultado** | `RC=0` — `1 passed in 4.75s`, sin ningún cambio en el guardrail |
| **Verificación extra** | un script leyó el conjunto que el guardrail escanea: `routes total: 45`, `protected (scanned set): 39`, y sobre la ruta nueva `_is_protected=True`, `_uses_require=True`, `_requires_collection_id=True`, `in the scanned set: True` |
| **Frontera de rollback** | ninguna: no se tocó el guardrail |

**Por qué la verificación extra**: un guardrail verde es compatible con que la ruta nueva le sea
**invisible** — el conjunto escaneado se deriva de `_is_protected`, así que una ruta que no ve no
aparece como ofensora, aparece como ausente. Verde más membresía impresa es lo que cierra esa puerta.

## Gates de este lote

| Gate | Resultado |
|---|---|
| `uv run ruff check .` | `0` — All checks passed |
| `uv run ruff format --check .` | `0` — 440 files already formatted |
| `uv run mypy src` | `0` — no issues found in 201 source files |
| `uv run lint-imports` | `0` — 3 contracts kept, 0 broken |
| Set dirigido unit | `RC=0` — `113 passed` (`test_drive_sync_events_endpoint`, `test_require_dependency`, `test_destructive_route_authorization`, `test_endpoint_schemas`, `test_list_sources_endpoint`, `test_claims_are_not_an_authorization_input`) |
| Set dirigido integración | `RC=0` — `40 passed, 0 skipped` (`test_drive_sync_events_api`, `test_openapi_contract`, `test_api_endpoints`, `test_drive_sync_event_log_listing`) con `KB_REQUIRE_INTEGRATION=1` |
| Guards transversales del frontend | **N/A declarado**: este lote no toca un solo archivo de `apps/frontend` (verificado en `git status`). Van en el clúster 6, que es el que escribe pantalla |
| Suite completa | **NO corrida**: va una sola vez por cambio, en el clúster 8 |

## Desviaciones y contradicciones — declaradas, no resueltas en silencio

1. **`test_openapi_exposes_no_manual_sync_trigger_endpoint` se volvió rojo con la ruta nueva, y hubo
   que acotarlo.** Barría por **substring de la ruta** cualquier path bajo `sources`/`collections`
   que contuviera `sync`, **sin mirar el método**, así que
   `GET /collections/{id}/drive-sync-events` —solo lectura, exigida normativamente por el mismo
   corpus de specs— lo ponía rojo **sin disparar nada**. El requirement que verifica
   (`openspec/specs/api-endpoints`, escenario "no existe endpoint de disparo de sync") habla de
   **disparar**. Se acotó a métodos mutantes (`POST/PUT/PATCH/DELETE`) con la razón escrita en el
   docstring, y se le agregó una aserción de **no vacuidad** (el barrido tiene que seguir alcanzando
   la ruta). Contraprueba: agregar `get` al conjunto de métodos lo devuelve a rojo con el mensaje
   original, o sea que sigue detectando por método. **Es un test de otro ciclo tocado por éste, y el
   orquestador debería mirarlo.**

2. **El techo de página no sigue al entorno.** `PAGE_SIZE_MAX` sale del *default* declarado en
   `Settings`, no de `get_settings()`. Bajar `DRIVE_SYNC_EVENT_PAGE_MAX` por variable de entorno no
   aprieta el 422. Tres razones y una consecuencia, escritas en el docstring del módulo: una
   restricción de Pydantic se fija al definir la clase; leer el entorno al importar haría que la
   **forma de la API** dependa de quién importó primero; y el default del campo es la única fuente
   que no puede derivar en código. Si el techo tiene que ser configurable de verdad, es un chequeo
   en el handler y una unidad de trabajo aparte.

3. **`DriveSyncEventsQuery` usa `Query()` model de FastAPI (0.136), que es la primera del repo.**
   Ningún otro router declara sus query params como modelo Pydantic. Se eligió así porque el techo y
   el default quedan **en el módulo de schemas**, que es lo que pide la tarea 5.1, y porque
   `extra="forbid"` hace que un parámetro mal escrito sea 422 en vez de ignorado en silencio.

4. **El filtro por `file_id` está cableado en el endpoint pero su test vive en el clúster 3.**
   `test_drive_sync_events_can_be_filtered_by_file_id` ya existe a nivel repositorio
   (`test_drive_sync_event_log_listing.py:465`). Sobre el cable, lo único que se asserta acá es que
   el parámetro **llega al puerto** (`test_the_cursor_reaches_the_port_decoded_and_never_as_text`).
   El escenario del spec queda cubierto por los dos juntos; no hay test de integración del filtro
   **por HTTP**, y se dice para que no se lea de más.

5. **`test_the_listing_route_is_collection_scoped_and_not_bare` duplica a propósito lo que el
   guardrail ya mira.** Es el mismo criterio con el que `test_list_sources_endpoint.py` tiene su
   propia copia: si alguien aplana la ruta, el rojo aparece **donde está el cambio** y no sólo en el
   archivo del guardrail.

## Lo que este lote no verifica

- **La pantalla no existe todavía**: el hook, la tabla y la entrada de menú son el clúster 6.
- **El docstring rancio de `lib/pagination.ts`** —que afirma que ningún endpoint está paginado, y
  que este endpoint vuelve falso— es la tarea **7.3**, no ésta. Queda **vivo y falso** hasta que el
  clúster 7 lo toque; el spec ya lo declara como MUST del mismo ciclo.
- **`drive_sync_event_log_enabled` no apaga la LECTURA.** La palanca del clúster 4 apaga la
  escritura; un despliegue con la bitácora apagada sirve una lista vacía, no un 404. No lo pide
  ninguna tarea, se dice porque es la pregunta natural.

## Estado

**6 de 6 unidades del clúster 5 completas.** Checkpoint del orquestador: el clúster 5 dependía de 3
y de 4, y desbloquea al 6 (la pantalla ya tiene qué consumir).


---

# Clúster 6 — Pantalla, hook y entrada de menú (6.1 – 6.11)

**Modo**: Strict TDD. **Rama**: `feat/drive-sync-event-log`, clústeres 1–5 cerrados.
**Alcance de este lote**: sólo el clúster 6, y es el único que toca frontend: todo bajo
`apps/frontend/`. **Docker**: N/A — no hay ningún test de integración en este lote; la frontera
HTTP está mockeada en `lib/api/client` y no hay base de datos involucrada.
**Líneas autoradas**: 1.526 adiciones / 1 borrado sobre `apps/` (10 archivos, 6 nuevos), dentro de
la `size:exception` ya declarada.

**Conteo de archivos de vitest, no sólo el exit code** (el repo ya midió una corrida con exit 0 y
archivos enteros que nunca arrancaron): el set dirigido final corrió **19 archivos / 156 tests**,
exit 0. Cada unidad de abajo reporta además su propia corrida.

## Unidades y evidencia

### 6.1 — `lib/api/useDriveSyncEvents.ts` · commit `3b23438`

- **RED observado**: contra un stub que compilaba y no armaba query string ni intervalo.
  5 fallos, entre ellos `AssertionError: expected '/collections/col-1/drive-sync-events' to be
  '/collections/col-1/drive-sync-events?limit=50'` y —el que importa—
  `AssertionError: expected "vi.fn()" to be called 2 times, but got 1 times` en
  `test_use_drive_sync_events_refetches_on_the_polling_interval`.
- **GREEN**: `npx vitest run tests/unit/lib/api/useDriveSyncEvents.test.ts` → **1 archivo,
  8 tests, exit 0**.
- **Runtime**: N/A justificado. No hay frontera de runtime: el módulo no habla con ningún proceso
  real, y su único borde —el cliente HTTP— está mockeado a propósito, porque el test que importa es
  el de la URL construida y el del intervalo.
- **Rollback**: borrar `lib/api/useDriveSyncEvents.ts` y su test. Nada más lo importaba al momento
  del commit.

El test del intervalo usa **timers falsos** y esa es la única razón por la que puede fallar: con
timers reales, 30 s nunca vencen dentro de la corrida y el test pasaría con `refetchInterval` y sin
él. El rojo citado arriba es la prueba de que distingue las dos implementaciones.

### 6.3 + 6.5 + 6.7 + 6.10 + 6.11 — la tabla y su sección · commit `d3a4a9a`

- **RED observado**: contra un stub que renderizaba una sola fila, la severidad en `aria-label` y
  la fila de filtros con `<th>`. 7 fallos, los tres que cierran el riesgo de este clúster:
  - `expected [ <tr …> ] to have a length of 2 but got 1` — un test de "las dos filas" que
    asserteara por substring sobre el documento habría pasado igual.
  - `expected [ '' ] to deeply equal [ 'Información', 'Advertencia', 'Error' ]` — la severidad se
    lee por `textContent` de la celda, así que una etiqueta que sólo viva en `aria-label` deja las
    tres cadenas vacías.
  - `expected [ 'Momento', 'Archivo', …(10) ] to deeply equal [ …(4) ]` — 12 `columnheader` contra
    6: el mutante que pone la fila de filtros en `<th>` muere ahí.
  Y para la sección: `expected document not to contain element, found <p>1 - 1 de 120</p>`.
- **GREEN**: `npx vitest run tests/unit/components/DriveSyncEventsTableSection.test.tsx
  tests/unit/components/DriveSyncEventsTable.test.tsx` → **2 archivos, 15 tests, exit 0**.
- **Mutación de 6.7, que era el punto explícito de la tarea**: borrado el `bg-background` del tag
  del `<input>` y del `<select>`, `native-control-themed-background` se pone **rojo nombrando las
  dos líneas exactas** (`DriveSyncEventsTable.tsx:193`, `DriveSyncEventsTableSection.tsx:84`).
  O sea que el fondo está donde el guard textual lo puede ver, y no en `CONTROL_CLASSES` —que se
  verificó por grep que no contiene ningún `bg-`—. Revertido con `cp` desde backup y verificado por
  `md5sum` antes y después.
- **Runtime**: N/A justificado. Son moléculas puras: sin hooks, sin store, sin HTTP.
- **Rollback**: borrar los dos componentes y sus dos tests. La página llegó en el commit siguiente.

### 6.2 + 6.4 + 6.6 + 6.8 — la pantalla · commit `8dfadbf`

- **RED observado**: contra una página sin encabezado de corrida, sin botón y sin pila de cursores.
  4 fallos: `Unable to find an element by: [data-testid="drive-sync-run-header"]`,
  `expected "vi.fn()" to be called 2 times, but got 1 times` (el "más antiguos" que no mandaba el
  cursor), `expected false to be true` (el `file_id` que no viajaba) y
  `Unable to find an accessible element with the role "button" and name /^Actualizar$/i`.
- **GREEN**: `npx vitest run tests/unit/app/drive-sync-log-page.test.tsx` → **1 archivo, 8 tests,
  exit 0**.
- **Mutación de 6.6**: borrado `refetchInterval` del hook, el test de polling **de la página** se
  pone rojo (`expected … 2 times, but got 1 times`) y los otros 7 siguen verdes. El mutante muere
  por aserción, no por error de tipo ni de colección. Revertido con `cp` y verificado por `md5sum`.
- **Mutación de 6.2**: cambiado `min-h-full` por `min-h-screen`, el guard EXISTENTE
  `test_no_app_shell_page_declares_its_own_viewport_height` se pone rojo nombrando
  `app/(app)/drive-sync-log/page.tsx:130 (min-h-screen)`. O sea que el guard **ve** la página nueva;
  sin esta mutación, "el guard pasa" sería indistinguible de "el guard no la mira".
- **Runtime**: N/A justificado. La única frontera real de esta pantalla es HTTP, y el contrato de
  esa frontera lo verifican los tests de integración del clúster 5 contra Postgres real. Un
  navegador de verdad sería un E2E, que ninguna tarea de este clúster pide.
- **Rollback**: borrar `app/(app)/drive-sync-log/` y su test. La entrada de menú llegó después, así
  que revertir sólo esto dejaría un enlace a un 404 — por eso van en commits consecutivos y el
  rollback real de la pantalla es "los dos últimos commits", no uno solo.

### 6.9 — la entrada del menú · commit `c471a52`

- **RED observado**: `Unable to find an accessible element with the role "menuitem" and name
  /Bitácora de sincronización/i`, dos veces (los dos tests nuevos), con los 20 tests preexistentes
  del menú verdes.
- **GREEN**: `npx vitest run tests/unit/components/UserMenuClient.test.tsx` → **1 archivo,
  22 tests, exit 0**.
- **Mutación**: borrado el `onClick={() => setOpen(false)}` de la entrada nueva, muere
  **exactamente un** test (`test_user_menu_closes_when_navigating_to_the_drive_sync_log`) y los
  otros 21 siguen verdes. Revertido con `cp` y verificado por `md5sum`.
- **Runtime**: N/A justificado — es un componente de shell; su frontera es la navegación de Next,
  que estos tests no montan y que ningún test de este repo monta para el menú.
- **Rollback**: revertir el commit; toca un solo archivo de producción y su test.

El primer test usa un sujeto **sin ningún permiso de administración**, que es lo que hace que un
`canDo` agregado "por las dudas" salga rojo. Y assertea el **orden** de los dos primeros
`menuitem` (`/sources`, `/drive-sync-log`), que es la forma de fijar el "junto a Gestión de
fuentes" del spec.

## Gates de este lote (dirigidos, no la suite completa)

| Gate | Resultado |
|---|---|
| `npm run typecheck` | exit 0 |
| `npm run lint` | exit 0 (`✔ No ESLint warnings or errors`) |
| Set dirigido de vitest (19 archivos) | **19 archivos / 156 tests, exit 0** |

El set dirigido incluye los guards transversales —`token-ledger`, `token-contrast`, `text-field`,
`no-light-mode-tokens`, `no-hardcoded-colors`, `native-control-themed-background`,
`no-viewport-height-in-app-shell-pages`— más **todos** los tests que nombran `UserMenuClient`
(`AppTopBar`, `AppSidebarClient`, `ConversationListItemClient`, `ConversationRowMenu`,
`roles-permissions-area-page`, `displayName`, `token-ledger`), porque el set dirigido es ciego
exactamente donde está el cambio y ese archivo lo tocaron seis tests ajenos.

**Ningún comando de test se pipeó**: la salida va a archivo y el exit code se lee del proceso.
La suite completa va **una vez**, en el clúster 8.

## Desviaciones del diseño, de las tareas y del brief, declaradas

1. **`TablePagination` NO se reusa, contra el brief y contra D14.** El brief pedía reusarlo "tal
   cual, sin una línea nueva" y a la vez prohibía `lib/pagination.ts`. Las dos cosas juntas son
   imposibles: `TablePagination` **importa** `paginationRangeLabel()` de ese módulo y exige
   `pageCount` y `totalItems`. El endpoint **no devuelve total** —y el propio diseño lo declara
   normativo (D4: "la pantalla dice más viejos / más nuevos con el cursor, nunca 1 - 50 de
   12.480")—, así que reusarlo obligaba a inventar el número que la otra mitad del brief prohibía.
   Se resolvió a favor del diseño. El paginador es keyset, con "Más recientes"/"Más antiguos", y
   `test_drive_sync_log_pager_never_shows_an_invented_total` busca la forma `de <número>` para que
   nadie lo cablee de vuelta sin que algo se ponga rojo.

2. **No hay control de orden, o sea que la "forma de `SortControl`" de la tarea 6.3 no se copió.**
   `GET /collections/{id}/drive-sync-events` **no acepta ningún parámetro de orden** (sus query
   params son `limit`, `before` y `file_id`, verificado en `drive_sync_events.py`) y el orden lo
   fija el índice keyset en `(occurred_at DESC, seq DESC)`. Un botón de orden anunciaría una
   capacidad que no existe, que es exactamente el criterio con el que las columnas "Proyecto" y
   "Sincronización" de `SourcesTable` no llevan control. Lo que **sí** queda de la forma: `COLUMNS`
   como tabla de datos que genera las dos filas de encabezado, la fila de filtros con `<td>`, y un
   `aria-sort="descending"` en "Momento" que declara un hecho verdadero y estable.

3. **El único filtro es "Archivo", y no hay filtro de severidad ni de código.** Por la misma razón:
   el servidor sólo sabe filtrar por `file_id`. Un filtro de severidad correría sobre la página ya
   cortada y diría "3 errores" cuando el servidor tiene 300 — un control que miente sin fallar
   nunca. El valor del filtro es el **ID de Drive**, que es lo que el endpoint acepta; no hay
   búsqueda por nombre de archivo porque el endpoint no la tiene.

4. **El encabezado de "última corrida" se DERIVA, no viene del servidor.** El spec dice "una
   respuesta con eventos **y** con el resumen de la última corrida", y ese resumen **no existe en
   la respuesta**: el endpoint devuelve `{events, next_cursor}` y no hay endpoint de corridas.
   Se deriva del evento más nuevo de la primera página (momento, `run_id` y cuántos eventos de esa
   corrida hay **en esta página**, dicho así). Al paginar hacia atrás el encabezado **se oculta**,
   porque el evento más nuevo de una página vieja ya no es la última corrida. Es la alternativa
   honesta a inventar un endpoint o a mostrar un número que no se sostiene.

5. **La columna "Colección" muestra `Fuera de toda carpeta vinculada` cuando `collection_id` es
   `null`.** No estaba pedido explícitamente: sale de que `collection_id: null` significa una sola
   cosa (`unattributed`), y pintar ahí el nombre de la colección activa afirmaría lo contrario del
   evento. Tiene test propio.

6. **La sección importa una constante del módulo del hook.** `DRIVE_SYNC_EVENTS_PAGE_SIZE_OPTIONS`
   vive con el endpoint, que es donde está el techo duro. Es un `import` de `lib/api/` desde
   `components/`, igual que cualquier componente que usa un hook, y **no** viola la frontera: lo
   prohibido es importar `lib/api/client`, y el test de frontera lo fija sobre los tres archivos de
   la pantalla.

## Lo que este lote **no** verifica, dicho explícitamente

- **No hay E2E ni corrida en navegador.** Ningún test de este clúster prueba que la pantalla se vea
  bien; prueban estructura, accesibilidad y cableado. Los guards de color y de fondo son estáticos.
- **No se probó el 403 ni el 422 desde la pantalla.** El hook relaya el error y la página muestra
  un `role="alert"`, pero no hay test de ese camino: ninguna tarea del clúster lo pide y el
  comportamiento del endpoint ante esos casos ya está cubierto en el clúster 5.
- **`refetchOnWindowFocus` está declarado y NO tiene test propio.** El requirement nombra el
  polling y el botón, que sí los tienen; un test de foco en jsdom verificaría el mock de un evento,
  no la conducta.
- **El docstring rancio de `lib/pagination.ts`** —que afirma que ningún endpoint está paginado—
  sigue vivo y falso: es la tarea **7.3**, no ésta. Este lote no lo tocó, y ahora hay una pantalla
  más que lo contradice.

## Estado

**11 de 11 unidades del clúster 6 completas.** Checkpoint del orquestador: el clúster 6 dependía
de 1 y de 5, y es el último que toca frontend. Quedan el 7 (deuda de cobertura) y el 8 (suite
completa y gates).

---

# Clúster 7 — Deuda de cobertura y comentarios rancios (7.1 – 7.5)

**Independiente**: no comparte un solo archivo de producción con los clústeres 1 a 6. Todo bajo
`apps/frontend/`. Dos commits, dos fronteras de rollback separadas.

## Sobre el "RED antes del GREEN" de este clúster, dicho de frente

`lib/api/useLinkFolder.ts` **ya existía y ya era correcto**. No hay implementación que escribir, así
que **no existe un RED honesto por ausencia de código**: el test nuevo pasa la primera vez que corre,
y reportarlo como "RED→GREEN" sería inventar una secuencia que no ocurrió.

El RED de estas dos unidades es **por mutación**, que es además el estándar escrito de este repo
("antes de dar por cubierto un contrato, mutar lo que la aserción lee y confirmar el rojo"). Los
cinco mutantes se aplicaron **por índice de línea** —el archivo tiene acentos en su docstring y un
`replace` por texto que no matchea se ve igual que uno exitoso—, con `assert` sobre una subcadena
testigo de cada línea antes de tocarla, y se revirtieron con `cp` desde un backup tomado
inmediatamente antes, verificando `md5sum` las dos veces (`c24e1414…` idéntico en las cinco vueltas).

**Ninguno murió por sintaxis, tipo ni error de colección**: las cinco corridas reportaron
`1 failed | 1 passed`, o sea que el archivo colectó y el otro test del archivo siguió pasando. Un
mutante que muere de sintaxis no prueba nada, y este clúster no tiene ninguno.

## Unidades y evidencia

### 7.1 — `test_use_link_folder_calls_the_link_route_with_put_and_the_drive_link`

**Archivo**: `apps/frontend/tests/unit/lib/api/useLinkFolder.test.ts` (nuevo, 151 líneas).

Mockea **`@/lib/api/client`, nunca el hook**. `renderHook` con un `QueryClientProvider` real y
`defaultOptions: { mutations: { retry: false } }`, copiando el patrón vivo de
`tests/unit/useRenameConversation.test.ts`.

| | |
|---|---|
| Test dirigido | `npx vitest run tests/unit/lib/api/useLinkFolder.test.ts` |
| Resultado exacto | `Test Files 1 passed (1)` / `Tests 2 passed (2)`, exit 0 |
| Runtime | **N/A justificado**: el hook no cruza ninguna frontera de proceso en este test — el cliente HTTP está mockeado a propósito, y el runtime real del endpoint (`PUT /areas/{id}/folders/{s}/link`) ya está cubierto por el backend, fuera del alcance de este ciclo |
| Rollback | Borrar el archivo de test. No toca una sola línea de producción |

**Mutantes, los tres rojos por aserción:**

| Mutante | Línea | Resultado |
|---|---|---|
| URL sin `/link` | `useLinkFolder.ts:48` | `AssertionError: expected "vi.fn()" to be called with arguments: [ '/areas/a-1/folders/R/link', …(1) ]` — `1 failed \| 1 passed` |
| `method: "PUT"` → `"POST"` | `:49` | misma aserción, `1 failed \| 1 passed` |
| cuerpo `{drive_link: driveLink}` → otro valor | `:46` | misma aserción, `1 failed \| 1 passed` |

### 7.2 — `test_use_link_folder_invalidates_both_areas_and_area_detail_with_exact_keys`

`QueryClient` propio con `invalidateQueries` espiado. Assertea las dos claves exactas —`["areas"]` y
`["areaDetail", areaId]`—, `toHaveBeenCalledTimes(2)`, y **el orden**.

| | |
|---|---|
| Test dirigido | `npx vitest run tests/unit/lib/api/useLinkFolder.test.ts` |
| Resultado exacto | incluido en el `2 passed (2)` de arriba, exit 0 |
| Runtime | **N/A justificado**: `invalidateQueries` se observa sobre un `QueryClient` real; no hay proceso externo que ejercitar |
| Rollback | El mismo archivo de test |

**Los dos mutantes que pedía la tarea, los dos rojos por aserción:**

| Mutante | Resultado |
|---|---|
| **Invierte** `["areas"]` ↔ `["areaDetail", areaId]` | `AssertionError: expected [ { queryKey: [ …(2) ] }, …(1) ] to deeply equal [ { queryKey: [ 'areas' ] }, …(1) ]` — `1 failed \| 1 passed` |
| **Borra** la segunda invalidación | `AssertionError: expected "invalidateQueries" to be called with arguments: [ Array(1) ]` — `1 failed \| 1 passed` |

> **Hallazgo que hay que decir en voz alta: el mutante que invierte las dos claves es
> BEHAVIORALMENTE EQUIVALENTE.** Intercambiar las dos sentencias deja las dos invalidaciones
> ocurriendo con las dos claves correctas; sólo cambia el orden, y el orden no cambia lo que el
> usuario ve. **Ninguna aserción sobre el efecto puede matarlo.** Lo mata únicamente la aserción de
> orden (`invalidateSpy.mock.calls.map(...)` contra el arreglo esperado), que por eso está puesta a
> propósito y explicada en el propio test. Si mañana alguien la borra por "sobre-especificada", ese
> mutante vuelve a sobrevivir. La segunda lectura de "invertir" —mover el `areaId` a la clave
> equivocada, `["areas", areaId]` / `["areaDetail"]`— sí es observable, y la matan los dos
> `toHaveBeenCalledWith`.

### 7.3 y 7.4 — los dos docstrings, corregidos en el mismo commit

`apps/frontend/lib/pagination.ts` y `apps/frontend/tests/unit/lib/pagination.test.ts`.

| | |
|---|---|
| Test dirigido | `npx vitest run tests/unit/lib/pagination.test.ts` (dentro del set dirigido) |
| Resultado exacto | 12 tests verdes, sin cambio de conducta: **sólo se tocaron comentarios** |
| Runtime | **N/A justificado**: es prosa, no hay conducta que ejercitar |
| Rollback | `git revert` del commit `docs(pagination)`; no toca código ejecutable |

Escritos con `io.open(..., newline="")` y verificados con `git diff --stat`: **28 y 18 líneas**, es
decir proporcional al cambio y no el archivo entero. (Los dos archivos están en **CRLF**; una
herramienta que no preserve el EOL habría reescrito los dos completos y dejado el diff irrevisable.)

### 7.5 — barrido de verificación, después de las dos correcciones

Corrido **después** de 7.3 y 7.4, **sin `head`**, con `| wc -l` previo:

```
git grep -n -i -e "none paginated" -e "not paginated" -e "no paginat" -- apps/frontend | wc -l
  → 4 antes, 1 después
git grep -n "none paginated" -- apps/frontend
  → CERO ocurrencias
```

La única ocurrencia que queda es `apps/frontend/lib/sourcesSort.ts:9`, y **se clasificó en vez de
ignorarse**: acota su afirmación a `list_sources` nombrando archivo y línea del backend, y ya
declara su propia frontera de escalado ("if a project ever reaches thousands of sources, pagination
has to move server-side"). Es verdadera y no afirma la propiedad global, así que no se toca.

## Gates de este lote (dirigidos, no la suite completa)

```
npx vitest run \
  tests/unit/lib/api/useLinkFolder.test.ts \
  tests/unit/lib/pagination.test.ts \
  tests/unit/components/AreaDetail.test.tsx \
  tests/unit/components/text-field.test.tsx \
  tests/unit/token-ledger.test.ts \
  tests/unit/token-contrast.test.ts \
  tests/unit/no-light-mode-tokens.test.ts \
  tests/unit/no-hardcoded-colors.test.ts \
  tests/unit/native-control-themed-background.test.ts \
  tests/unit/no-viewport-height-in-app-shell-pages.test.ts
```

**`Test Files 10 passed (10)` / `Tests 79 passed (79)`, exit 0.** Se reporta el **conteo de
archivos** y no sólo el exit code, porque en este repo una corrida de vitest puede salir con exit 0
y archivos enteros que nunca arrancaron: **los 10 pedidos arrancaron y reportaron**.

`AreaDetail.test.tsx` entró al set a propósito: es el consumidor que mockea el hook, y es el único
lugar donde una ruptura de este clúster podría aparecer recién en el clúster 8. Sigue verde, y
**sigue mockeando el hook** — no se lo tocó: su trabajo es probar el componente, no el hook, y
ahora el hook tiene su propio test.

- `npm run typecheck` → exit 0
- `npm run lint` → exit 0, `✔ No ESLint warnings or errors`

Ninguna salida de runner fue pipeada: todas redirigidas a archivo y leído el exit code directo.

## Desviaciones y contradicciones — declaradas, no resueltas en silencio

1. **El enunciado de 7.3 (y del brief) no describe con precisión lo que los docstrings decían.** La
   tarea dice que afirmaban que "ningún endpoint del repo está paginado". **Textualmente no lo
   decían**: decían, acotado, *"`GET /collections/{collection_id}/sources` has no `limit`/`offset`
   — verified against `sources.py` (exactly 5 routes … none paginated)"*. Verificado en el árbol:
   `sources.py` sigue teniendo **exactamente 5 rutas** (`grep -n "@router\."` → 5) y ninguna toma
   argumento de página; el endpoint nuevo vive en **`drive_sync_events.py`**, otro router. **La
   afirmación literal seguía siendo verdadera.**

   Lo falso era la **lectura global que el texto invitaba a hacer**, que es exactamente el riesgo
   que el brief nombra: es la justificación escrita de por qué toda la paginación de este frontend
   es del lado del cliente. Por eso **no se reemplazó una afirmación verdadera por otra**: se
   conservó la verificación acotada y se agregó explícitamente *lo que no dice*, nombrando el
   endpoint keyset y por qué su pantalla no reusa el módulo. Sobrescribirla con "esto ya no es
   cierto" habría metido una afirmación falsa para tapar una ambigua.

2. **El mutante de inversión de claves es equivalente** (ver 7.2). Se mata sólo por orden. Dicho
   arriba con detalle porque condiciona si la aserción de orden se puede borrar en el futuro.

3. **La corrección al design V3 ya estaba levantada en el spec**, y se confirma en el árbol:
   `tests/unit/lib/pagination.test.ts` **existe**, con 12 tests vivos. Se corrigieron los dos
   archivos.

4. **`tasks.md` quedó con los cinco checkboxes marcados pero NO se commiteó en este lote.** El
   archivo ya traía, antes de que este clúster empezara, una nota de desviación del clúster 6
   escrita por el orquestador y todavía sin commitear (10 líneas). Commitear `tasks.md` desde acá
   habría arrastrado trabajo ajeno adentro de un commit de este clúster, que es justo lo que
   `commit-guard` marca. Queda en el árbol para el checkpoint del orquestador. Lo mismo vale para
   `specs/`, `openspec/specs/api-endpoints/spec.md` y la fila de métricas, que ya estaban
   modificados y no se tocaron.

## Lo que este lote **no** verifica, dicho explícitamente

- **No se midió el coverage.** La afirmación "0% de statements / 0% de funciones" viene del brief y
  no se re-midió acá: correr el coverage del frontend cuesta ~15 min y es material del clúster 8.
  Lo que sí se verificó en el árbol es el **mecanismo**: `AreaDetail.test.tsx:24` mockea el módulo
  entero, y no existía ningún otro test que importara el hook.
- **No hay E2E ni corrida en navegador** del flujo de vincular carpeta.
- **No se probó el camino de error del hook** (4xx del endpoint): ninguna unidad del clúster lo
  pide y el hook no tiene `onError` propio — relaya.
- **No se corrió la suite completa.** Es el clúster 8, contra el código que se embarca.

## Estado

**5 de 5 unidades del clúster 7 completas.** Dos commits: `755b545` (test del hook) y `8a43661`
(los dos docstrings). Checkpoint del orquestador: queda sólo el clúster 8 — gates, suite completa
y mutación.

---

# Clúster 8 — Gates, suite completa y las tres rondas de mutación

**Alcance de este lote**: **Clúster 8** completo (8.1 – 8.8). Último clúster del ciclo.
**Ninguna salida de runner fue pipeada**: todas se redirigieron a archivo y se leyó el exit code
real. Donde hubo que mirar progreso se contó sobre el archivo, nunca con un pipe al runner.
**Tres commits de código**: `739a1a4` (chart), `a5a4ec8` (inventario de FKs), `79b0f48` (la
aserción de la rama `trashed`).

## 8.1 — Docker, antes de cualquier corrida de integración

| | |
|---|---|
| **Comando** | `docker version` (NUNCA los puertos) |
| **Resultado** | `RC=0`, con bloque **Server** presente: Docker Desktop 4.41.2, Engine 28.1.1, containerd 1.7.27, runc 1.2.5 |
| **Gate** | todo lo de integración corrió con `KB_REQUIRE_INTEGRATION=1`, o sea que un salteo por infraestructura habría sido un fallo |

## 8.2 — Gates estáticos, verbatim del CI

Leídos de `.gitlab/ci/lint.yml` y `.gitlab/ci/test.yml` y corridos tal cual. **Ninguno salteado.**

| Gate (verbatim) | Resultado final |
|---|---|
| `uv run ruff check .` | `RC=0` — `All checks passed!` |
| `uv run ruff format --check .` | `RC=0` — `440 files already formatted` |
| `uv run mypy src` | `RC=0` — `Success: no issues found in 201 source files` |
| `uv run lint-imports` | `RC=0` — `Contracts: 3 kept, 0 broken.` |
| `npm run lint` | `RC=0` — `No ESLint warnings or errors` |
| `npm run typecheck` | `RC=0` — `tsc --noEmit` sin salida |
| `python scripts/check-spec-citations.py` | `RC=0` — `citas tipadas: 1212, no resueltas: 45`; `OK: ninguna cita nueva sin resolver` |

**`ruff format --check` se puso en rojo una vez, y por eso está el gate.** Al agregar la aserción de
`79b0f48` quedó `1 file would be reformatted`; corregido con `uv run ruff format` sobre ese archivo,
y `git diff --stat` verificado proporcional (9 inserciones, 0 borrados — sin reescritura de finales
de línea).

**Dos gates del CI que el brief no listaba y que sí corren en el pipeline**: `lint:spec-citations`
(job propio, Python de stdlib pura) y `test:e2e` (Playwright). El primero se corrió y está arriba. El
**segundo NO se corrió**: levanta un `npm run build` de ~229 s más chromium, y ninguna unidad de este
clúster lo pide. Queda declarado como no ejercitado en local.

## 8.3 — Suite completa, UNA vez, y lo que encontró

Partida por **lista ordenada de archivos** obtenida de `pytest --collect-only`, que es
determinístico y reproducible. **Frontend y backend NUNCA en paralelo**: las tres corridas fueron
secuenciales.

### La primera pasada, que es la que justifica la regla

Comando: `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov --durations=15 -m "not memory"` sobre
la lista ordenada de 200 archivos, redirigido a archivo.

**`RC=1` — `2 failed, 2769 passed, 1 skipped in 564.26s (0:09:24)`.** Los dos fallos están en
archivos que **ningún set dirigido del ciclo tocó**:

1. `tests/unit/test_drive_chart_wiring.py::test_every_drive_setting_of_settings_py_is_wired_somewhere_in_the_chart`
   `AssertionError: settings de Drive declaradas en Settings y NO cableadas en el chart:
   ['DRIVE_SYNC_EVENT_LOG_ENABLED', 'DRIVE_SYNC_EVENT_PAGE_MAX', 'DRIVE_SYNC_EVENT_PAGE_SIZE']`
   Es un **agujero de producción**: la única palanca de rollback de la bitácora era inalcanzable en
   un entorno desplegado. Corregido en `739a1a4`.
2. `tests/integration/test_rls_multitenancy.py::test_composite_fks_survive_rename`
   `AssertionError: unexpected reference to collections: [('drive_sync_file_events', 'FOREIGN KEY
   (collection_id, org_id) REFERENCES collections(id, org_id)'), ('drive_sync_runs', ...)]`
   El assert compara por **igualdad**, no por inclusión: una FK hacia una tabla de tenant que nadie
   declaró es una FK que nadie revisó como compuesta. Corregido en `a5a4ec8`.

### La corrida autoritativa, contra el árbol que se embarca

Como los dos gates obligaron a tocar el árbol, la suite se volvió a correr entera. Es la evidencia
que vale.

| Corrida | Comando | Resultado |
|---|---|---|
| backend, `not memory` | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov -m "not memory" <lista de 200 archivos>` | `RC=0` — `2771 passed, 1 skipped in 486.46s (0:08:06)`; **200 de 200 archivos reportaron aserciones**. Corrida **después** de `79b0f48`, o sea contra el árbol final; una corrida intermedia idéntica (`484.60s`, mismo conteo) precede a ese commit y no se cita como autoritativa |
| backend, `memory` | `uv run pytest -v -o addopts="" -m memory --durations=20` | `RC=0` — `16 passed, 2772 deselected in 972.21s (0:16:12)`; **3 de 3 archivos** (`test_json_memory_ceiling`, `test_json_time_ceiling`, `test_xlsx_memory_ceiling`) |
| frontend, con coverage | `npm run test:coverage` | `RC=0` — `Test Files 170 passed (170)`, `Tests 1660 passed, 2 skipped (1662)`, `Duration 496.57s` |

**La partición es exacta**: `2772 (not memory) + 16 (memory) = 2788 colectados`. No hay tests que no
corra nadie.

**El único `SKIPPED` del backend es el EXENTO declarado**:
`tests/integration/observability/test_e2e_auto_instrumentation.py::test_opensearch_span_appears_for_lexical_search`,
marcado con `@pytest.mark.skip` (no un `pytest.skip` de runtime) justamente para que
`KB_REQUIRE_INTEGRATION=1` no lo confunda con un salteo por falta de infraestructura.

**Conteo de archivos, no exit code** — la defensa contra el vitest que sale 0 con archivos que nunca
arrancaron: en disco hay **170** archivos `*.test.ts`/`*.test.tsx` fuera de `tests/e2e/` y de
`node_modules/`, y vitest reportó **170 passed (170)**. Coinciden.

**Coverage del frontend, gate global de 80 en las cuatro métricas**: `Statements 91.78%
(2212/2410)`, `Branches 86.15% (1568/1820)`, `Functions 90.74% (696/767)`, `Lines 93.4%
(2054/2199)`. Las cuatro por encima.

### Costo medido en ESTA máquina, en ESTE momento

La suite del backend sin coverage **no tardó ~37 min**: tardó **8:04** (`not memory`) más **16:12**
(los dos archivos de techos de memoria). El par de memoria volvió a medir distinto de las tres
mediciones anteriores (26,7 / 40,5 / 15,8 min), lo que **confirma que ese número no es
reproducible** y no debe citarse; lo robusto sigue siendo la conclusión estructural: dominan el
tiempo de unit, y se aíslan. El frontend con coverage tardó **8:16**, no ~15 min.

## 8.4 — Mutación ronda A · policy RLS y grants (frontera de seguridad)

**Set dirigido anotado**: `tests/integration/test_drive_sync_rls.py` +
`tests/integration/test_drive_sync_event_log_rls.py`, con `KB_REQUIRE_INTEGRATION=1`.
**Baseline**: `RC=0` — `25 passed`.
**Archivo mutado**: `versions/20260918_0001_d3e4f5a6b7c8_drive_sync_event_log.py`, backup re-tomado
inmediatamente antes de la ronda, `md5=5a798752edc7d86af004203522fd4850` **antes de mutar y después
de cada revert** (cinco verificaciones, todas `OK`). Revert siempre con `cp`, nunca
`git checkout --`.

| # | Mutante | rc | Test que lo mató | Cómo murió |
|---|---|---|---|---|
| A1 | quitar el `FORCE ROW LEVEL SECURITY` | **1** | `test_new_drive_sync_tables_have_rls_enabled_and_forced` | **aserción**: `AssertionError: drive_sync_file_events does not FORCE RLS` / `assert False is True` |
| A2 | agregar `TO mobeats_app` a la policy | **1** | `test_sweep_role_inserts_events_only_when_the_org_guc_is_set`, `test_unattributed_event_persists_without_a_collection`, `test_file_event_check_constraint_rejects_an_unknown_code` | **excepción del driver**, no aserción: `asyncpg.exceptions.InsufficientPrivilegeError: new row violates row-level security policy for table "drive_sync_file_events"` |
| A3 | quitar el `WITH CHECK` entero | **0** | — | **SOBREVIVIÓ**. Equivalente, ver abajo |
| A4 | quitar el `NULLIF` del predicado | **1** | `test_the_empty_guc_left_by_a_pooled_connection_still_fails_closed` | **excepción del driver**: `asyncpg.exceptions.InvalidTextRepresentationError: invalid input syntax for type uuid: ""` — el 500 exacto que el diseño predice |
| A5 | agregar `DELETE` al loop de grants | **1** | `test_event_log_tables_grant_no_update_or_delete_to_any_role` y `test_the_sweep_role_cannot_edit_or_delete_the_log_either` | **aserción**: `AssertionError: the log grants are not the asymmetric ones D10 declares - extra [('mobeats_drive_sync', 'drive_sync_file_events', 'DELETE'), ('mobeats_drive_sync', 'drive_sync_runs', 'DELETE')], missing []`, y `Failed: DID NOT RAISE <class 'sqlalchemy.exc.ProgrammingError'>` |

**Ninguno salió con `rc == 2`**: ningún mutante murió por error de colección.

**A3 sobrevivió, y es el mismo equivalente que el clúster 2 ya había documentado, reconfirmado
ahora contra el código que se embarca.** En una policy `FOR ALL`, omitir `WITH CHECK` hace que
Postgres use el `USING` **también** como check de las filas nuevas: quitar la cláusula es un no-op
semántico, así que no hay conducta que matar. Lo que sí está verificado es que el predicado de
escritura está vivo — el mutante **G** del clúster 2 (degradarlo a `true`) mata los tres tests de
escritura. La cláusula se conserva explícita por convención con las cinco policies anteriores y
porque deja de ser redundante en cuanto alguien parta la policy por comando.

**A2 y A4 mueren por excepción del driver, no por aserción, y hay que decirlo así.** El criterio del
brief es citar la aserción de cada muerte; en estos dos no existe: el test revienta en el paso de
escritura o de lectura, antes de assertear. La señal es real —`rc == 1`, y el síntoma es exactamente
el que el diseño predice para cada uno— pero es más débil que una aserción con mensaje. Es la misma
forma que el clúster 2 ya había registrado para su mutante A.

## 8.5 — Mutación ronda B · atomicidad log-estado y guard del vocabulario

**Set dirigido anotado** (con las dos correcciones de ruta del orquestador ya aplicadas):
`tests/unit/services/test_drive_sync_events.py` +
`tests/integration/test_drive_sync_event_rollback.py` +
`tests/unit/test_drive_sync_event_emission.py`, con `KB_REQUIRE_INTEGRATION=1`.
**Baseline**: `RC=0` — `36 passed`.
**Archivos mutados**: `application/services/drive_sync_events.py`
(`md5=4a09b6f3ecb6b83ea9eae5e712f5fd1d`) y `application/use_cases/sync_drive_corpus.py`
(`md5=6cbd6db889e18afc1e988a13ae44f30d`), con backup re-tomado inmediatamente antes de la ronda y
hash verificado antes de mutar y después de cada revert.

| # | Mutante | rc | Test que lo mató | Aserción citada |
|---|---|---|---|---|
| B1 | borrar el `raise RuntimeError` del guard de códigos duplicados | **1** | `test_event_vocabulary_import_guard_rejects_a_duplicated_code` | `Failed: DID NOT RAISE <class 'RuntimeError'>` |
| B2 | envolver el emisor en `try/except` | **1** | `test_file_event_failure_rolls_back_the_state_transition` | `Failed: DID NOT RAISE <class 'sqlalchemy.exc.IntegrityError'>` |
| B3 | el emisor del lote inicial pasa **después** de escribir las filas de estado | **1** | `test_file_event_failure_rolls_back_the_state_transition` | `AssertionError: la transicion persistio pese a que su evento no: el emisor quedo despues de la escritura, o alguien lo envolvio en try/except` / `assert 'Confidencial/version-nueva.docx' == 'Confidencial/version-vieja.docx'` |

**El tercer mutante que la tarea 8.5 pedía —"mover el `INSERT` a otra transacción"— NO EXISTE en
este árbol, y se sustituyó.** `PostgresDriveSyncEventLogRepository.emit` ya abre su **propia**
transacción con `engine.begin()`, igual que cada uno de los quince métodos del repositorio de sync:
no hay ninguna unidad de trabajo compartida de la cual sacar el `INSERT`. "Moverlo a otra
transacción" es literalmente el estado actual, así que el mutante sería un no-op y su supervivencia
no probaría nada. Es la misma contradicción que el clúster 4 ya declaró (desviación 2: el spec pide
"la misma transacción" y el árbol no la puede dar). Lo que sí es la propiedad real —cada sede emite
**antes** de escribir su transición, sin `except`— es lo que miden B2 y B3, y los dos mueren.

## 8.6 — Mutación ronda C · borde del keyset y selección de código por rama

**Set dirigido anotado, AMPLIADO respecto de lo que la tarea decía** (ver el hallazgo abajo):
`tests/unit/adapters/test_drive_sync_event_log_repository.py` +
`tests/integration/test_drive_sync_event_log_listing.py` +
`tests/unit/test_drive_sync_event_emission.py` + `tests/unit/test_sync_drive_corpus.py`, con
`KB_REQUIRE_INTEGRATION=1`.
**Baseline**: `RC=0` — `86 passed`.
**Archivos mutados**: `postgres/drive_sync_event_log_repository.py`
(`md5=69a24c1c8bd3eb4b5f8186875009ca52`) y `application/use_cases/sync_drive_corpus.py`
(`md5=6cbd6db889e18afc1e988a13ae44f30d`), backup re-tomado inmediatamente antes de la ronda y hash
verificado las dos veces en cada mutante.

| # | Mutante | rc | Test que lo mató | Aserción citada |
|---|---|---|---|---|
| C1 | `seq` fuera del `ORDER BY` del keyset | **1** | `test_the_page_boundary_holds_when_the_filter_changes_the_plan` (y **sólo** ése) | `AssertionError: the tied batch did not survive the boundary under this plan: ['discovered_feed', 'dispatched', 'discovered_feed']` — una fila duplicada y otra perdida |
| C2 | `seq` fuera del **predicado** (`occurred_at < :before_at`) | **1** | `test_keyset_page_boundary_neither_duplicates_nor_drops_rows_sharing_a_timestamp`, `test_the_page_boundary_holds_when_the_filter_changes_the_plan`, `test_the_page_is_ordered_newest_first_across_the_boundary` | `AssertionError: the batch has exactly one row left` / `assert 0 == 1` — el lote empatado desaparece entero |
| C3 | la rama `trashed` emite `access_lost` en vez de `removed_in_drive` | **1** | `test_a_trashed_file_emits_removed_in_drive_from_its_own_branch` | `AssertionError: la rama 'trashed' no emitio 'removed_in_drive'; la bitacora del tick fue ['chunks_archived', 'chunks_purged', 'access_lost']` |

**C1 lo mata UN solo test, y es el que el clúster 3 tuvo que inventar.** La propiedad se cumple por
el plan y no por el código si se lee por el índice de listado, cuya cuarta clave ya es `seq DESC`;
sólo leyendo a través del **otro** índice (el filtro por archivo, `(org_id, file_id, occurred_at
DESC)`, sin `seq`) el mutante queda expuesto. Reconfirmado acá contra el código que se embarca.

## Los dos hallazgos propios del clúster 8

### 1. El set dirigido que la tarea 8.6 prescribía era CIEGO al mutante de rama, y está medido

La tarea decía `test_drive_sync_event_log_repository.py` + `test_sync_drive_corpus*.py`. Con el
mutante C3 vivo, ese set exacto da:

```
uv run pytest tests/unit/adapters/test_drive_sync_event_log_repository.py \
              tests/unit/test_sync_drive_corpus.py -q --no-cov
RC=0 — 52 passed
```

**Verde con el bug adentro.** La razón es concreta: `tests/unit/test_sync_drive_corpus.py` **no
nombra `removed_in_drive` ni una vez** (`grep -c` = 0); toda la cobertura de emisión por rama vive
en `tests/unit/test_drive_sync_event_emission.py`, que el set no incluía. Y el borde del keyset vive
en `tests/integration/test_drive_sync_event_log_listing.py`, que tampoco estaba. `tasks.md` quedó
corregido con el set que sí puede matar los tres mutantes.

### 2. Un mutante que muere por `ValueError` de desempaquetado no dice qué se rompió

En la primera pasada, C3 murió con
`ValueError: not enough values to unpack (expected 1, got 0)`, porque el test extraía el evento con
`(evento,) = log.of("removed_in_drive")`. Detecta, pero no **nombra**: no dice que la rama dejó de
emitir su código ni cuál emitió en su lugar, que es el dato con el que se diagnostica. Es primo del
mutante que muere por error de tipo que el clúster 5 ya rechazó como evidencia.

Corregido en `79b0f48` con la cuenta como aserción previa. El mismo mutante ahora muere citando la
propiedad y el código intruso.

**Deuda declarada, no corregida**: ese archivo tiene **18** extracciones con la misma forma
`(x,) = log.of(...)`. Se tocó sólo la que un mutante expuso — cambiar las otras diecisiete sin un
mutante que lo justifique sería churn. Queda para el archivado.

## 8.7 — Higiene de mutación, las tres reglas

1. **Ninguna ronda antes de 8.2 y 8.3.** Se respetó, y **fue determinante**: la suite obligó a tocar
   el chart y dos tests, así que una ronda anterior habría quedado caduca. Más aún, después de la
   corrección de `79b0f48` —que toca un archivo de los sets B y C— **las rondas B y C se volvieron a
   correr enteras** contra el árbol final, con idénticos resultados. La ronda A no comparte ningún
   archivo con esa corrección.
2. **Backup re-tomado inmediatamente antes de cada ronda**, con `md5` verificado **antes de mutar y
   después de cada revert**. Todos los reverts reportaron `OK` (hash idéntico al de partida); ningún
   `MISMATCH`. Los `.c8bak` se borraron al cerrar cada ronda y `git status` quedó limpio.
3. **Revert siempre con `cp`**, jamás `git checkout --`.

**Además, cada reemplazo llevó `assert` sobre el match.** No es decorativo: el harness abortó **dos
veces** con `MISS` en vez de imprimir éxito — una porque el patrón multilínea pasado por argv
llevaba saltos LF y el archivo es CRLF, y otra porque el literal `"removed_in_drive",` aparece
**una** vez y no dos (la otra sede pasa por el veredicto). Un `.replace()` que no matchea se ve
igual que uno exitoso; el `assert` es lo único que los distingue. Todas las ediciones usaron
`io.open(..., newline="")` para no convertir CRLF a LF, y todas se verificaron con
`git diff --stat` proporcional.

## 8.8 — Cierre

| | |
|---|---|
| Commits | convencionales, subjects en español, **sin** `Co-Authored-By` ni atribución de IA |
| Push / PR / merge | **no ejecutados** — son del usuario |

## Desviaciones y contradicciones declaradas

1. **`tasks.md` traía una ruta corrupta en la fila B de la tabla de unidades**:
   `tests/integration/tests/unit/adapters/test_drive_sync_event_log_repository.py`, que es la
   concatenación de dos prefijos y no existe. Corregida.
2. **La corrección de rutas del orquestador se aplicó sólo a 8.5, no a 8.6.** El brief afirmaba que
   `test_drive_sync_event_log_listing.py` ya estaba agregado a la ronda C y en el archivo no estaba.
   Corregido, junto con el resto del set (hallazgo 1).
3. **El tercer mutante de 8.5 no existe en este árbol** (detalle en 8.5). Sustituido por B3, que mide
   la propiedad real.
4. **Dos mutantes de la ronda A mueren por excepción del driver y no por aserción** (A2 y A4). Se
   declara explícitamente en vez de presentarlos como muertes por aserción.
5. **A3 sobrevive y es equivalente**, reconfirmando lo que el clúster 2 documentó.
6. **La suite completa del backend se corrió TRES veces**, no una. La primera encontró los dos
   fallos; la segunda precede a la corrección de la aserción de `79b0f48`; la **tercera** es la que
   vale, contra el árbol que se embarca. La regla "una vez por cambio" se entiende como
   "una corrida autoritativa", y una corrida verde que precede a una corrección forzada por gate no
   es evidencia de lo que se embarca.
7. **`test:e2e` (Playwright) no se corrió en local.** Es un job del CI que ninguna unidad de este
   clúster pide y cuesta un `npm run build` en frío.
---

# Transacción de corrección del review 4R (2026-09-19)

Seis unidades de trabajo atómicas, una transacción, un commit por unidad. Cada una con su RED
observado, su evidencia ejecutada y su frontera de rollback independiente.

## U1 — Tres códigos del conjunto cerrado eran PERMANENTEMENTE ILEGIBLES

**Qué estaba mal.** `_SELECT_EVENTS` filtraba `WHERE collection_id = CAST(:collection_id AS uuid)`.
En SQL una igualdad contra `NULL` nunca es verdadera, y tres de los 25 códigos se emiten con
`collection_id` nulo porque no tienen colección a la que pertenecer: `unattributed`, `cursor_held` y
`budget_starved`. Se escribían, se cobraban la retención infinita, y **ninguna consulta del producto
podía devolverlos**. La rama de `DriveSyncEventsTable` que pinta "Fuera de toda carpeta vinculada"
era código muerto, y su test fabrica el evento, así que pasaba con y sin el defecto.

### La solución NO es la obvia, y el propio archivo decía por qué

`OR collection_id IS NULL` reintroduce el defecto que el comentario de `repository:118-120`
documenta. **Medido, no deducido** (60k filas, rol `mobeats_app`, RLS activa, `EXPLAIN (ANALYZE,
BUFFERS)`):

| Forma | Plan | Buffers | Tiempo |
|---|---|---|---|
| `collection_id = :c` (línea base) | `Index Scan` sobre `ix_..._listing` | **5** | 0,119 ms |
| `... OR collection_id IS NULL` | `Parallel Seq Scan` + `Sort` | **1116** | 38,4 ms |
| `UNION ALL` sin `LIMIT` por rama | `Parallel Append` + `Sort` | 2249 | 27,3 ms |
| `UNION ALL` con `LIMIT` por rama | `Merge Append` de dos `Index Scan` | 1151 | 11,6 ms |
| `collection_id IS NULL` sola | `Bitmap Heap Scan` + `Sort` | 1146 | 11,9 ms |

**Primer hallazgo de la medición, y no estaba en el brief**: la línea base **sólo** usa el índice
bajo RLS. El SQL del listado no nombra `org_id`; lo pone la política, y sin la política el plan es
un `Seq Scan`. Medirlo como `postgres` habría dado una conclusión invertida.

**Segundo hallazgo, el que decidió el diseño**: `collection_id IS NULL` **no puede caminar ordenado**
por `ix_drive_sync_file_events_listing`. Un `IS NULL` no es una igualdad, así que el planificador no
puede tratar la columna como constante y las pathkeys del índice no matchean el `ORDER BY`. Forzado
con `enable_bitmapscan=off` + `enable_seqscan=off`, el plan **sigue** agregando un `Sort` sobre las
10.000 filas del bucket. Un `Sort` ahí no es una ineficiencia: es el `COUNT(*)` de D4 con otro
nombre, y la retención es infinita.

### Lo que se hizo

1. **Un cuarto índice, PARCIAL**, en la migración `d3e4f5a6b7c8` (no mergeada a ningún lado, así que
   se amplía en lugar de encadenar una migración cuyo único motivo sería un bug de su hermana):
   `(org_id, occurred_at DESC, seq DESC) WHERE collection_id IS NULL`. Con él, el bucket es un
   `Index Scan` ordenado: **8 buffers, 0,081 ms**, sin `Sort`. Es compatible con el techo de D3
   justamente por ser parcial: las filas de los otros 22 códigos no pagan su escritura.
2. **Bucket APARTE, no mezclado.** `list_events(..., unattributed: bool = False)` cambia el
   predicado; `_compose_listing()` es una función de módulo para que un test pueda hacer `EXPLAIN`
   **del mismo string** que ejecuta el adaptador. No se mezcla por dos razones: el `OR` resigna el
   índice (arriba) y además pondría eventos de archivos que no son de **ninguna** colección en la
   primera página de **todas** — `unattributed` se emite una vez por archivo por cambio de feed, o
   sea que es el código de mayor volumen que hay.
3. **Alcanzable de verdad**: parámetro `unattributed` en el endpoint (la colección del path sigue
   siendo el alcance de autorización, que es lo que mantiene la ruta cubierta por
   `test_no_protected_endpoint_allows_optional_project_id`), en el hook y como control en la
   pantalla. Sin esto la rama de la tabla seguía siendo código muerto.

### RED observado

```
KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_corr_red_u1.py -q --no-cov
```

`RC=1` — `assert [] == ['unattributed']`, *"Right contains one more item: 'unattributed'"*. El RED
va **por el camino del listado**, no por `id`: es la única forma de que el defecto aparezca. Ese
archivo era temporal y se borró; su aserción vive hoy en
`test_the_listing_can_read_the_events_that_have_no_collection`.

La primera corrida dio `RC=2` por error de colección (`ImportError` de `_compose_listing`) y **no se
cuenta como RED** — pytest sale con 2 en error de colección y con 1 en fallo real.

### GREEN — comando dirigido y resultado exacto

```
KB_REQUIRE_INTEGRATION=1 uv run pytest \
  tests/integration/test_drive_sync_event_log_listing.py \
  tests/integration/test_drive_sync_event_log_rls.py \
  tests/integration/test_drive_sync_events_api.py \
  tests/integration/test_drive_sync_event_rollback.py \
  tests/unit/test_drive_sync_events_endpoint.py \
  tests/unit/test_drive_sync_event_log_port.py \
  tests/unit/test_drive_sync_event_emission.py \
  tests/unit/test_sync_drive_corpus.py -q --no-cov
```

`RC=0` — **132 passed, 0 skipped**, 15,3 s.

Frontend, con los guards transversales incluidos porque son los que cruzan archivos
(`useDriveSyncEvents`, `DriveSyncEventsTableSection`, `DriveSyncEventsTable`, la página,
el contrato de wire, `token-ledger`, `token-contrast`, `no-light-mode-tokens`,
`no-viewport-height-in-app-shell-pages`, `text-field`, `native-control-themed-background`,
`no-hardcoded-colors`): `RC=0` — **12 files, 85 passed**.

Gates estáticos: `ruff check` 0, `ruff format --check` 0 (dos archivos hubo que formatear: el gate
volvió a atrapar una aserción escrita a mano), `mypy` 0 (201 archivos), `lint-imports` 0,
`tsc --noEmit` 0, `next lint` 0.

**Evidencia de runtime**: los tests que importan son de **integración contra Postgres real**
(testcontainers, `KB_REQUIRE_INTEGRATION=1`), incluyendo los dos `EXPLAIN`. No hay `N/A`.

### Dos guards de igualdad se rompieron, y eso es lo que tenían que hacer

- `test_the_event_log_carries_exactly_the_three_declared_indexes` compara por IGUALDAD. Renombrado
  a `..._the_declared_indexes`, ahora asevera cuatro **y** que el cuarto lleva su `WHERE` —sin el
  `WHERE` sería el cuarto costo de escritura que D3 rechaza—.
- `test_list_events_is_keyword_only_and_carries_the_keyset_cursor` fija la firma del puerto.
  Actualizado, incluyendo que el default es `False`.

### Mutación (tomada contra el código que se embarca)

| # | Mutante | Resultado |
|---|---|---|
| M1 | El router deja de reenviar `unattributed` al puerto | **muere** — 1 failed / 10 passed |
| M2 | `_WHERE_NO_COLLECTION` vuelve a la igualdad (el defecto) | **muere** — 2 failed, por contenido |
| M3 | `_WHERE_NO_COLLECTION` pasa a ser el `OR` | **muere** — el plan trae `Seq Scan` |
| M4 | El índice parcial cambia a `(org_id, collection_id, occurred_at DESC)` | **muere** — vuelve el `Sort`; el ORDEN de las columnas es lo que carga, no la existencia del índice |
| M5 | El hook deja de mandar `unattributed=true` | **muere** — 1 failed / 9 passed |
| M6 | El checkbox llama al handler con `false` fijo | **muere** — 1 failed / 7 passed |

Backup re-tomado inmediatamente antes de cada ronda y hash verificado las dos veces (antes de mutar
y después de revertir); `assert` sobre el conteo de matches, así que un reemplazo que no matchea no
puede imprimir éxito.

### Frontera de rollback

Revertir el commit de U1 deja el árbol exactamente como estaba: el bucket vuelve a ser inalcanzable
y nada más cambia. El índice parcial se va con el `downgrade` de la migración (está en su lista de
drops). Ninguna otra unidad de esta transacción toca
`drive_sync_event_log_repository.py`, `useDriveSyncEvents.ts` ni `DriveSyncEventsTableSection.tsx`.

### Lo que hay que saber que se decidió

**El bucket es opt-in, y fue una decisión, no una omisión.** La alternativa —incluirlo siempre—
satisface igual de bien la letra del scenario ("es legible por el listado de esa org") y es peor en
producción: inunda la primera página de toda colección. El costo asumido es de descubrimiento, y se
paga con el control visible en la pantalla.
## U2 — `folder_listing` reintroducía SFV-001, y el comentario lo nombraba

**Qué estaba mal.** `set_folder_sync_state(..., "listando")` se escribía **antes** de emitir
`folder_listing`, y el emisor quedaba **fuera** del `try` que abre a continuación. `_emit` no tiene
`try/except` por diseño (D9), así que un fallo de escritura del log propagaba con la carpeta ya en
`listando`. La única escritura que restituye `pendiente` es el `except` de ese `try`, y la consulta
de rescate filtra **sólo** `pendiente`: la carpeta quedaba invisible para el backstop **para
siempre**, y su contenido anterior al vínculo no se listaría nunca — el único agujero que el sync
inicial existe para cerrar.

**La ironía, que es la clave.** El comentario que estaba ahí decía textualmente que emitir primero
dejaría la carpeta varada, *"el defecto de SFV-001 reintroducido para proteger el log"*. Ese
razonamiento es **correcto** para `folder_active` y `folder_listing_failed`, donde el estado escrito
es seguro, y estaba **invertido** justo para `folder_listing`, que es el único de los tres cuyo
estado es el callejón. Un comentario que nombra el defecto que está cometiendo es peor que ninguno.

### Lo que se hizo

- `folder_listing` emite **antes** de la escritura. Falla seguro: la escritura nunca se ejecuta y la
  carpeta se queda `pendiente`.
- `folder_active` y `folder_listing_failed` **conservan** el orden escribir-después-emitir, que para
  ellos es el correcto.
- El comentario se reescribió: ya no enuncia una regla única para las tres sedes, sino el criterio
  real —**qué estado es seguro quedarse**— y nombra su guard.

### RED observado

```
uv run pytest tests/unit/test_drive_sync_event_emission.py -q --no-cov \
  -k never_leaves_the_folder_in_listando
```

`RC=1` — `AssertionError: ... Quedo: 'listando'`. La aserción es que **no queda estado**, no que
quede `pendiente`: emitir primero significa que la escritura no llegó a ocurrir.

### GREEN — comando dirigido y resultado exacto

```
uv run pytest tests/unit/test_drive_sync_event_emission.py \
  tests/unit/test_sync_drive_corpus.py tests/unit/test_drive_sync_worker.py -q --no-cov
```

`RC=0` — **93 passed** (y 28 passed en el archivo de emisión con el segundo guard agregado).

### Evidencia de runtime

```
KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_event_rollback.py \
  -q --no-cov
```

`RC=0` — **3 passed, 0 skipped**, contra Postgres real. El test nuevo
(`test_a_failing_folder_listing_event_never_strands_the_folder_in_listando`) envenena
`folder_listing` con un código fuera del `CHECK` y asevera sobre la **columna**
`collections.drive_sync_state`, que es lo que la consulta de rescate lee. No es un doble: el rechazo
lo produce la migración, no yo.

### Mutación

| # | Mutante | Resultado |
|---|---|---|
| M1 | Se restituye el orden viejo (escribir `listando` y después emitir) | **muere** — 2 failed: el de unidad y el de integración |
| M2 | `folder_active` pasa a emitir ANTES de su escritura (el refactor "por consistencia") | **muere** — 1 failed; sin ese segundo guard el refactor pasaba verde y volvía a esconder la carpeta en `listando` |

### Frontera de rollback

Un único bloque de `run_initial_sync` en `sync_drive_corpus.py`, más dos tests. Revertir el commit
restituye el orden anterior sin tocar nada de U1 ni de las unidades siguientes.

### Lo que se agregó al spec

El requirement `ninguna-transicion-se-persiste-sin-su-evento` excluía a la familia Carpeta de la
formulación bidireccional, pero no decía nada del **orden** de cada una. Ahora lo dice, con el
criterio explícito (qué estado es seguro quedarse) y los dos scenarios verificados.
## U3 — `except Exception` no atrapa la cancelación, y el comentario juraba que sí

**Qué estaba mal.** `asyncio.CancelledError` hereda de `BaseException`, así que **ningún**
`except Exception` la ve, esté donde esté. El manejador que devuelve la carpeta a `pendiente` era
`except Exception`, de modo que un timeout de job o de cron dejaba la carpeta en `listando` —
invisible para el rescate, que filtra sólo `pendiente`. El comentario de ese bloque afirmaba cubrir
"un timeout" y "un OOM del worker a mitad del BFS" y **no cubría ninguno de los dos**.

Los presupuestos que lo disparan no son hipotéticos: `initial_sync` corre con `job_timeout = 1800` y
el cron dentro de `cron(..., timeout=600)`.

**El precedente está en el repo**: `infrastructure/workers/ingest.py` tiene su
`except asyncio.CancelledError` dedicado desde que un job cancelado tras **8 h 29 min** dejó una
Source en `queued` para siempre. Se siguió ese molde: rama propia **por encima** de la genérica,
limpieza best-effort con `contextlib.suppress(Exception, asyncio.CancelledError)` —para que una
limpieza fallida no **reemplace** la `CancelledError` por otra excepción— y `raise`.

### Cuatro sedes, no dos — y por qué

El brief nombraba dos: el manejador del motor y el de carpeta del cron (`sync_drive.py:447`). Al
leer el archivo aparecieron **las mismas dos líneas** en otras dos sedes: el manejador de corpus del
mismo tick y el del job `initial_sync`. Arreglar dos de cuatro es el delta parcial que el
`commit-guard` desaconseja — deja el corpus igual de inconsistente con la firma de estar arreglado.
Se arreglaron las cuatro.

La gravedad no es la misma y se dice: **sólo la del motor deja un estado varado sin salida**
(`listando`). Las otras tres pierden la fila de resumen y, en el caso del tick, se llevan puesto el
resto del barrido; el cursor no avanzó, así que el tick siguiente ve los mismos cambios.

### RED observado

```
uv run pytest tests/unit/test_sync_drive_corpus.py -q --no-cov -k cancelled_listing
```

`RC=1` — `AssertionError: una cancelacion dejo la carpeta en 'listando' ... Quedo: 'listando'`.

```
uv run pytest tests/unit/test_drive_sync_worker.py -q --no-cov -k cancelled
```

`RC=1` — **3 failed**. La primera versión moría con
`ValueError: not enough values to unpack (expected 1, got 0)`, que **no dice qué se rompió**: es el
defecto que el clúster 8 ya había declarado como deuda. Se antepuso una aserción de conteo, y el
RED pasa a decir *"una cancelacion no dejo ninguna fila de resumen ... Filas: []"*.

### GREEN — comando dirigido y resultado exacto

```
uv run pytest tests/unit/test_drive_sync_worker.py tests/unit/test_sync_drive_corpus.py \
  tests/unit/test_drive_sync_event_emission.py -q --no-cov
```

`RC=0` — **98 passed**. Gates: `ruff check` 0 (hubo que ordenar un bloque de imports), `ruff
format --check` 0, `mypy` 0 (201 archivos).

### Evidencia de runtime

```
KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_event_rollback.py \
  tests/integration/test_drive_sync_repository.py -q --no-cov
```

`RC=0` — **24 passed, 0 skipped**, contra Postgres real: el camino de `run_initial_sync` cuyo
manejador se modificó sigue vivo end-to-end.

**Lo que NO se hizo, dicho explícitamente**: no hay un test que cancele una tarea real a mitad del
BFS. La propiedad que falla es estructural —`BaseException` contra `Exception`— y los tests inyectan
la clase **real** `asyncio.CancelledError`, no un sustituto; un `task.cancel()` de verdad agregaría
sincronización frágil sin cambiar lo que se observa.

### Mutación

| # | Mutante | Resultado |
|---|---|---|
| M1 | La rama del motor vuelve a ser `except Exception` | **muere** — `Quedo: 'listando'` |
| M2 | El motor se traga la cancelación (`return` en vez de `raise`) | **muere** — `DID NOT RAISE` |
| M3 | Las dos ramas de `run_drive_sync` vuelven a `except Exception` | **muere** — 2 failed / 1 passed |
| M4 | La rama del job `initial_sync` vuelve a `except Exception` | **muere** — 1 failed / 2 passed |

Un quinto intento **abortó por `MISS`**: el patrón `except asyncio.CancelledError:` aparecía 3 veces
y el harness esperaba 1. Es el `assert` sobre el conteo de matches haciendo su trabajo — sin él, el
reemplazo habría tocado las tres sedes y el resultado se habría leído como un mutante distinto del
que se quería medir.

### Frontera de rollback

Cuatro bloques `except` nuevos, cada uno encima de su genérico, en dos archivos. Ninguna línea
existente cambió (el diff es **136 inserciones, 0 borrados**), así que revertir el commit devuelve
exactamente el comportamiento anterior y no toca ni U1 ni U2.
## U4 — La señal que justifica la retención infinita era de sólo escritura, y mentía

Son dos hallazgos que **juntos** desarman un argumento de diseño, y por eso van en una sola unidad:
arreglar uno solo deja el disparador de D3 igual de inalcanzable.

1. **`events_emitted` no tenía ningún consumidor.** Un barrido de `drive_sync_runs` devolvía sólo la
   migración, el adaptador que escribe, el docstring del puerto, tests y documentos. Ni un endpoint,
   ni una consulta, ni un lector. Y el resumen que devuelve el cron la **omitía**, así que tampoco
   llegaba al log del worker.
2. **Valía cero justo cuando importa.** Una corrida fallida persistía `events_emitted = 0` por el
   default del dataclass. El caso alcanzable y más caro es precisamente ése: un listado inicial
   grande que revienta a mitad **después** de emitir un evento por archivo — **la ráfaga que la
   señal existe para detectar**.

D3 apoya en esa columna su disparador de reapertura de la retención: *"una sola corrida con
`events_emitted > 50.000`"*. Como estaba, ese disparador **no podía dispararse nunca**. Y no es un
contador faltante: es un **valor falso persistido en una tabla append-only sin purga**, que nadie
puede corregir después.

### Lo que se hizo

- `SyncDriveCorpusUseCase.events_emitted` pasa a ser una propiedad pública. El contador vive en el
  **motor**, así que sobrevive a que el motor levante — que es exactamente el caso para el que
  existe. `_open_run` lo resetea al abrir cada corrida, así que un valor leído después de un fallo
  pertenece a la corrida que falló, no a la anterior.
- `DriveSyncRuntime.events_emitted_so_far()` (no es corutina: lee un contador ya en memoria) y su
  implementación de producción, que retiene el motor de la última corrida **sólo** para leerle el
  número. `_use_case` sigue construyendo uno nuevo por corpus a propósito —compartir el repositorio
  haría fallar la segunda toma del lock de corpus—; lo que se guarda es el objeto que ya corrió.
- Las **seis** filas de resumen de fallo (rescate, barrido y job, cada una con su rama ordinaria y
  su rama de cancelación de U3) escriben el contador real.
- El resumen del tick publica `events_emitted` (barrido), `initial_events_emitted` (rescate, **por
  separado**, mismo motivo que `initial_listed`: el listado inicial emite uno por archivo, así que
  sumarlos escondería justo la ráfaga) y `events_emitted` **por corpus** (mismo motivo que C-8: un
  corpus que emite todo y el resto nada da el mismo total que un tick parejo).

**Lo que NO cambió, y se dice**: `drained` y `dispatched` siguen en cero en una corrida fallida. Eso
sí es semántica declarada — el motor levantó antes de devolverlos y esta capa no los tiene. El
comentario que agrupaba a los tres bajo esa declaración era verdadero para dos y falso para uno;
está reescrito.

### RED observado

```
uv run pytest tests/unit/test_drive_sync_worker.py -q --no-cov \
  -k "did_emit or tick_summary_reports"
```

`RC=1` — **3 failed**: dos por contenido (*"la corrida emitio 137 eventos antes de levantar y la
fila dice 0: el disparador de D3 no se puede disparar nunca"*) y una por `KeyError:
'events_emitted'`, que es literalmente la ausencia del consumidor.

### GREEN — comando dirigido y resultado exacto

```
KB_REQUIRE_INTEGRATION=1 uv run pytest tests/unit/test_drive_sync_worker.py \
  tests/unit/test_sync_drive_corpus.py tests/unit/test_drive_sync_event_emission.py \
  tests/integration/test_drive_sync_event_log_listing.py -q --no-cov
```

`RC=0` — **111 passed, 0 skipped**. Gates: `ruff check` 0, `ruff format --check` 0, `mypy` 0.

### Evidencia de runtime

```
KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_drive_sync_event_rollback.py \
  -q --no-cov
```

`RC=0` — **4 passed, 0 skipped**. El test nuevo compara el contador del motor contra las **filas que
quedaron escritas** en Postgres después de que la corrida levantara. Contra un doble, las dos
mitades de esa igualdad las escribiría yo; contra la base, una de las dos es un hecho.

### Un guard de igualdad se rompió, y eso es lo que tenía que hacer

`test_the_sweep_summary_reports_what_each_corpus_dispatched` compara `per_corpus` por **igualdad**.
Agregar una clave lo puso rojo, que es exactamente para lo que está escrito así. Actualizado, con la
razón anotada en el propio test.

### Mutación

| # | Mutante | Resultado |
|---|---|---|
| M1 | Las seis filas de fallo vuelven a `events_emitted=0` | **muere** — 2 failed / 25 passed |
| M2 | El resumen del tick publica `0` | **muere** — 1 failed / 26 passed |
| M3 | La propiedad del motor devuelve `0` | **muere** — *"el motor dice 0 y la tabla tiene 2"* (integración) |

Un primer intento de M1 **abortó por `MISS`** (esperaba 2 matches y había 4, por la diferencia de
indentación entre las ramas ordinarias y las que están dentro del `suppress`). Es el `assert` sobre
el conteo haciendo su trabajo: sin él, el mutante habría tocado la mitad de las sedes y el resultado
se habría leído como si midiera otra cosa.

### Frontera de rollback

Una propiedad pública en el motor, un método en el protocolo del runtime más su implementación, seis
líneas en las filas de fallo y tres claves en el resumen. Revertir el commit devuelve el contador a
cero y la señal a no tener consumidor, sin tocar U1–U3.
## U5 — El cuerpo de error de Google se publicaba verbatim

**El enunciado que sobrevivió a la refutación.** El endpoint publica, en `message` y sin
transformación, hasta **300 bytes verbatim del cuerpo de error de Google** para tres caminos: 404
(`removed_in_drive`, **sólo** vía `_apply_removed_verdict`), 403 (`access_lost`) y todo lo demás
incluido 401 y 5xx (`undetermined`). Alcance: cualquier llamante con la colección en su set
resuelto, **sin permiso nombrado y sin rol de administrador**.

Lo único que carga el hallazgo es `body = response.text[:300]` (`http_drive_adapter.py:198`). La
mención de "ruta interna de la API de Drive" está **acotada a la baja por el refutador y no se
vuelve a agrandar**: el `path` es `/files/{file_id}` y `file_id` **ya es una columna publicada del
evento**.

**Se re-verificó lo que el refutador afirmó**, porque de eso dependía el alcance: no hay
transformación entre el emisor y la respuesta — `DriveSyncEventOut.from_record` hace
`message=record.message`, línea por línea. El único truncado es a 2000 caracteres, siete veces mayor
que los 300 que ya vienen, así que no recorta nada.

### Lo que se hizo

Se siguió el molde del listado de fuentes hermano (`api/routers/sources.py`), que mapea el
diagnóstico crudo a un **conjunto cerrado** y nunca publica el texto:

- `REMOVAL_DIAGNOSTICS` en `application/services/drive_sync_events.py` —el módulo que ya es dueño
  del vocabulario cerrado—, con una entrada por código. Va **keyed por código y no por tipo de
  excepción** porque el código ya se deriva del veredicto en `_apply_removed_verdict`: una
  derivación, no dos que puedan divergir.
- El error completo **no se pierde**: va al `logger.warning` de la sede, que es donde mira un
  operador que depura un archivo. La rama `undetermined` ya lo hacía; se agregó la del veredicto,
  que no tenía ninguna línea de log.
- `TRASHED_DIAGNOSTIC` mudó al mismo módulo la única copy publicada que quedaba suelta. Esa rama
  **nunca** publicó texto de Drive —no es parte del hallazgo— pero dejarla en el archivo del motor
  dejaba la copy publicada de esta familia en dos lugares.

**No hizo falta saber qué trae el cuerpo de Google**, y se dice a propósito: clasificar en vez de
publicar es correcto en los dos casos, y nada impide que mañana traiga una casilla, un grupo interno
o un detalle de cuota.

### RED observado

```
uv run pytest tests/unit/test_drive_sync_event_emission.py -q --no-cov \
  -k "googles_body or diagnostics_cover"
```

`RC=1` — y el propio mensaje de fallo muestra la fuga:

```
AssertionError: removed_in_drive publico un mensaje fuera del conjunto cerrado:
'Drive returned 404 for /files/f1: {"error":{"code":403,"message":"The user does not have
sufficient permissions for file X. Ask the domain admin sre-interno@cliente.example to grant
access","errors":[{"reason":"insufficientFilePermissions"}]}}'
```

Una corrida previa dio `RC=2` (`ImportError` del conjunto todavía inexistente) y **no se cuenta**:
un error de colección no prueba nada. Se definió primero el dato —el conjunto cerrado— y recién ahí
el RED es de contenido, contra la sede de emisión sin tocar.

### GREEN — comando dirigido y resultado exacto

```
KB_REQUIRE_INTEGRATION=1 uv run pytest tests/unit/test_drive_sync_event_emission.py \
  tests/unit/test_sync_drive_corpus.py tests/unit/test_drive_file_state_machine.py \
  tests/integration/test_drive_sync_events_api.py \
  tests/integration/test_drive_sync_event_rollback.py -q --no-cov
```

`RC=0` — **111 passed, 0 skipped**. Gates: `ruff check` 0, `ruff format --check` 0, `mypy` 0.

### Evidencia de runtime

Las dos suites de integración de arriba (endpoint y rollback, contra Postgres real) corren el camino
completo del evento: emisión, `INSERT`, lectura por el rol de aplicación y proyección al wire.

**La frontera publicada es el emisor, y eso está verificado y no supuesto**: la proyección al wire
es `message=record.message`, un pase directo sin una sola transformación. Por eso una aserción en la
sede de emisión es una aserción sobre lo que ve el llamante.

### Mutación

| # | Mutante | Resultado |
|---|---|---|
| M1 | La rama del veredicto vuelve a `message=str(error)` | **muere** — 1 failed |
| M2 | La rama `undetermined` vuelve a `message=str(error)` | **muere** — 1 failed |
| M3 | El código se fija en `access_lost` (se pierde la derivación del veredicto) | **muere** — 2 failed, incluido el test de los tres veredictos |

### Frontera de rollback

Un `dict` y una constante nuevos en el módulo de vocabulario, tres literales cambiados en
`_apply_removed_verdict` más una línea de log, y un test. Revertir el commit reintroduce la
publicación verbatim y nada más; no toca U1–U4.

### Barrido de referencias después de la acción, sin `head`

El literal de la rama de papelera cambió de lugar. `grep -rn "papelera de Drive"` sobre `apps/`,
`openspec/` y `docs/` devuelve **una sola** línea: la definición nueva. Ninguna cita colgada.
## U6 — Cuatro artefactos afirmaban una atomicidad que el código no da. Eran NUEVE

El requisito fue reformulado a "emitir ANTES de la transición", con su porqué, pero la corrección no
alcanzó a sus hermanos. El brief nombraba cuatro sitios. **El barrido encontró nueve**, y el
`commit-guard` es explícito en que un delta parcial es peor que ninguno cuando el MUST colgado
abarca varios sitios: deja el corpus igual de contradictorio, con la firma de haberlo arreglado.

| # | Sitio | Qué afirmaba | ¿Estaba en el brief? |
|---|---|---|---|
| 1 | `specs/drive-sync-event-log/spec.md` | `MUST NOT` normativo: no usar "una conexión o transacción distinta de la del motor" | sí |
| 2 | `design.md`, D9 (título) | "van en **la misma transacción**" | sí |
| 3 | `design.md`, diagrama de secuencia | Note "MISMA transacción", **y la dirección inversa** | sí |
| 4 | `ports/drive_sync_event_log_port.py` | "the event travels in the transition's own transaction" | sí |
| 5 | `design.md`, "Enfoque técnico en una frase" | "dentro de la misma transacción que escribe la transición" | **no** |
| 6 | `design.md`, fila **V1** | "en la misma transacción por org que ya abre el motor" | **no** |
| 7 | `design.md`, D9 (cuerpo) | "ocurre dentro de la **misma transacción por org**" | **no** |
| 8 | `drive_sync_event_log_repository.py`, `_truncate` | "the file transition that shares it (D9)" | **no** |
| 9 | `tests/unit/adapters/test_..._repository.py` (encabezado y un docstring) | lo mismo, dos veces | **no** |

Y un décimo, de otra clase: `tests/integration/test_drive_sync_event_rollback.py` explicaba como
**carencia** ("el spec pide la misma transacción y el árbol no la puede dar") algo que el spec ya no
pide. Prosa que se puso rancia al cambiar el spec; reescrita.

**Por qué el #1 es el grave.** Era **normativo y el árbol lo violaba**, y el propio requirement
**contiene su propia refutación**: veinte líneas más arriba explica —medido contra el árbol— por qué
no puede ser la misma transacción, y abajo lo prohibía.

**Por qué los del código importan tanto como los del spec.** Varios comentarios del motor **citan D9
como autoridad**. Quien siguiera la cita leía una garantía bidireccional que no existe, y podía
"arreglar" el adapter hacia un refactor de 16 métodos que ningún artefacto pide.

También se corrigió la **dirección** del diagrama, que era la otra mitad del error: dibujaba el
`UPSERT drive_file_state` **antes** del `INSERT` de eventos, o sea el orden opuesto al que el spec
exige y al que el código hace.

### RED observado

Esta unidad es de documentación: su RED es el **barrido**, no una suite. `grep -rn` sobre
`apps/backend/src`, `apps/backend/tests` y `openspec/changes/drive-sync-event-log` por
`misma transacción|same transaction|transition's own transaction|shares it` devolvió los nueve
sitios de la tabla. El barrido se corrió **después** de la acción y **sin `head`** —el gotcha que
este repo ya se comió dos veces el mismo día— y hoy devuelve **cero** afirmaciones colgadas: lo que
queda son menciones de otras capabilities y las tres que **nombran** la frase para explicar por qué
NO se exige.

### El guard, y que puede fallar

`test_no_artifact_claims_the_event_shares_the_transitions_transaction` fija los cuatro artefactos
que un futuro puede volver a desalinear. **Dos aserciones por archivo**, y las dos hacen falta: la
de AUSENCIA sola pasa si alguien borra el párrafo entero, y la de PRESENCIA sola pasa si alguien
agrega el texto nuevo sin sacar el viejo.

La lista de archivos es **explícita y no un barrido** a propósito: un barrido por la frase daría
falsos positivos, porque el spec y el diseño la nombran justamente para explicar por qué no se
exige.

**Declarado sin adorno**: el guard se escribió **después** de la corrección, no antes. Su capacidad
de fallar no se afirma, se midió con mutación.

### GREEN — comando dirigido y resultado exacto

```
KB_REQUIRE_INTEGRATION=1 uv run pytest tests/unit/test_drive_sync_event_log_port.py \
  tests/unit/adapters/test_drive_sync_event_log_repository.py \
  tests/integration/test_drive_sync_event_rollback.py -q --no-cov
```

`RC=0` — **36 passed, 0 skipped**. Gates: `ruff check` 0, `ruff format --check` 0 (un archivo hubo
que formatear), `mypy` 0, `lint-imports` *"Contracts: 3 kept, 0 broken"*.

### Evidencia de runtime

`N/A justificado`: esta unidad **no cambia una sola línea ejecutable**. Son docstrings, comentarios
y artefactos de OpenSpec, más un guard que lee archivos. El runtime que la rodea corre igual en la
suite de integración de arriba, que quedó verde.

### Mutación

| # | Mutante | Resultado |
|---|---|---|
| M1 | El título de D9 vuelve a "la misma transacción" | **muere** — *"design.md sigue afirmando que el evento comparte la transaccion"* |
| M2 | El docstring del puerto vuelve a la formulación vieja | **muere** — mismo mensaje, otro archivo |
| M3 | Se **borra** la formulación corregida del puerto en vez de romperla | **muere** — *"perdio la formulacion corregida"*; es el mutante que la aserción de ausencia sola dejaría vivo |

### Frontera de rollback

Prosa en cinco archivos más un test nuevo. Revertir el commit reintroduce los nueve MUSTs colgados y
no toca una línea ejecutable de U1–U5.

### Un contrato declarado del clúster 4 queda CERRADO

`apply-progress.md` traía como desviación abierta *"el spec pide la misma transacción y el árbol no
la puede dar"*. Queda cerrada acá, y **no se reescribe el registro histórico**: aquella entrada
describía lo que era cierto cuando se escribió. Es la misma disciplina que el `CLAUDE.md` del repo
pide para las mediciones en prosa — se anota el cierre, no se edita el pasado.
## Gates de la transacción de corrección — una vez, contra el código que se embarca

Los comandos son los del CI **verbatim** (`.gitlab/ci/lint.yml`, `.gitlab/ci/test.yml`), no un
subconjunto armado a mano — que es cómo un `lint:backend` rojo llegó al pipeline una vez.

| Gate | Comando | Resultado |
|---|---|---|
| ruff check | `uv run ruff check .` | RC=0 |
| ruff format | `uv run ruff format --check .` | RC=0 · 440 archivos |
| mypy | `uv run mypy src` | RC=0 · 201 archivos |
| import-linter | `uv run lint-imports` | RC=0 · *Contracts: 3 kept, 0 broken* |
| eslint | `npm run lint` | RC=0 |
| tsc | `npm run typecheck` | RC=0 |
| citas de spec | `python scripts/check-spec-citations.py` | RC=0 · *ninguna cita nueva sin resolver* |
| **suite backend** | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v -m "not memory"` | RC=0 · **2788 passed, 1 skipped**, 5:38 |
| **suite memoria** | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v -o addopts="" -m memory` | RC=0 · **16 passed**, 9:16 |
| **suite frontend** | `npm run test:coverage` | RC=0 · **170/170 archivos**, 1664 passed / 2 skipped, 7:39 |
| ci:validate | `task ci:validate` | RC=0 |
| commit-guard | `--change drive-sync-event-log --range 6c147ba..HEAD` | 1 alerta, declarada abajo |

**Docker**: server 28.1.1, verificado con `docker version` y no con puertos. La integración corrió con
`KB_REQUIRE_INTEGRATION=1`, así que **un salteo habría sido un fallo**. Los skips son los dos
exentos ya declarados (1 backend por OTel, 2 frontend).

**Conteo de archivos, que es lo que delata una corrida ciega y no el exit code.** Backend: 200
archivos reportaron y hay 203 en disco; los 3 que faltan son exactamente los `memory`
(`test_json_memory_ceiling.py`, `test_json_time_ceiling.py`, `test_xlsx_memory_ceiling.py`).
Partición exacta: 2788 + 1 skipped = 2789, y la corrida de memoria deseleccionó **2789** y ejecutó
16. Frontend: **170 reportaron y hay 170 en disco**.

**No se paralelizaron las suites pesadas entre sí** — la del frontend concurrente con la del backend
ya mató un worker de vitest por contención y dejó un archivo entero sin arrancar. Corrieron en
serie.

### Las suites completas no encontraron nada, y eso también es un dato

A diferencia del clúster 8 —donde la suite completa encontró dos fallos que ningún set dirigido
tocaba— acá los sets dirigidos por unidad ya cubrían el borde. Lo que sí atraparon los gates fue
**formato** tres veces (`ruff format --check` sobre aserciones escritas a mano) y, sobre todo,
**dos guards de igualdad** que hicieron exactamente su trabajo:
`test_the_event_log_carries_exactly_the_three_declared_indexes` (U1) y
`test_the_sweep_summary_reports_what_each_corpus_dispatched` (U4).

### La mutación se re-corrió AL FINAL, contra HEAD

La evidencia de mutación **caduca**: si un gate obliga a tocar el código después de tomarla, ya no
cubre lo que se embarca — y acá `ruff format` corrió tres veces después de rondas de mutación. Se
re-ejecutó **un mutante decisivo por unidad** contra el árbol commiteado:

| Unidad | Mutante | Resultado contra HEAD |
|---|---|---|
| U1 | `_WHERE_NO_COLLECTION` vuelve a la igualdad | **muere** — 2 failed |
| U2 | Se restituye el orden escribir-`listando`-y-después-emitir | **muere** — 1 failed |
| U3 | La rama de cancelación vuelve a `except Exception` | **muere** — 1 failed |
| U4 | Las seis filas de fallo vuelven a `events_emitted=0` | **muere** — 2 failed |
| U5 | La familia de baja vuelve a `message=str(error)` | **muere** — 1 failed |
| U6 | El título de D9 vuelve a "la misma transacción" | **muere** — 1 failed |

Backup re-tomado inmediatamente antes de cada ronda, hash verificado antes de mutar y después de
revertir, y `assert` sobre el conteo de matches. El árbol quedó idéntico: `git status` muestra
únicamente el archivo de métricas del orquestador.

### La única alerta del commit-guard, y por qué no se tocó

`openspec/metrics/sdd-cycle-times.jsonl` figura modificado y **fuera del alcance** del cambio. Ya
estaba modificado **antes** de que esta transacción empezara: es del orquestador, no de ninguna
unidad. No se staged en ninguno de los seis commits, deliberadamente — la mitad trackeada del target
de `review-start` se llena con CUALQUIER archivo modificado, así que hay que commitearlo o guardarlo
aparte **antes** de arrancar cualquier review.

### Lo que NO se corrió, dicho

- **`npm run test:e2e` (Playwright)**: job del CI que ninguna unidad de esta transacción pide y que
  cuesta un `npm run build` en frío.
- **`alembic upgrade head` contra una base de desarrollo**: la migración se ejerció por
  testcontainers en cada archivo de integración (que corre `run_alembic_upgrade`), incluido el
  índice parcial nuevo de U1.
