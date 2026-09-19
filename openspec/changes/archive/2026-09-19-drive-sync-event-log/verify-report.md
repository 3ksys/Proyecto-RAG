# Verify report — `drive-sync-event-log`

| | |
|---|---|
| **Fecha** | 19 de septiembre de 2026 |
| **Rama / target** | `feat/drive-sync-event-log`, `merge-base(origin/dev, HEAD)..HEAD` = `2dadc79..ee489ee` |
| **Alcance medido** | **37 commits, 62 archivos, 15.434 inserciones / 89 borrados** |
| **Carril** | Grande |
| **Modo** | `hybrid` — este archivo + topic Engram `sdd/drive-sync-event-log/verify-report` |
| **Veredicto** | **PASS WITH WARNINGS** — toda la evidencia ejecutable en verde; **archivado BLOQUEADO** por 1 CRITICAL de documentación normativa |

> **Verificación independiente.** No se reutilizó ningún resumen: los requirements y scenarios se
> contaron sobre los archivos, cada verificador citado se grepeó contra el árbol, y cada suite se
> corrió en esta sesión. Donde el brief del orquestador contradice al árbol, gana el árbol y se
> dice cuál era la afirmación.

---

## 1. Evidencia ejecutada — resultado exacto

Docker server **28.1.1** verificado con `docker version` (nunca por puertos). Backend con
`KB_REQUIRE_INTEGRATION=1`, así que un salteo de integración por falta de infraestructura habría
sido un fallo y no un verde.

| Gate (verbatim del CI) | Comando corrido | Resultado exacto |
|---|---|---|
| `lint:backend` 1/4 | `uv run ruff check .` | `All checks passed!` — **exit 0** |
| `lint:backend` 2/4 | `uv run ruff format --check .` | `440 files already formatted` — **exit 0** |
| `lint:backend` 3/4 | `uv run mypy src` | `Success: no issues found in 201 source files` — **exit 0** |
| `lint:backend` 4/4 | `uv run lint-imports` | `Contracts: 3 kept, 0 broken` (259 archivos, 1070 dependencias) — **exit 0** |
| `lint:frontend` 1/2 | `npm run lint` | `No ESLint warnings or errors` — **exit 0** |
| `lint:frontend` 2/2 | `npm run typecheck` | `tsc --noEmit`, sin salida — **exit 0** |
| `lint:spec-citations` | `python scripts/check-spec-citations.py` | `citas tipadas: 1212 / no resueltas: 45`; `OK: ninguna cita nueva sin resolver` — **exit 0** |
| `test:backend` | `uv run pytest -v -m "not memory" -o addopts="" --durations=15` | **`2788 passed, 1 skipped, 16 deselected` en 387,15 s (6:27)** — **exit 0** |
| `test:backend:memory` | `uv run pytest -v -o addopts="" -m memory` | **`16 passed, 2789 deselected` en 577,89 s (9:37)** — **exit 0** |
| `test:frontend` | `npm run test:coverage` | **`Test Files 170 passed (170)` · `Tests 1664 passed, 2 skipped (1666)`** en 454,44 s — **exit 0** |
| build de producción | `npm run build` | **exit 0**, ruta `/drive-sync-log` emitida (8 kB / 138 kB first load) |
| `task ci:validate` | `task ci:validate` | **exit 0** |

**Sin pipear el runner** en ninguna corrida: salida redirigida a archivo y `EXIT=$?` apendeado, para
que un `tail` no le robe el exit code.

**El único skip del backend es el exento declarado**:
`tests/integration/observability/test_e2e_auto_instrumentation.py::test_opensearch_span_appears_for_lexical_search`
(falta de instrumentor OTel). Ningún test de integración de este cambio se salteó.

**La partición `memory` / `not memory` es exacta**, que es la condición para que no haya tests que
no corra nadie: `2788 passed + 1 skipped + 16 deselected = 2805` y `16 passed + 2789 deselected = 2805`.

**Se contaron los archivos que reportaron aserciones, no sólo el exit code** (vitest puede salir 0
con archivos enteros que nunca arrancaron): **170 de 170** archivos pasaron, contra 167 archivos
`*.test.ts(x)` bajo `tests/` en disco — o sea que ninguno quedó sin arrancar. **Las dos suites
pesadas no se corrieron en paralelo**: backend, después memoria, después frontend.

