# Verify Report: drive-shared-drive-sync

**Fecha**: 2026-09-17 · **Rama**: `feat/drive-shared-drive-sync` (73 commits sobre `dev`, árbol limpio)
**Modo**: Strict TDD · **Store**: hybrid · **Docker**: 28.1.1 verificado con `docker version`

**Veredicto**: **PASS WITH WARNINGS** — 2 CRITICAL, 5 WARNING, 1 SUGGESTION.
**No está listo para `archive` sin resolver los dos CRITICAL.** Ninguno es un defecto de producción:
los dos son de *evidencia* y de *contrato escrito*, que es exactamente donde una suite verde no mira.

---

## 1. Evidencia ejecutada (resultado exacto, no resumen)

Todo redirigido a archivo — nunca pipeado — para no perder el exit code.

| Gate | Comando | Resultado exacto | Exit |
|---|---|---|---|
| Backend (partición `not memory`) | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v -m "not memory" --no-cov` | `2661 passed, 1 skipped, 16 deselected, 80 warnings in 1137.71s (0:18:57)` | 0 |
| Backend (partición `memory`) | `uv run pytest -v -o addopts="" -m memory` | `16 passed, 2662 deselected, 1 warning in 1494.61s (0:24:54)` | 0 |
| Frontend | `npm run test:coverage` | `Test Files 164 passed (164)` · `Tests 1622 passed / 2 skipped (1624)` · `929.69s` | 0 |
| E2E | `npx playwright test` | `18 passed, 1 skipped (1.9m)` | 0 |
| ruff check | `uv run ruff check .` | `All checks passed!` | 0 |
| ruff format | `uv run ruff format --check .` | `424 files already formatted` | 0 |
| mypy | `uv run mypy src` | `Success: no issues found in 195 source files` | 0 |
| import-linter | `uv run lint-imports` | `252 files, 1023 dependencies` · `Contracts: 3 kept, 0 broken` | 0 |
| ci:validate | `task ci:validate` | CI yml OK (8 archivos) · métricas OK · citas `48 no resueltas, ninguna nueva` | 0 |
| frontend lint | `npm run lint` | `No ESLint warnings or errors` | 0 |
| frontend typecheck | `npm run typecheck` | sin salida | 0 |
| commit-guard | `commit-guard.sh --change ... --range dev..HEAD` | `sin alertas` (5 checks OK) | 0 |

**La partición del backend es exacta**, que es el invariante que `.gitlab/ci/test.yml` exige:
`2661 + 1 + 16 = 2678` colectados en `not memory`, y `16 + 2662 = 2678` en `memory`. No hay tests
que no corra nadie.

**El único skip del backend es la exención declarada**
(`test_e2e_auto_instrumentation.py::test_opensearch_span_appears_for_lexical_search`, falta de
instrumentor OTel). Con `KB_REQUIRE_INTEGRATION=1` un salteo de integración habría fallado el job,
así que la integración se ejercitó de verdad.

**El frontend reportó 164 de 164 archivos** — contados contra el disco, no leídos del exit code, por
el incidente del `exit 0` con archivos que nunca arrancaron. Coverage: statements 91,41 %, branches
86,03 %, functions 90,13 %, lines 93,02 %; los cuatro por encima del gate de 80 %.

Backend y frontend corrieron **en serie**, nunca concurrentes.

---

## 2. Completitud de tareas

`94 de 94` puntos marcados `[x]`, `0` sin marcar. Muestreo dirigido de ~25 de los que tienen un MUST
normativo detrás; todos hacen lo que dicen salvo lo anotado en CRITICAL-1.

| Tarea | Verificación contra el código | Estado |
|---|---|---|
| 1.10–1.12 | Migración: `ENABLE` **y** `FORCE ROW LEVEL SECURITY`, `UNIQUE (id, org_id)`, FKs compuestas hacia `collections(id, org_id)` y `sources(id, org_id)`, policy `tenant_isolation_*` con `USING` y `WITH CHECK`, rol `mobeats_drive_sync` **NOLOGIN NOINHERIT**, policy angosta `drive_sync_read_cursors` de solo `SELECT` sobre `drive_sync_cursor`. **El `CHECK` de `sources.status` NO se tocó** (C2 honrado) | OK |
| 2.13 | `QueuePort.depth()` en el port y en `arq_adapter.py:151` | OK |
| 2.16 | `test_drive_sync_in_flight_ceiling_stays_below_the_janitor_staleness_window` lee las dos settings y fija la invariante; hay además `test_the_invariant_is_falsifiable_at_the_documented_boundary` | OK |
| 2.32b | `test_404_writes_removed_state_without_touching_sources_status` existe | OK |
| 2.46 | D22 en las **dos** rutas: `config - 'error'` en `chunk_repository.py:179` y `:218` | OK |
| 3.4b / 3.4c | Los dos tests de proyección existen en `test_sync_status_projection.py` | OK |
| 3.7 | D19: `strip_sensitivity_segment` vive en `api/schemas/sources.py:153`, no en el cliente | OK |
| 3.9 / 3.11 | `SyncToggle` eliminado; indicador de solo lectura con `data-testid="sync-indicator"` | OK |
| 3.10 | El test fue renombrado a `..._sincronizacion_cell_holds_the_sync_indicator` | OK en código (ver CRITICAL-2) |
| 3.13 | El comentario de `SourcesTable.tsx:117-126` dice textualmente "BY SCOPE, NOT FOR LACK OF A FIELD" | OK |
| 5.1 | El encabezado de `openspec/specs/areas-folders-levels/spec.md` retiró las cuatro exclusiones, apunta a las capabilities y **conserva** la frase de las 3 carpetas sin vincular | OK |
| 5.9 | Chart completo: 5 claves no secretas + `DRIVE_WIF_PROJECT_NUMBER` / `POOL_ID` / `PROVIDER_ID` / `DRIVE_SERVICE_ACCOUNT_EMAIL` en `configmaps.yaml`, y `DRIVE_SYNC_DATABASE_URL` por Secret. Además `test_every_drive_setting_of_settings_py_is_wired_somewhere_in_the_chart` **deriva la lista de `settings.py`** en vez de repetirla | OK |

> **Autocorrección, anotada porque es la clase de error que este repo mide.** Reporté primero que
> 5.9 omitía las `wif_*`. Era **falso**: mi grep buscaba `wif_` en minúscula y el chart las escribe
> `DRIVE_WIF_*`. Un grep que no matchea se ve exactamente igual que uno que sí. Re-verificado sin
> truncar, el hallazgo queda retirado.

---

## 3. Cobertura de los 11 deltas

**103 scenarios** en 11 archivos de spec. **Cero scenarios sin línea de verificación.**

| Delta | Scenarios | | Delta | Scenarios |
|---|---|---|---|---|
| `api-endpoints` | 15 | | `queue-arq` | 5 |
| `areas-folders-levels` | 3 | | `reingestion` | 3 |
| `drive-connector` | 12 | | `rls-multitenancy` | 4 |
| `drive-sync` | 23 | | `source-config-schema` | 12 |
| `ingestion-pipeline` | 5 | | `source-duplicate-detection` | 3 |
| `sources-management` | 18 | | | |

**112 nombres de test únicos citados**, grepeados **sin `head`** y contados con `wc -l` antes de
mirar la lista. **104 resuelven** contra un `def test_*` de Python o un título `it` / `it.each` /
`test` / `test.each` de vitest. Los 8 restantes, clasificados uno por uno:

| Nombre citado | Clasificación |
|---|---|
| `test_api_types_typecheck_clean` | **No es deuda.** El delta lo nombra sólo para decir que la cita anterior lo nombraba y no existe; el verificador vigente es `npm run typecheck`, que **corrí y dio exit 0** |
| `test_openproject_config_type_accepts_correct_fields` | ídem — reemplazado por la fixture `openProjectConfig` + `tsc` |
| `test_source_config_rejects_unknown_fields` | ídem — reemplazado por la fixture negativa `_badOpenProject` con `@ts-expect-error` |
| `test_put_folder_link_does_not_call_drive_to_validate_the_link` | **No es deuda.** Citado sólo en prosa como el verificador **invertido**; el vivo es `test_put_folder_link_calls_drive_to_validate_the_link` (`test_areas_write_surface.py:1052`) |
| `test_sincronizacion_cell_renders_a_distinct_accessible_label_per_state` | **Falso positivo de mi propio índice.** Existe como prefijo de un `it.each` (`SourceTableRow.test.tsx:208`) — el punto ciego que el `CLAUDE.md` ya documenta |
| `test_put_folder_link_links_an_unlinked_folder` | **WARNING-3** (C3, preexistente) |
| `test_put_folder_link_rejects_an_unknown_sensitivity` | **WARNING-3** (C3, preexistente) |
| `..._sincronizacion_cell_holds_the_switch` | **CRITICAL-2** (creada por este ciclo) |

**Citas por número de línea en los deltas: CERO.** La tarea 5.3 se cumplió donde importa — los 11
deltas citan por nombre de símbolo, así que no hay ninguna coordenada que el corrimiento de líneas
de este ciclo haya podido invalidar en silencio.

---

## 4. Los cuatro requirements que el ciclo INVIERTE

| Requirement | ¿El delta lo cubre? |
|---|---|
| `api-endpoints` — el PUT pasa a validar | **Sí.** El texto anterior está en un bloque `(Previously: ...)`, el nuevo MUST exige validar con degradación por configuración, y el verificador viejo fue **invertido**, no borrado |
| `sources-management` — el Switch deja de ser "sin campo de backing" | **Sí en el requirement, con un MUST colgado en su cita** — ver CRITICAL-2 |
| `sources-management` — `orden-de-columna-solo-donde-ordenar-significa-algo` | **Sí.** El motivo pasa a "por decisión de alcance, no por falta de campo", el `(Previously: ...)` registra el motivo viejo, y el comentario del código dice lo mismo |
| `sources-management` — `tipos-api-ts-espejan-contrato-backend-congelado` | **Sí.** `GoogleDriveConfig` += 3 campos y `SyncStatus` como union literal de 7; `types/api.test.ts:230-244` afirma `toHaveLength(7)`, `new Set(...).size === 7` y que `SYNC_STATUS_LABELS` tiene exactamente esas 7 claves |
| `areas-folders-levels` — cae el "fuera de alcance declarado" | **Sí, y ya aplicado en la rama**. El encabezado apunta a capabilities, no a rutas de archivo que todavía no existen |

---

## 5. Hallazgos

### CRITICAL-1 — La evidencia de mutación de la tarea 4.5 **caducó** contra el código que se embarca

La tarea 4.5 está marcada `[x]` y su tabla en `apply-progress.md:1606` se titula *"mutation, at the
END, against the code that ships"*. Se corrió en el commit `da932e3`. **Ocho commits posteriores
modificaron los archivos exactos que esas rondas mutaron:**

| Ronda | Archivo mutado | ¿Tocado después de `da932e3`? |
|---|---|---|
| 1 — un veredicto 403 devuelve `GONE` | `application/services/drive_file_transitions.py` | **SÍ** — `68d596d` (+30 / −7) |
| 2 — `should_suspend` siempre `False` | `application/services/drive_file_transitions.py` | **SÍ** — `68d596d` |
| 3 — el levantado resuelve CON caché | `application/use_cases/sync_drive_corpus.py` | **SÍ** — 8 commits (`4d42170`, `68d596d`, `8507e74`, `55c282e`, `a6a8329`, `359ebf1`, `108b136`, `5ec31c5`) |
| 4 — `ingestion_error` pierde contra `synced` | `api/schemas/sources.py` | No — **sigue válida** |
| 5 — 5xx deja de mapear a `DriveUnavailable` | `infrastructure/adapters/drive/http_drive_adapter.py` | No — **sigue válida** |

Verificado: `git merge-base --is-ancestor da932e3 68d596d` devuelve verdadero. Los md5 registrados en
la tabla (`8f36ade7…` para `drive_file_transitions.py`, `d6601995…` para `sync_drive_corpus.py`)
**ya no coinciden** con los del árbol (`d8e9f4b1…` y `cfc0cfbc…`). No hay ninguna re-corrida
registrada: `apply-progress.md` termina en la fase 5 y no contiene evidencia de mutación posterior a
esa tabla.

**Por qué importa, y por qué la suite verde no lo tapa.** Las rondas 1 y 2 son precisamente las dos
que la propia tarea 4.5 declara **fronteras de seguridad** (la guarda 403/404 de 2.31 y la decisión
de suspender de 2.35). El `CLAUDE.md` del repo escribe la regla textualmente: *"La mutación se corre
AL FINAL, contra el código que se embarca. La evidencia de mutación caduca: si un gate obliga a
tocar el código después de correrla, ya no cubre lo que se commitea."* Y la razón por la que existe
está medida en este mismo repo: la mutación encontró tres tests que pasaban por una razón distinta a
su nombre, y ninguno lo vio una suite verde.

**Atenuante, dicho con precisión.** Para la ronda 3 comprobé que el objetivo mutado (`use_cache`, en
las líneas 606 y 1311-1357) **no** cae dentro de los hunks posteriores (321-336 y 360-400), así que
esa conclusión probablemente siga valiendo. Para las rondas 1 y 2 **no puedo afirmar lo mismo**:
`68d596d` reescribió 30 líneas de `drive_file_transitions.py`, que es el archivo entero de la
máquina de transiciones.

**Qué falta**: re-correr las rondas 1, 2 y 3 contra `HEAD` y registrar el resultado.

### CRITICAL-2 — Una cita de verificador que **este ciclo volvió falsa**, y que ningún gate puede atrapar

`openspec/changes/drive-shared-drive-sync/specs/sources-management/spec.md:114-117` cita como
verificador del scenario *"el header renombrado ya no miente sobre el dato que etiqueta"* el nombre
`test_source_table_row_estado_cell_holds_the_status_chip_and_sincronizacion_cell_holds_the_switch`,
con el paréntesis *"(**MUST renombrarse** al dejar de haber Switch)"*.

La tarea 3.10 está marcada `[x]` y **el renombre sí se hizo**: el test vivo es
`test_source_table_row_estado_cell_holds_the_status_chip_and_sincronizacion_cell_holds_the_sync_indicator`
(`apps/frontend/tests/unit/components/SourceTableRow.test.tsx:144`). El delta conservó el nombre
**viejo** y lo dejó con un paréntesis que se lee como trabajo pendiente cuando ya está hecho. Al
archivar, este bloque reemplaza el requirement de `openspec/specs/sources-management/spec.md:975-977`
y el corpus queda citando normativamente un verificador **que no existe**.

**Y no lo atrapa ningún gate — verificado, no supuesto.** `scripts/check-spec-citations.py` usa
`CITATION_RE` **por línea**. Acá el marcador de verificación está solo en su línea y los dos nombres
van en líneas de continuación, así que el grupo capturado es **vacío** y `NAME_RE` no encuentra nada.
Lo reproduje con el regex del propio script: la cita es **invisible** para el gate. Por eso tampoco
figura en `.citation-baseline.json` — nunca hizo falta silenciarla. `task ci:validate` da exit 0 y
`commit-guard` reporta "sin alertas", y las dos cosas son ciertas y ninguna cubre esto.

Es exactamente la familia que las tareas 5.2 y 5.3 —las dos marcadas `[x]`— existen para cerrar, y
la que el `CLAUDE.md` mide al 10 % de 1062 citas únicas.

**Qué falta**: reemplazar el nombre viejo por el nuevo en el delta y borrar el paréntesis de
"MUST renombrarse". Un renglón.

### WARNING-1 — El ciclo no dejó **ningún** artefacto de review, y SFV-002 no existe por escrito

- No hay `openspec/changes/drive-shared-drive-sync/reviews/` (otros cambios archivados sí lo tienen:
  `conversation-domain-backend`, `source-duplicate-detection`, entre otros).
- No hay lineage en `.git/gentle-ai/review-transactions/v1/` — hay 6 lineages y **ninguno** es de
  este cambio.
- `grep -rn "SFV-002" openspec/ docs/` devuelve **cero**.
- `apply-progress.md` termina en la fase 5: el review 4R, la tanda de refutación, la transacción de
  corrección y el validador acotado **no tienen ningún registro escrito** en el directorio del cambio.

Lo único que los registra son **5 filas del ledger de métricas**, que dicen que ocurrieron pero no
qué encontraron.

**Consecuencia concreta para el archive**: el gate de archivado valida un receipt ligado al
contenido; sin receipt el resultado es `missing`, que exige arrancar un `review/start` explícito en
vez de seguir de largo. Y SFV-002 —la única reserva que quedó **sin arreglar**— sobrevive sólo en el
prompt del orquestador: nadie que lea el repo dentro de un mes la va a encontrar.

*(Nota: la memoria del proyecto ya registra que las cadenas de review de este repo nunca avanzan más
allá del génesis, así que esto probablemente sea una limitación conocida del tooling y no un olvido.
Un receipt **no se escribe a mano**.)*

### WARNING-2 — Un delta se contradice a sí mismo sobre la cardinalidad del conjunto cerrado

En `sources-management/spec.md`, el mismo archivo dice:

- `:29` — *"otro conjunto cerrado (`SyncStatus`, **siete** valores)"*
- `:234-235` — *"no obliga a la UI a contemplar los **siete** casos"*
- `:127` — *"#### Scenario: los **cinco** estados de sync son visualmente distinguibles"*
- `:129` — *"**GIVEN** **cinco** filas, una por cada estado normado del conjunto cerrado"*

La implementación usa **siete**: el `it.each` de `SourceTableRow.test.tsx:196-215` tiene una fila por
valor, y `..._labels_are_all_different_from_each_other` prueba que las siete etiquetas son siete
textos distintos — una guarda explícita contra el caso en que las siete filas pasaran con la misma
etiqueta. Va en la dirección segura (la implementación entrega de más), pero el texto normativo queda
inconsistente con su propio archivo y el scenario archivado dirá "cinco".

### WARNING-3 — Dos citas colgadas preexistentes que el delta arrastra con un MUST activo

`api-endpoints/spec.md:43` dice *"**Ambos MUST actualizarse** para inyectar un doble de `DrivePort`"*
nombrando `test_put_folder_link_links_an_unlinked_folder`, y `:84` nombra
`test_put_folder_link_rejects_an_unknown_sensitivity`. Grep sin `head` sobre todo el repo: aparecen
**sólo** en markdown, en ningún `.py`.

Está **declarado** en `tasks.md` §0.4 (C3) como *reportado, no resuelto*, y anotado para que el
archive lo levante, así que no es una omisión. Lo señalo porque el MUST sigue **activo** en el texto:
pide actualizar algo que no existe. También es invisible al gate (`api-endpoints:50` es la segunda
cita de captura vacía que encontré).

### WARNING-4 — El MUST del techo por corrida no dice lo que la implementación hace

`drive-sync/spec.md:28` conserva: *"Cada corrida MUST respetar un **techo configurable de ítems
procesados**"*. En el código el techo acota el **despacho**
(`sync_drive_corpus.py:819` — `budget = max(0, self._max_in_flight - await self._queue.depth())`);
la etapa de **drenar** (`_drain`, `:534`) no está acotada por ese techo.

La reconciliación existe y es correcta —`tasks.md` §0.3 explica que `max(0, TECHO − profundidad)`
nunca supera el techo, y que el test se escribe con profundidad 0, el caso donde las dos lecturas
coinciden— pero **vive en `tasks.md`, que no es normativo**, y no en el delta. Compárese con R3, que
sí lleva su salvedad **adentro** del delta de `drive-connector`, que es donde un lector del
requirement la va a encontrar. Un renglón en el delta lo cierra.

### WARNING-5 — Tres commits de producción quedaron fuera de lo que vio el review 4R

El review vio `dev..HEAD` en su momento. Posteriores a ese punto y con cambio de código real:

- `108b136` — fix de SFV-001: +34 / −2 en `sync_drive_corpus.py` y +11 en `sync_drive.py`.
- `5ec31c5` — 10 líneas de docstring en `sync_drive_corpus.py`.
- `f245163` — +26 / −9 en `test_rls_multitenancy.py` (la guarda de policies pasa a mirar la FORMA).

Revisé los tests que `108b136` agrega y **no son vacuos**: tres tests con pares positivo/negativo
(`folder_states == "pendiente"`, `list_pending_initial_syncs() == [(ORG, COLLECTION)]` y su compañero
`== []` en la ruta exitosa). Están cubiertos por la suite que corrí. Lo anoto porque SFV-001 se
arregló **después** del validador acotado, que por contrato no itera: ese fix no pasó por ninguna
validación acotada propia.

### SUGGESTION-1 — Las citas por línea de `tasks.md` quedaron rancias

Los deltas están limpios (0 citas por línea). `tasks.md` no:

| Cita en `tasks.md` | Apunta hoy a |
|---|---|
| `areas.py:704` (§2.2, §Work Units) | la ruta `/areas/{area_id}/subareas` |
| `areas.py:722` (§2.2) | `subarea_id = str(uuid.uuid4())` |
| `test_areas_write_surface.py:845` (§2.4, §0.5) | `body = resp.json()` |
| `chunk_repository.py:143` (§0.6, §2.46) | un comentario; el `UPDATE` real está en `:179` |
| `SourceTableRow.tsx:113` (§0.6, §3.9) | una línea de `import` |
| `sources.py:1108` (§2.33) | un comentario de CREATE |
| `settings.py:329` (§2.16) | otra setting |
| `SourceTableRow.test.tsx:121` (§3.10) | archivo no resuelto por esa ruta |

`tasks.md` no es normativo y se archiva como registro de planificación, así que no bloquea. Pero la
tarea 5.3 dice *"re-grepear las citas por número de línea de **todo archivo** al que se le insertó un
bloque"* y nombra explícitamente `test_areas_write_surface.py` y `chunk_repository.py`: se cumplió en
los deltas y no en `tasks.md`.

---

## 6. Deuda declarada — estado conocido, NO incumplimiento

Verificada una por una; ninguna se ablandó.

| Ítem | Verificación |
|---|---|
| **R3 — `files.export` sin evidencia real** | El rótulo está en `drive-connector/spec.md:108-121` y dice textualmente *"NO ESTÁ EJERCITADO CONTRA LA API REAL DE DRIVE"* y *"Un doble NO es evidencia de integración"*. **No ablandado.** Lo cierra un Google Doc en la unidad de Tekiio, no código |
| **`DRIVE_SYNC_MAX_IN_FLIGHT = 20` sin medición** | El test fija la invariante `N · p95 < 0,5 · reconcile_stale_after_seconds` con `ASSUMED_P95_SECONDS = 60` declarado como suposición, más un segundo test que prueba que la invariante es falsable en el borde. El "sin medir" está además en `values.yaml:409` y en el runbook |
| **R9 — obligación de eliminación a pedido** | Anotado en `drive-sync/spec.md:179-190`: pregunta abierta de §8.1, *"Esto NO se cierra con un test"* |
| **`mobeats_drive_sync` nace NOLOGIN** | `CREATE ROLE ... NOLOGIN NOINHERIT` en la migración; el `ALTER ROLE ... LOGIN PASSWORD` documentado en `secrets.yaml:139-153`, `values-local.yaml:31-33` y el runbook |
| **Cinco límites residuales del review (C-2, C-6, C-7, C-8, head de Alembic)** | Declarados. Confirmo el head de Alembic: hay **dos** revisiones (`20260916_0001_..._drive_sync_state` y `20260917_0002_..._drive_sync_pending_folders`), así que los entornos necesitan `alembic upgrade head` |
| **SFV-001** | Arreglado en `108b136` + invariante en `5ec31c5`, con tests reales |
| **SFV-002** | Reportada, no arreglada — **pero sin ningún registro escrito**: ver WARNING-1 |

---

## 7. Strict TDD

| Check | Resultado |
|---|---|
| Tabla de evidencia TDD reportada | **Sí** — una por batch (8 batches), en `apply-progress.md` |
| Tests que no tuvieron RED | **Enumerados honestamente**, no omitidos: hay secciones *"Tests with no RED, listed honestly"* en 4 batches, cada caso justificado (guardas sobre una ausencia) y con **mutación** como sustituto de falsabilidad |
| RED confirmado (los archivos existen) | Sí — los 32 archivos de test creados/modificados existen |
| GREEN confirmado (pasan hoy) | Sí — 2661 + 16 + 1622 + 18, exit 0 en las cuatro suites |
| Calidad de aserciones | **0 tautologías** en los 32 archivos cambiados. 2 aserciones sobre colección vacía, las dos con compañera no-vacía en el mismo test (`test_drive_sync_repository.py:268`, `test_ingest_drive_source.py:170`) — no son defectos |
| Mutación | Ver **CRITICAL-1** |

### Distribución por capa (archivos de test cambiados por el ciclo)

| Capa | Archivos |
|---|---|
| Unit (backend, pytest) | 16 |
| Integración (backend, testcontainers) | 11 + 1 de soporte |
| Unit/componente (frontend, vitest + testing-library) | 3 |
| E2E (playwright) | 0 nuevos; los 19 existentes corren verdes |

---

## 8. Lo que NO pude verificar, y por qué

1. **`files.export` contra la API real de Drive** — no hay ningún nativo de Google en la unidad de
   prueba. Es R3 y está declarado como tal; los dos scenarios corren contra `FakeDrive.export`.
2. **El p95 real por documento** — requiere un corpus representativo y un servicio de embeddings
   real; ninguno existe en este entorno. El `20` sigue sin medición, como el propio ciclo declara.
3. **El chart renderizado contra un cluster** — verifiqué plantillas y `values` por lectura y con
   `test_drive_chart_wiring.py`, pero no corrí `helm template` ni un deploy. El paso manual
   `ALTER ROLE mobeats_drive_sync LOGIN PASSWORD` tampoco se ejerció en ningún entorno.
4. **El receipt del review** — no existe ningún artefacto que validar (WARNING-1), así que no pude
   comprobar la cadena ni el alcance del target. **No lo escribí a mano y no hay que escribirlo.**
5. **El contenido de SFV-002** — no está registrado en ningún lado del repo; sólo conozco el resumen
   de una línea del brief. No pude contrastarlo contra el código.
6. **`_ProductionRuntime`** — el propio `apply-progress` declara que ningún test lo construye de
   verdad; lo confirmo como límite heredado, no lo cerré.
7. **Las mutaciones de CRITICAL-1** — no las re-corrí: soy de verificación, y correr una mutación
   implica editar código de producción aunque sea para revertirlo con `cp`. La decisión es del
   orquestador.

---

## 9. Veredicto

**PASS WITH WARNINGS — el cambio NO está listo para `archive` todavía.**

La implementación está en muy buen estado: 4.317 tests verdes en cuatro suites, todos los gates
estáticos en cero, 103 scenarios con verificador, la partición del backend exacta, C1 y C2 resueltos
y visibles en el código, y la deuda declarada anotada en el lugar donde un lector del requirement la
encuentra. **No encontré ningún defecto de comportamiento.**

Lo que falta es de **evidencia** y de **contrato escrito**, que es justamente lo que una suite verde
no puede ver:

1. **CRITICAL-2 (barato, un renglón)** — corregir el nombre del verificador en
   `sources-management/spec.md:116`. Sin esto el archive publica un MUST colgado que ningún gate
   atrapa.
2. **CRITICAL-1 (caro pero acotado)** — re-correr las rondas de mutación 1, 2 y 3 contra `HEAD`.
   Las rondas 1 y 2 son las dos fronteras de seguridad que la propia tarea 4.5 nombra.
3. **WARNING-1** — decidir qué hacer con la ausencia total de artefactos de review. Como mínimo,
   dejar SFV-002 escrito en algún lado del repo antes de archivar: hoy se pierde.
4. **WARNING-2 y WARNING-4** — dos renglones de texto en los deltas, mientras estén abiertos.

Con CRITICAL-1 y CRITICAL-2 cerrados, y SFV-002 anotado, el cambio queda listo para `archive`.

---

## 10. Addendum de cierre — los cuatro bloqueos, resueltos

Escrito despues del veredicto, por el orquestador. **No reabre la verificacion**: registra que
paso con cada item que el veredicto dejo abierto, con el commit que lo cierra.

| Item | Commit | Estado |
|---|---|---|
| **CRITICAL-2** — cita al nombre viejo del test | `382f219` | **cerrado** |
| **WARNING-2 y WARNING-4** — dos contradicciones de texto en los deltas | `5e009b5` | **cerrado** |
| **CRITICAL-1** — evidencia de mutacion caducada | `800bb59` | **cerrado** |
| **WARNING-1** — cero artefactos de review, SFV-002 sin rastro | `fba4257` | **cerrado** |

### CRITICAL-1 — las tres mutaciones, re-corridas contra HEAD

Verde de partida del mismo set dirigido, con `KB_REQUIRE_INTEGRATION=1` y Docker 28.1.1:
`94 passed in 126.44s`, exit 0. La integracion **corrio**, no se auto-salteo.

| Ronda | Mutacion | Resultado |
|---|---|---|
| 1 | 403 -> `GONE` | **muerto**, `3 failed, 46 passed`, exit 1 |
| 2 | `should_suspend` siempre `False` | **muerto**, `12 failed, 37 passed`, exit 1 |
| 3 | levantado **con** cache (`use_cache=True`) | **muerto**, `2 failed, 46 passed` + `1 failed, 28 passed`, exit 1 |

Los tres murieron **por asercion**, no por exit code —que no distingue un fallo real de un error de
coleccion—. Rondas 4 y 5 no se repitieron **con prueba, no con suposicion**: los md5 de
`api/schemas/sources.py` (`ea615b45...`) y `http_drive_adapter.py` (`cc03b274...`) son exactamente
los que la tabla de 4.5 registro. Los cuatro md5 fueron re-verificados por el orquestador contra el
arbol, no leidos del reporte del agente.

**Hallazgo sobre el registro, no sobre el codigo**: la ronda 3 parecia haber perdido cobertura
—2 muertes donde 4.5 anotaba 3— porque **la tabla de 4.5 no anotaba que set dirigido corrio**. El
unit faltante vive en otro archivo y murio al incluirlo. La nueva tabla si lo anota, o sea que es
reproducible.

### WARNING-1 — el ledger del review existe

`openspec/changes/drive-shared-drive-sync/reviews/ledger.md`. Incluye **SFV-002**, que hasta ese
commit no existia en ningun archivo del repo.

**No es un receipt y el archivo lo dice.** Ningun gate lo valida y no habilita ninguna compuerta de
lifecycle. Los seis lineages del store siguen siendo genesis-only, asi que no habia un receipt
validable que obtener; lo que se reparo es la ausencia de registro, no la ausencia de receipt.

### Un defecto NUEVO, abierto a proposito

El punto ciego de `scripts/check-spec-citations.py` que hizo invisible a CRITICAL-2 es **2x mas
grande de lo que el veredicto sugeria**: `CITATION_RE` se aplica **linea por linea**, y hay **102
citas en `openspec/specs` con el grupo capturado vacio**. Ninguna esta en el baseline, porque el
gate nunca las miro.

Queda **ABIERTO**, documentado como modo de falso NEGATIVO en el docstring del checker, con el
procedimiento para cerrarlo. La razon de no cerrarlo aca: consumir las continuaciones suma ~102
citas de golpe, y las que no resuelvan obligan a regenerar el baseline —o sea mezclar *arreglar el
checker* con *perdonar deuda nueva sin triage*, que son dos decisiones distintas.

**Mientras siga asi, `OK: ninguna cita nueva sin resolver` NO significa que no haya citas colgadas.
Significa que no hay entre las que el checker mira.**

### WARNING-5 sigue vigente, y crecio

El review 4R no cubre hoy **siete** commits: los tres que el veredicto ya nombraba (`f245163`,
`108b136`, `5ec31c5`) mas los cuatro de este addendum. Segun la tabla de accion de receipts esto es
`scope-changed`, que pide lineage nuevo y **no** reapertura. Como no hay ningun receipt que
invalidar, la consecuencia practica es que **el gate de lifecycle no tiene nada que validar al
archivar** — el mismo estado en el que el ciclo empezo, declarado en vez de supuesto.

De los cuatro commits nuevos, tres tocan solo markdown y uno solo un docstring. **Cero `src/`
tocado**: la ronda de mutacion revirtio byte a byte con `cp` y `md5sum` verificado las dos veces.

### Veredicto revisado

**Los cuatro bloqueos estan cerrados. El cambio queda listo para `archive`.**

Sigue sin haber ningun defecto de comportamiento, y las dos fronteras de seguridad que 4.5 nombra
—la guarda de 403/404 y la decision de suspension— tienen hoy evidencia de mutacion valida contra el
codigo que se embarca.
