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