**Cobertura del frontend** (el gate de 80% de `vitest.config.ts` corrió de verdad, porque la orden
es `test:coverage`): `Statements 91,79% (2215/2413)` · `Branches 86,18% (1572/1824)` ·
`Lines 93,41% (2056/2201)` · `Functions 90,75%`. Por encima del umbral en las cuatro.

> **Desviación declarada de la orden de CI**: el backend se corrió con `-o addopts=""`, o sea **sin
> coverage**, que es la regla escrita del repo para local (el coverage cuesta 2,4× y no hay
> `--cov-fail-under` global; la unidad de cobertura acá es la mutación). El comando de CI es idéntico
> salvo ese flag. Nota de calibración: **la suite sin memoria tardó 6:27, no los ~37 min que dice el
> `CLAUDE.md`** — ese número está rancio.

---

## 2. Cobertura de los deltas — requirements y scenarios reales

**Contados sobre los archivos, no sobre el resumen de nadie:**

| Delta | Requirements | Scenarios |
|---|---:|---:|
| `specs/drive-sync-event-log/spec.md` | 10 | 33 |
| `specs/api-endpoints/spec.md` | 2 | 10 |
| `specs/drive-sync/spec.md` | 4 | 10 |
| `specs/rls-multitenancy/spec.md` | 2 (1 MODIFIED + 1 ADDED) | 8 |
| `specs/frontend-app-shell/spec.md` | 1 | 2 |
| **Total** | **19** | **63** |

> **Corrección al brief y a `tasks.md`.** Los dos afirman **"17 requirements, 44 scenarios"**
> (`tasks.md:9`). Es **falso**: son **19 y 63**. El brief heredó el número de `tasks.md`, que se
> escribió antes de que el spec creciera. No cambia ninguna conclusión, pero una verificación que
> declarara "44/44 cubiertos" habría dejado 19 scenarios sin mirar.

### Verificadores citados, grepeados contra el árbol

Los 63 scenarios declaran **71 citas** de verificador, **67 nombres únicos** (52 pytest, 19 vitest;
3 scenarios declaran explícitamente que su verificador es el typecheck o un grep, no un test).

| Chequeo | Resultado |
|---|---|
| Citados y **no existen** en el árbol | **0 de 67** |
| Marcados **EXISTENTE** y no existían en el merge-base | **0 de 6** |
| Citas pytest **observadas PASSED** en la corrida de hoy | **52 de 52** |
| Citas vitest **observadas PASSED** en la corrida de hoy | **19 de 19** |

Las vitest se re-corrieron con `--reporter=verbose` sobre los 13 archivos involucrados, porque el
reporter por defecto no imprime nombres de test en verde: un "170 files passed" no es evidencia de
que un test **nombrado** haya corrido. Resultado: `7 passed (7) / 62 tests` y `6 passed (6) /
29 tests`, todos verdes.

**Las dos direcciones del control de marcas, buscadas como pide el brief:**

- *marcado "a crear" y ya existía al merge-base*: **0 casos reales**. Los 2 que levantó el barrido
  inicial son falsos positivos: son los nombres citados dentro del propio bloque de corrección del
  delta `rls-multitenancy` (líneas 14-15), que es justamente donde el ciclo **repara** cuatro marcas
  "a crear" mentirosas del spec vivo.
- *citado como existente y no existe*: **0 casos**. Además el cambio corrige una marca rancia en el
  spec vivo `openspec/specs/api-endpoints/spec.md`
  (`test_openapi_exposes_no_manual_sync_trigger_endpoint`, de "a crear" a "EXISTENTE"), que es
  exactamente la higiene correcta.

**Citas por número de línea a `sync_drive_corpus.py`**: ninguna en los cinco archivos de `specs/`.
Los deltas resuelven los 25 puntos de emisión **por nombre de símbolo**, que es lo que el propio
spec y `tasks.md §0.2` exigen. Las dos citas por línea que quedan viven en `proposal.md` y
`design.md`, que **no** se archivan como spec (ver SUG-2).

---

## 3. Completitud de tareas — verificada, no contada

**65 de 65 marcadas `[x]`, 0 sin marcar.** Se verificó lo que cada tarea *afirma*, no que tenga la
marca. Muestreo dirigido a las tareas cuyo enunciado es una afirmación falsable:

| Tarea | Afirma | Contra el árbol |
|---|---|---|
| 1.2 | guard de import-time "calcado de `api/schemas/sources.py:97-102`" | OK — el guard existe en `:97-102` y el nuevo lo espeja |
| 0.1 / 1.2 | `EVENT_CODES` tiene 25 miembros, sin número mágico | OK — 25 literales; el guard compara conjuntos, no `len(...) == 25` |
| **2.3** | "los 3 índices de D3 y **sólo esos** — ninguno más en el `upgrade`" | **FALSO — hay 4** (ver WARN-3) |
| 2.4 | grants asimétricos, `UPDATE`/`DELETE` a nadie | OK — migración `:279-280`, sin `UPDATE` ni `DELETE` |
| 2.11 | arrastre del retiro, grep sin `head` **después** del borrado | OK — re-ejecutado hoy: **cero** referencias a `consecutive_failures` / `last_dispatched_at` en `openspec/specs/`, y en `src/` sólo la migración que las dropea más comentarios que declaran su ausencia |
| 4.10 | `except` **por consulta** (no uno único) y lista ligada antes del `try` | OK, y sus dos tests verdes |
| 6.3 | reusar `TablePagination` y botón de orden en el `<th>` | Desviación **ya declarada en la propia tarea**, verificada correcta: `TablePagination` exige `totalItems`, o sea el total que D4 prohíbe devolver |
| 7.1 / 7.2 | "RED" / "RED→GREEN" | `apply-progress:1098` declara honestamente que **no hubo RED** (el hook ya existía); el RED fue por mutación. `tasks.md` no se actualizó (SUG-4) |
| 8.3 | suite completa UNA vez, partida, sin pipear, contando archivos | OK, y re-ejecutada íntegra hoy |

Rutas de test citadas en `tasks.md` (los comandos dirigidos de *Suggested Work Units* y los sets de
mutación de 8.4-8.6): **las 14 rutas resuelven a archivos existentes**. No quedó ninguna ruta
corrupta de las dos que el brief reporta haber aparecido durante el ciclo.

---

## 4. Resolución del ledger congelado

Los 5 severos de `reviews/ledger.md`, verificados **contra el código**, no contra el ledger:

| ID | Unidad | Cierre verificado hoy |
|---|---|---|
| **READ-001 / RISK-003** — 3 códigos permanentemente ilegibles | U1 | CERRADO — `unattributed` es parámetro del puerto, del endpoint (`routers/drive_sync_events.py:159`) y de la pantalla (`page.tsx:79,89,197`); índice parcial `ix_drive_sync_file_events_unattributed` en la migración `:270`; `cursor_held` (`sync_drive_corpus.py:866`) y `budget_starved` (`:1199`) emiten sin colección y sólo son alcanzables por ese bucket |
| **RESI-001** — `folder_listing` reintroducía SFV-001 | U2 | CERRADO — emisión en `:560`, **antes** de `set_folder_sync_state(..., "listando")` en `:562`. Las otras dos sedes quedan **después** de su escritura (`:604`→`:607`, `:614`→`:617`), que es lo que el spec norma |
| **RESI-002** — `except Exception` no atrapa la cancelación | U3 | CERRADO — **4 sedes** con `except asyncio.CancelledError`: `sync_drive_corpus.py:567`, `sync_drive.py:485`, `:621`, `:803`; las cuatro con `contextlib.suppress` y re-raise |
| **RESI-004 + RELI-003** — `events_emitted` de solo escritura y falso | U4 | CERRADO — consumidores reales (`sync_drive.py:750` `events_emitted`, `:755` `initial_events_emitted`, `:725` por corpus) y las filas `failed` reportan el contador vivo (`:518`, `:535`, `:654`, `:694`, `:825`). Residual declarado, ver WARN-5 |
| **RISK-001** — el endpoint publicaba hasta 300 bytes del cuerpo de Google | U5 | CERRADO — `test_the_removal_family_publishes_a_closed_set_and_never_googles_body` y `test_the_removal_diagnostics_cover_exactly_their_three_codes` **verdes en la corrida de hoy** |

**Las seis reservas del validador acotado, re-medidas:**

1. bucket ORG sobre ruta de colección — **confirmada y presente**; ver WARN-4 sobre dónde falta declararla.
2. el agregado del tick no cuenta corridas fallidas — **confirmada**: `sync_drive.py:697` hace
   `continue` antes del `emitted +=` de `:700`. Ver WARN-5.
3. docstring que cita 10.000 filas contra un test que crea 20.000 — **confirmada**:
   `test_drive_sync_event_log_listing.py:667` dice 10.000, `:693` genera `generate_series(1, 20000)`.
4. el guard de U6 cubre 4 de 9 artefactos — no re-medido (no bloqueante, declarado).
5. sin test del reseteo de la pila de cursores al cambiar de bucket — **confirmada, y el
   comportamiento SÍ existe**: `page.tsx:122-125` vacía `cursorStack` en `handleUnattributedChange`.
   Falta el test, no la conducta.
6. el camino del bucket sólo tiene ejecución en integración — **mitigada hoy**: la corrida fue con
   Docker y `KB_REQUIRE_INTEGRATION=1`, así que esa mitad **sí** se ejercitó.

---

## 5. Coherencia de contadores

| Contador | Declarado | Verificado contra el ledger y el árbol |
|---|---|---|
| Lentes iniciales | 4 (4R por carril Grande) | OK — readability, risk, resilience, reliability |
| Tandas de refutación | **1** | OK — una sola, con **2** candidatos (RISK-001 `corroborated` acotado, RESI-003 `refuted`) |
| Transacciones de corrección | **1** | OK — 6 unidades de trabajo, 7 commits |
| Validadores acotados | **1** | OK — `approve`, 6/6 `verified`, 0 defectos causados por el fix |
| Hallazgos severos | 5, todos `corroborated` | OK — cada uno con su unidad U1-U5; U6 es el guard de artefactos, no un hallazgo |
| Trabajo severo pendiente | 0 | OK — ningún ID queda `open` ni `inconclusive` |

Estado terminal `approve`. **No hay receipt validable**: los lineages del store de `gentle-ai`
siguen siendo génesis-only y no se abrió lineage formal, así que `reviews/ledger.md` es un registro
en prosa que **no valida ninguna compuerta de lifecycle** — el propio archivo lo dice. La coherencia
de arriba se verificó contra su texto y contra el árbol, no contra un receipt ligado a contenido.

Nota menor: el encabezado del ledger dice *"29 commits, 60 archivos, 12.982 inserciones"* y el árbol
a HEAD mide **37 / 62 / 15.434**. Es la diferencia esperable entre el momento del review y los
commits de documentación posteriores, y es precisamente el motivo por el que un registro en prosa no
sustituye a un receipt ligado a contenido.

---

## 6. Hallazgos

### CRITICAL — bloquea el archivado

**CRIT-1 · MUST colgado: el spec afirma que un test mata un mutante que es equivalente.**
`openspec/changes/drive-sync-event-log/specs/rls-multitenancy/spec.md:89-90`

El scenario "un INSERT con org ajena es rechazado por el WITH CHECK" cita
`test_event_log_insert_with_a_foreign_org_is_rejected` y agrega:
"(mata al mutante que quita el `WITH CHECK`; un test que sólo lea no lo vería)".

La segunda mitad es verdadera. **La primera es falsa.** La migración crea la policy como
`FOR ALL USING (P) WITH CHECK (P)`
(`versions/20260918_0001_d3e4f5a6b7c8_drive_sync_event_log.py:291-293`). En una policy `FOR ALL`,
Postgres usa el `USING` **también** como control de las filas nuevas cuando no hay `WITH CHECK`, así
que quitarlo es un **mutante equivalente**: no hay test que pueda matarlo. Medido por el propio
apply, no deducido: el mutante C **sobrevivió** con `rc=0` y `24 passed`
(`apply-progress.md:176`, detalle en `:185-196`).

Lo que **sí** tiene mutante es degradarlo a `WITH CHECK (true)` — mutante G, **muerto** por los tres
tests de escritura (`apply-progress.md:180`).

Por qué bloquea: ese texto se copia **verbatim** a `openspec/specs/rls-multitenancy/spec.md` al
archivar, y queda como afirmación normativa de una cobertura que no existe. Es la clase exacta que
este repo documenta cinco veces y que este mismo ciclo dice estar limpiando — de hecho **el mismo
archivo**, veinte líneas más arriba, corrige cuatro marcas mentirosas del spec vivo por ser "la misma
familia de mentira que una cita rancia".

**El arreglo es una oración, no código.** El árbol es correcto; lo que miente es el paréntesis, y la
redacción correcta ya está escrita en `apply-progress.md:185-196`. Nótese que el scenario en sí **sí**
está cubierto: el test existe, corrió hoy y pasa. Lo falso es la afirmación sobre la **fuerza** de esa
cobertura.

Confirma lo que el brief anticipaba. Lo que agrega esta verificación es que sigue **sin corregir** en
el artefacto que se archiva, y que corregirlo no toca ningún test.

---

### WARNING

**WARN-1 · 44 marcas "a crear" quedan falsas, y las 67 citas ya existen.**
Los 67 verificadores citados existen y pasan. Pero **44 líneas de scenario** siguen diciendo
`— **a crear**` a lo largo de los cinco deltas. Al archivar caen en `openspec/specs/` como
afirmaciones falsas.

La calibración importa en las dos direcciones: los specs vivos ya cargan **118** ocurrencias, así
que es deuda **preexistente y sistémica del repo**, no un invento de este cambio. Pero este cambio
es el mayor contribuyente individual (**+37%** de un saque) y es **internamente inconsistente**:
repara 4 marcas de este tipo en el spec base de `rls-multitenancy` y 1 en `api-endpoints` mientras
introduce 44. Acción de archivado, barata y mecánica.

**WARN-2 · El docstring de `_emit` es falso para 2 de sus 25 sedes, y esa oración es load-bearing.**
`apps/backend/src/mobeats_kb/application/use_cases/sync_drive_corpus.py:416-429`

> "A failure propagates, and the state transition this event describes does not get written, because
> **every call site emits BEFORE it writes**."

Es falso para `folder_active` (emite en `:617`, **después** de `set_folder_sync_state(..., "activa")`
en `:614`) y para `folder_listing_failed` (`:607`, después de `:604`). Y no es un descuido de la
implementación: el spec **norma** esa excepción con su porqué
(`specs/drive-sync-event-log/spec.md:152-161` — el estado que escriben es seguro, así que un fallo
del log cuesta un evento y no una carpeta).

Pesa porque **esa oración es la justificación escrita de que `_emit` no tenga `try/except`**. Es la
misma forma que el ledger identifica en 3 de los 5 severos —el código hace algo distinto de lo que su
propio comentario afirma— y esta instancia **sobrevivió al 4R**.

**WARN-3 · `tasks.md:162-163` afirma un hecho que el árbol contradice.**
La tarea 2.3 dice "Los 3 índices de D3 y sólo esos … Hecho: ninguno más en el `upgrade`". La
migración crea **cuatro**: el cuarto es `ix_drive_sync_file_events_unattributed` (`:270`), parcial
sobre `collection_id IS NULL`, agregado por la corrección U1 y **exigido normativamente** por
`specs/drive-sync-event-log/spec.md:280-285`. Spec y código coinciden; la tarea quedó rancia con la
marca puesta. No bloquea —`tasks.md` no se archiva como spec— pero es una tarea "hecha" cuya
evidencia declarada es falsa.

**WARN-4 · El ensanchamiento a alcance ORG está declarado en todos lados menos en la prosa normativa
que se archiva.**
`specs/api-endpoints/spec.md:16-17` dice, sin calificar: "MUST usar el **mismo alcance que el listado
de fuentes**: alcance por colección sin permiso nombrado". Su propio scenario de `:92-100` y la
implementación (`routers/drive_sync_events.py:141-146`) hacen que `unattributed=true` responda con
los eventos **sin colección de toda la org** sobre una ruta cuyo alcance de autorización es una
colección. Está declarado en el ledger (reserva 1, elevada al usuario) y en el docstring del router,
pero **no** en el cuerpo del requirement, que es lo único que queda vivo después del archivado. Un
lector futuro ve un MUST de alcance por colección y una ruta que a veces no lo es.

Verificado que **no** es un agujero de autorización: `require()` resuelve el `collection_id` del path
y devuelve 403 si no está en el conjunto resuelto (`dependencies/rbac.py:167-207`).

**WARN-5 · El consumidor de `events_emitted` pierde exactamente las corridas que la señal existe para
ver.**
El scenario "la señal llega al resumen del tick" (`specs/drive-sync-event-log/spec.md:426-433`) no
califica el caso fallido, y `sync_drive.py:697` hace `continue` antes del `emitted +=` de `:700`: un
corpus que revienta **no suma al agregado del tick**, aunque su fila `drive_sync_runs` **sí** reporta
el contador vivo. Reserva 2 del validador, y es exacta: el disparador de D3 lee la **tabla**, así que
la mitad que decide sigue siendo correcta. Lo que queda es que el resumen del cron —el único lector
que no abre una consulta— sub-reporta justo la ráfaga. Y a diferencia de la asimetría de
`drained`/`dispatched`, **esta no está declarada en ningún comentario** (el bloque de `:745-755`
justifica la columna pero no la omisión).

**WARN-6 · La cota de ancho de fila que sostiene la retención infinita no tiene ninguna guarda en
producción, y la razón declarada no aplica.**
`specs/drive-sync-event-log/spec.md:331-333` exige que "el payload MUST limitarse a claves declaradas
por código". Contra el árbol: `EVENT_PAYLOAD_KEYS` se usa en `src/` **únicamente** por el guard de
import-time que chequea que los mapas sean consistentes entre sí
(`services/drive_sync_events.py:233,241`); **nunca** para validar una emisión. La columna es
`payload jsonb NOT NULL DEFAULT` vacío **sin `CHECK`** (migración `:227`). La única validación real
vive en `tests/support/drive_sync_doubles.py`, o sea en un doble.

`apply-progress.md:697-701` lo declara, y justifica: "cualquier validación en Python dejaría
inalcanzable el pie del `CHECK`". **Ese argumento es correcto para el código y no transfiere al
payload**: el `CHECK (code IN (...))` existe y hay que poder alcanzarlo, pero **no hay ningún `CHECK`
de payload** que una validación en Python pudiera volver inalcanzable. La razón escrita no sostiene
la decisión que justifica.

Consecuencia que nadie nombró: con retención sin límite y sin purga, lo que importa es **bytes ×
filas**, y de los dos factores el único acotado en producción es el `message` (`CHECK` de longitud).
El otro lo cuida un doble que sólo ve las sedes que los tests ejercitan. Una clave no declarada
agregada en cualquiera de las 25 sedes entra, y **no la puede corregir nadie después**.

---

### SUGGESTION

- **SUG-1 · Conteo de contrato rancio.** `tasks.md:9` (y por herencia el brief) dicen "17
  requirements, 44 scenarios". Son **19 y 63**.
- **SUG-2 · Citas por línea rancias en artefactos no normativos.** `design.md:327` cita
  `sync_drive_corpus.py:615-616` como la sede donde `unattributed` "hoy no deja ninguna traza";
  hoy `:615-616` es la emisión de `folder_active`. El archivo pasó de ~1582 a **2123** líneas. No
  bloquea porque `proposal.md` y `design.md` no se archivan como spec, y los cinco deltas citan por
  símbolo. Confirma la regla del brief: **toda cita por línea a ese archivo es sospechosa por
  construcción.**
- **SUG-3 · Extracciones frágiles: 20, no 17 ni 18.** `test_drive_sync_event_emission.py` tiene
  **20** ocurrencias de la forma de desempaquetado de un solo elemento sobre `log.of(...)`, que muere
  con `ValueError: not enough values to unpack` en vez de con una aserción legible. El brief dice 17
  y `apply-progress.md:1496` dice 18. Siguen matando al mutante (`rc == 1`), así que es legibilidad
  de la evidencia, no cobertura.
- **SUG-4 · `tasks.md` 7.1/7.2 dicen "RED" y "RED→GREEN", y no hubo RED.**
  `apply-progress.md:1098-1114` lo declara de frente y bien: el hook ya existía, el RED fue por
  mutación (5 mutantes, `1 failed` y `1 passed` en las cinco vueltas, ninguno por sintaxis).
  `tasks.md` no se actualizó.
- **SUG-5 · Higiene de métricas.** `task metrics:health` marca la fila
  `drive-sync-event-log / apply` en **2759 tok/min contra una mediana de 8338** (84,1 min y
  232.045 tokens). Es el patrón del reloj inflado por una segunda notificación del mismo `task-id`.
  Verificar antes de usar esa fila para comparar.

---

## 7. Lo que NO pude verificar, y por qué

1. **Playwright / `test:e2e` — no corrido.** Exige `npx playwright install --with-deps chromium` más
   un build frío dentro del `webServer` (~6,5 min medidos), y la suite nunca se corrió en local
   durante este ciclo. **Mitigación medida, no supuesta**: ningún `.spec.ts` de `tests/e2e/`
   referencia el menú de usuario, un `menuitem`, ni la ruta nueva (grep sobre los 6 archivos, sin
   `head`), así que el agregado de la entrada de menú no tiene superficie e2e; y lo que el job
   ejercita primero —el build de producción— **lo corrí aparte y da exit 0**, con `/drive-sync-log`
   en el manifiesto de rutas. Riesgo residual: bajo.
2. **No re-corrí la mutación.** La evidencia de mutación de `apply-progress.md` y del ledger se toma
   como reportada. Sí verifiqué de forma independiente la conclusión del sobreviviente C (CRIT-1),
   que es la única con consecuencia normativa.
3. **No hay receipt de review ligado a contenido.** Los lineages de `gentle-ai` son génesis-only. La
   coherencia de contadores de la sección 5 se verificó contra el texto de `reviews/ledger.md` y
   contra el árbol, no contra un receipt validable. No se abrió ningún lineage ni se fabricó ninguno.
4. **Cobertura por archivo cambiado del backend**: no medida. El repo corre local con coverage
   apagado por política (2,4× de costo) y no existe `--cov-fail-under` global; la unidad de cobertura
   declarada acá es la mutación. El número real lo produce CI.
5. **Reserva 4 del validador** (el guard de U6 cubre 4 de 9 artefactos) no se re-midió: no es
   bloqueante y está declarada.

---

## 8. Veredicto

**PASS WITH WARNINGS** · **1 CRITICAL · 6 WARNING · 5 SUGGESTION**

Toda la evidencia ejecutable está en verde y es **de esta sesión**: 2805 tests de backend con
integración real y el gate `KB_REQUIRE_INTEGRATION=1` encendido, 1664 de frontend sobre 170 de 170
archivos, cobertura por encima del umbral, los siete gates estáticos del CI, el build de producción,
y **los 67 verificadores citados por los 63 scenarios existen y pasaron**. Las 65 tareas están hechas
y las falsables se verificaron contra el árbol. Los 5 severos del ledger están efectivamente cerrados
en el código, y los contadores del 4R son coherentes.

**Bloquea el archivado: CRIT-1**, y solamente CRIT-1. Es una oración en
`specs/rls-multitenancy/spec.md:90` que afirma una cobertura inexistente y que se copia verbatim al
spec vivo. No toca código, no toca ningún test, y el texto correcto ya está escrito en
`apply-progress.md:185-196`.

**No bloquea pero conviene resolver en el mismo commit**: WARN-1 (44 marcas "a crear", mecánico) y
WARN-4 (calificar el alcance ORG en la prosa del requirement), porque las dos viajan al spec vivo y
después no las grepea nadie.

**No bloquea el archivado y es trabajo de código, para decidir aparte**: WARN-2 (el docstring de
`_emit`), WARN-5 (el agregado del tick) y WARN-6 (la cota de payload sin guarda en producción).
WARN-6 es el único de los tres con consecuencia permanente, porque escribe en una tabla append-only
sin purga.
