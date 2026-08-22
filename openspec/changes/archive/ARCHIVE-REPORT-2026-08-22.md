# Archive Report — conversation-hard-delete — 2026-08-22

**Status**: ARCHIVED
**Verdict**: PASS WITH WARNINGS, 0 CRITICAL

---

## Change Artifacts (Engram Observation IDs)

All SDD phase artifacts have been persisted to Engram with the following observation IDs:

| Artifact | Observation ID | Type |
|----------|---|---|
| Proposal | #2160 | architecture |
| Spec Deltas | #2165 | architecture |
| Design | #2163 | architecture |
| Tasks | #2167 | architecture |
| Verify Report | #2170 | architecture |

---

## Specs Merged

### conversation-endpoints/spec.md

**Action**: Updated (MODIFIED requirements), Extended (ADDED requirements)

| Operation | Count |
|---|---|
| MODIFIED requirements | 4 |
| ADDED requirements | 6 |
| **Total** | **10** |

**MODIFIED blocks (stale-count fixes)**:
1. `rutas-de-conversacion-anidadas-bajo-projects` — "three routes" → "four routes" (added DELETE row to table, renamed scenario, added table guard scenario)
2. `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion` — "four handlers … three routes" → "five handlers… four routes" (added DELETE destruction-prevention clause to scenario)
3. `conversacion-invisible-por-rls-responde-404-no-403` — "three routes" → "four routes", added DELETE non-destruction scenario, added third indistinguishable case (already-deleted)
4. `handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio` — updated scenario counts from three to four routes; updated OpenAPI response documentation

**ADDED requirements**:
5. `borrado-duro-de-conversacion-propia-devuelve-204-y-elimina-sus-turnos` — hard delete endpoint, 204/404, cascade with NO `ON DELETE CASCADE`
6. `compuerta-de-tres-ejes-con-for-update-antes-de-cualquier-statement-destructivo` — three-axis gate with `FOR UPDATE`, project_id closure reason, atomicity guarantee
7. `autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones` — single rule, four handlers, one remark about `Action.READ` universality
8. `unica-ruta-destructiva-autorizada-con-action-read` — guard faillure message enumerates offending routes
9. `conversacion-borrada-durante-la-generacion-de-query-responde-410-gone-terminal` — 410 vs 409 discrimination, `ConversationVanishedError` docstring reconciliation, terminal vs retryable
10. `rastro-de-auditoria-del-borrado-en-una-sola-linea-de-log` — one INFO line, STATED ASSUMPTION, cannot name actor, retention obligation not satisfied

### conversation-persistence/spec.md

**Action**: Updated (MODIFIED requirement), Extended (ADDED requirements)

| Operation | Count |
|---|---|
| MODIFIED requirements | 1 |
| ADDED requirements | 3 |
| **Total** | **4** |

**MODIFIED block (stale-count fix)**:
1. `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion` — "sin DELETE" leaf clause moved to historical note; grant now includes DELETE; scenario assertion for DELETE flipped False → True

**ADDED requirements**:
2. `migracion-a8b9c0d1e2f3-amplia-el-grant-en-un-privilegio-sin-politica-nueva` — migration a8b9c0d1e2f3 grants only, no policy, no FK change; downgrade order; data loss declared; privilege-as-flag
3. `borrado-acotado-por-rls-en-los-dos-ejes-verificado-por-comportamiento` — guard inverted privilege → policy; two negatives per axis plus positive control; explicit ROLLBACK; test renamed to reflect new semantics
4. `el-eje-de-proyecto-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene` — no project_id column in child; data-loss characterization scenario; UUID v4 uniqueness assumption stated

---

## Stale-Count Reconciliation

**Five MODIFIED blocks claimed five stale sites in openspec/specs/; all verified genuine:**

| Site | File | MODIFIED Block | Status |
|---|---|---|---|
| `:32,50,54` "las tres rutas" (MUST, scenario title, scenario THEN) | conversation-endpoints/spec.md | `rutas-de-conversacion-anidadas-bajo-projects` | ✓ MERGED |
| `:73,81` "cuatro handlers … las tres rutas" | conversation-endpoints/spec.md | `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion` | ✓ MERGED |
| `:296` "las tres rutas de conversación" | conversation-endpoints/spec.md | `conversacion-invisible-por-rls-responde-404-no-403` | ✓ MERGED |
| `:374,375,382,388` (scenario counts: "three") | conversation-endpoints/spec.md | `handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio` | ✓ MERGED |
| `:232` "sin DELETE" in grant | conversation-persistence/spec.md | `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion` | ✓ MERGED |

**Beyond specs — seven additional stale counts fixed in code/tests (not by delta):**
- `api/dependencies/rbac.py` docstring "three" → "four"
- `test_require_dependency.py` docstring "three" → "four"
- `test_conversations_endpoint.py` module docstring, template comments, test docstring, test loop extension
- `test_conversation_endpoints.py` module docstring

All 12 stale-count sites accounted for. No unclaimed site in openspec/specs/. No dangling MUST.

---

## Verification Outcome

**Verdict**: PASS WITH WARNINGS, 0 CRITICAL

- **0 CRITICAL issues** block archive
- **4 WARNING items** (3 from ledger + 1 stale count) carried forward to Known Issues; none affect data-loss invariant
  - Three production comment/docstring stale counts (main.py:142, test_conversation_repository_port.py:6,74)
  - DELETE-vs-DELETE concurrent race: no standing test (RELI-002 carried forward)
- **1 SUGGESTION** (ambiguous Decision-9 citation in test_conversation_persistence_rls.py:10)
- **Coverage**: All 14 operations mapped to real implementation + real covering test ✓
- **Data-loss remedy**: Gate verified (SELECT id+project_id FOR UPDATE) + ordered statements (child→parent) + RLS (via policy) + atomicity (404 inside session.begin()) ✓
- **Migration**: DDL symmetric, DATA loss declared ✓
- **Tasks**: All implementation tasks marked complete (6 units, 39 tasks, all [x]) ✓
- **Stale-count inventory**: 5 spec sites + 7 code/test sites = 12 total ✓

---

## Known Issues (from Ledger + Verification)

Carried forward into CHANGELOG [Unreleased] Known Issues section:

- **W2** — NARROWED: no operator purge, no source→turn cascade, admin-unreachable departed-employee conversations
- **READ-002** — `ConversationVanishedError` dual-meaning docstring, third caller could misinterpret
- **RELI-001** — no test for `RuntimeError` safety net (gate matched → statement diverged → rollback)
- **RELI-002** — no DELETE-vs-DELETE concurrent race test
- **RESI-003** — no metric for discarded LLM generations on 410 path

---

## Archive Actions Taken

1. ✓ **Specs merged**: Both delta specs integrated into live specs with all 5 MODIFIED blocks landing correctly
2. ✓ **CHANGELOG extended**: [Unreleased] section extended with hard-delete entry and Known Issues carried forward
3. ✓ **Stale-count reconciliation**: All 12 stale sites accounted for; no dangling MUST
4. ✓ **Task completion verified**: All implementation tasks (U1–U5 + U6 stale reconciliation) marked complete

**Note**: The git folder move (`openspec/changes/conversation-hard-delete/` → `openspec/changes/archive/conversation-hard-delete/`) and any remaining orchestrator-owned gates (full suite run, ci:validate, metrics logging) are delegated to the orchestrator, per skill boundary.

---

## Traceability

All SDD phase decisions, implementations, verifications, and findings are preserved in Engram observations listed above. This archive report ties them together with spec-merge proof of closure.

**Archived**: 2026-08-22
**Archived by**: Archive executor (SDD archive skill v2.0)
**Observation IDs**: #2160, #2165, #2163, #2167, #2170

---

## Cambio archivado 2: `frontend-claims-shape-guard` y `query-project-existence-check` (revisados juntos, un solo lineage 4R)

**Status**: ARCHIVED WITH RECORDED DEVIATION (no review receipt — ver sección dedicada abajo)
**Verdict**: PASS, 0 CRITICAL abierto, en ambos verify-reports independientes

Se archivan **dos** cambios juntos porque comparten una única revisión combinada (un solo diff
objetivo, `git diff origin/dev..HEAD -- apps/`, 4R completo) — el propio ledger explica por qué:
"Both fixes are one intent — stop trusting an unverified claim — on the two sides of the same
boundary."

### Change Artifacts (Engram Observation IDs)

| Artifact | `frontend-claims-shape-guard` | `query-project-existence-check` |
|---|---|---|
| Proposal | no encontrado — carril Chico, intencional (sin migración/capability nueva/auth nuevo) | no encontrado — mismo motivo |
| Spec delta | #2175 | #2176 |
| Design | no encontrado — mismo motivo | no encontrado — mismo motivo |
| Tasks | #2177 (13/13 completas) | #2178 (17/17 completas) |
| Verify Report | #2185 (PASS, 0 CRITICAL/WARNING bloqueante, 1 SUGGESTION) | #2186 (PASS, 0 CRITICAL/WARNING bloqueante, 2 SUGGESTIONS) |
| Review ledger (compartido, copia idéntica en ambas carpetas) | `reviews/ledger.json` | `reviews/ledger.json` |

### Specs mergeadas — conteo de scenarios ANTES/DESPUÉS, verificado por lectura directa del spec principal

| Capability | Requirement | Operación | Scenarios ANTES | Scenarios DESPUÉS | Δ |
|---|---|---|---|---|---|
| `frontend-auth` | `jwt-decodificado-a-claims` | MODIFIED | 2 | 7 | +5 |
| `query-answering` | `router-composition-root-set-tenant-guc-antes-de-retrieval` | MODIFIED | 10 | 11 | +1 |
| `api-endpoints` | `post-query` | MODIFIED | 8 | 9 | +1 |
| | **Total** | | **20** | **27** | **+7** |

**Los tres bloques MODIFIED reemplazaron el requirement completo — verificado, no asumido:**
para cada uno, el requirement pre-merge fue leído del spec principal, el bloque del delta fue leído
completo, y el resultado post-`Edit` fue re-leído para confirmar (a) una sola ocurrencia del
heading `### Requirement: ...` en el archivo, (b) el separador `---` original preservado
inmediatamente después del último scenario, y (c) cada scenario del delta presente por nombre y
por `_Verificación pytest/vitest:_`. Ningún scenario pre-existente fue perdido: los tres deltas son
"full replacement text" (no diffs parciales), y sus propias notas `(Previously: ...)` /
`(Previamente: ...)` declaran explícitamente cuántos scenarios base conservan — declaración que se
confirmó cierta en los tres casos.

**Conteo que SÍ reconcilia limpiamente en esta corrida** (a diferencia del incidente previo que
motivó pedir este chequeo): 20 scenarios pre-merge + 7 nuevos = 27 post-merge, verificado tanto por
conteo directo de headings `#### Scenario:` en el archivo resultante como por la aritmética
declarada en cada delta (`frontend-auth`: "las 2 scenarios base se conservan" + 5 nuevas = 7;
`query-answering`: 10 pre-existentes, confirmado contra `apply-progress.md`'s "10 in
query-answering §router-composition-root..." + 1 nueva = 11; `api-endpoints`: 8 pre-existentes,
confirmado contra "8 in api-endpoints §post-query" + 1 nueva = 9).

**Pasos normativos de `router-composition-root-set-tenant-guc-antes-de-retrieval`:** 11 → 12 (se
inserta un nuevo paso 6 — verificación de existencia de `project_id` — y los pasos 6-11 anteriores
se renumeran a 7-12). La propia nota `(Previamente: ...)` del delta cita el paso del `INSERT` como
"antiguo paso 9, hoy paso 10" — verificado exacto contra el spec pre-merge (paso 9 era, en efecto,
el bloque de "Escrituras... insertar el turno").

### Sweep de referencias normativas que nombran código — confirmadas contra evidencia, no asumidas

- **`api-endpoints`/`post-query` → `query-answering`, "paso 6"**: el merge de `post-query` cita
  "`router-composition-root-set-tenant-guc-antes-de-retrieval`, paso 6" como el mecanismo del 403.
  Verificado: en el spec `query-answering` recién mergeado, el paso 6 es exactamente "Verificar que
  `project_id`... existe como fila real en `projects`". Coincide.
- **Cita de código `oidc_adapter.py:353-366`** (frontend delta, tabla de síntomas) y
  **`oidc_adapter.py:320`** (razón por la que `RESI-001` fue refutado): ambas ya fueron confirmadas
  independientemente por `sdd-verify` (#2185) antes de este archivado, no solo por el ledger.
- **Sweep repo-wide de "step 4[a-z]" en código** (`query.py`, `conversation_repository_port.py`,
  ambos archivos de test): ya ejecutado por `sdd-verify` (#2186) como parte de la verificación
  independiente — cero sitios stale restantes, `READ-001`/`READ-002` confirmados cerrados. No se
  repite ese barrido de código en este archivado porque ya está hecho con evidencia citada
  (`file:line` por sitio) y volver a abrir cada archivo no agregaría señal nueva.
- **Encabezados de procedencia de los tres specs principales tocados** (`frontend-auth`,
  `query-answering`, `api-endpoints`): las tablas "Mapa requirement → origen" de `frontend-auth` y
  `api-endpoints`, y la nota narrativa de `query-answering`, declaraban texto que la fusión de HOY
  volvía falso (p. ej. `frontend-auth` marcaba `jwt-decodificado-a-claims` como "intacto";
  `api-endpoints` declaraba sus tres deltas "puramente aditivos" y "RESTAURADO AL ARCHIVAR: Nada").
  Corregido en los tres archivos con una nota aditiva mínima, sin reescribir el resto del
  encabezado — ver diffs de `openspec/specs/{frontend-auth,query-answering,api-endpoints}/spec.md`.

**Ningún conteo ni referencia normativa quedó sin reconciliar** en este archivado. La única
discrepancia numérica encontrada está en el **ledger de review**, no en los specs — ver la nota
siguiente.

### Nota — inconsistencia en el propio ledger de review: DETECTADA POR EL ARCHIVE, YA CORREGIDA

El bloque `summary` del ledger (`blocker: 0, critical_as_claimed: 3,
critical_surviving_verification: 2, ..., open: 1`) no reconcilia limpiamente contra el array
`findings` en sí: ningún `finding` individual tiene el valor literal `status: "open"`, y la nota en
prosa ("Two of the three CRITICALs... neither survived verification") parece contradecir el campo
numérico `critical_surviving_verification: 2` para los mismos dos hallazgos (que sí sobrevivieron
como reales, y fueron **fixed**, no refutados). Se resuelve por evidencia, no por la prosa del
resumen: cada `finding` individual trae su propio `status` inequívoco (`fixed` × 4, `refuted` × 1,
`partially_refuted` con `downgraded_to: "info"` × 2, `info` × 1) y **ninguno** es un CRITICAL
abierto — confirmado independientemente por ambos verify-reports (#2185, #2186), que re-verificaron
cada resolución contra el código real, no contra el texto del ledger. El gate de archivado
("CRITICAL siempre bloquea") se evalúa contra esa evidencia de hallazgo-por-hallazgo, no contra el
bucket de `summary`, y por esa evidencia el archivado procede.

**CORREGIDO tras este hallazgo.** Las dos inconsistencias eran errores mios y las dos eran del tipo
que este mismo ciclo estuvo arreglando todo el dia:

1. `open: 1` era un **conteo rancio**: se escribio cuando RELI-001 estaba abierto y no se actualizo
   al resolverlo. Un conteo desactualizado dentro del artefacto que documenta el arreglo de cinco
   conteos desactualizados.
2. La nota en prosa estaba **invertida**. Decia "dos de los tres CRITICAL vinieron de la misma
   lente y NINGUNO sobrevivio". Los dos de la misma lente (readability: READ-001, READ-002) SI
   sobrevivieron y se arreglaron; el unico que no sobrevivio (RESI-001) vino de resilience, solo. La
   escribi pensando "resilience produjo dos hallazgos malos" y lo confundi con "dos de los tres
   CRITICAL salieron de una lente".

El `summary` se reescribio con los conteos **derivados del array `findings`** en vez de escritos a
mano, de modo que no pueden volver a desfasarse, y con la correccion declarada en el propio campo
`note` en lugar de reemplazada en silencio. Estado actual: `open: 0`,
`critical_surviving_verification: 2`, `by_status = {fixed: 4, partially_refuted: 2, refuted: 1,
info: 1}`.

Vale registrar como se encontro: no lo encontro una lente ni el verify, sino el **archive**, al
intentar evaluar el gate de CRITICAL contra el resumen. Un artefacto se audita de verdad cuando
alguien tiene que TOMAR UNA DECISION con el, no cuando alguien lo revisa.

### Deuda registrada, NO arreglada a medias — las rutas de procedencia omiten `archive/`

Tres filas nuevas de las tablas de procedencia citan `openspec/changes/<nombre>/specs/...`, ruta que
dejo de existir al mover las carpetas a `archive/`. No se corrigieron, y la razon es que **no son
un defecto nuevo**: la convencion preexistente de esas tablas ya omite el segmento `archive/` para
cambios archivados. La fila 1 de `frontend-auth` cita
`openspec/changes/bloque-6-frontend/specs/frontend-auth/spec.md:49`, y `bloque-6-frontend` esta en
`archive/` desde hace varios ciclos; lo mismo las filas 3, 5 y 6.

Corregir unicamente las tres filas nuevas las dejaria inconsistentes con las otras seis del mismo
cuadro, que es peor que la deuda uniforme: un lector veria dos esquemas de ruta en una sola tabla y
no sabria cual es el correcto. Regla del proyecto que aplica aca: un delta parcial es peor que
ninguno cuando la referencia colgada abarca varios sitios, porque deja el corpus igual de
contradictorio pero con la firma de haberlo arreglado.

Arreglo correcto, para un cambio propio: normalizar TODAS las filas de las tres tablas de
procedencia a la ruta real, y decidir si la convencion debe ser la ruta fisica o un identificador
de cambio estable que no se mueva al archivar. Lo segundo es probablemente mejor — una ruta que
cambia al archivar es una referencia colgada garantizada en cada ciclo.

### DESVIACIÓN ACEPTADA — el gate de review receipt no se cumplió (mismo patrón que el 2026-08-21)

**Este cambio se archiva sin receipt de review**, exactamente en la misma condición ya documentada
y aceptada en el reporte del 2026-08-21 de este mismo archivo: el lineage de review es
génesis-only (`transaction.receipt: null`, sin eventos intermedios), y el CLI no documenta
vocabulario de operación para avanzar una cadena. No se fabricó ningún receipt ni evento
intermedio — hacerlo falsificaría un lifecycle que nunca ocurrió en el store autoritativo.

Lo que SÍ ocurrió y está evidenciado, de forma independiente entre sí:
1. Las 4 lentes corrieron de verdad (`review-risk`, `review-reliability`, `review-readability`,
   `review-resilience`), con 8 findings + 1 incidente registrado, tier "High (4R)" por chokepoint de
   auth + predicado de aislamiento de tenant (el tamaño del diff nunca decide el tier).
2. `sdd-verify` re-confirmó cada resolución contra código real en dos pasadas independientes
   (#2185, #2186): full backend suite **1746 passed / 1 skip documentado**, full frontend suite
   **701 passed**, los cuatro gates estáticos del backend en exit 0, `npm run typecheck`/`lint` en
   exit 0.
3. `RESI-001` (CRITICAL como se reclamó) fue refutado por **ejecución real**, no por lectura:
   `uuid.UUID("1")` y `uuid.UUID("")` lanzan de verdad, confirmando que el backend también rechaza
   `project_ids: [1, 2]` con 401 — no hay usuario válido para el backend que el frontend bloquee.

**Disclosure de auditoría, heredado literal del ledger (se traslada, no se omite):** el `target`
revisado por las lentes describe el árbol en 5 archivos / +331/-11; el árbol final de este archivado
es 7 archivos / +630/-16. La diferencia son **tres commits de corrección** (`0577ffa`, `5379f0b`,
`ae9f397`) que llegaron DESPUÉS del snapshot de review y que **no fueron ellos mismos revisados por
ninguna lente** — el review ordinario permite un scoped fix-delta validator después de una
corrección, y ninguno corrió aquí porque no existe receipt al cual atarlo. Lo que sí cubre esos tres
commits, más débil que un scoped validator pero registrado en vez de omitido: la suite completa
verde citada arriba, prueba de mutación por cada guard nuevo, y una pasada de verificación
independiente que re-chequeó cada resolución del ledger contra el código, no contra el texto del
ledger.

### Deuda arrastrada (con remedio registrado en el ledger — se listan también en `CHANGELOG.md`)

- **RESI-002 residual** — `insert_conversation` no traduce una violación de FK a un error de
  dominio. Inalcanzable en producto hoy: no existe endpoint self-service de DELETE para `projects`.
- **RESI-003** (frontend) — el frontend no tiene SDK de error-tracking ni error boundary de React;
  un token rechazado por la guarda de forma es invisible para operadores, con el mismo perfil de
  visibilidad que el camino `missing_claims` preexistente.
- **RELI-001** (paso 6b, distinto del `RELI-001` ya registrado en el `CHANGELOG.md` para
  `conversation-hard-delete` — los IDs de ledger NO son globalmente únicos entre cambios) — la
  cláusula `AND org_id = :org_id` no se puede aislar con ningún test caja-negra porque RLS
  re-impone la misma restricción; test no-vacuo mantenido contra el chequeo completo, límite
  documentado en el propio código.
- **INC-001** (incidente, no finding) — 18 tests unitarios rotos por el fix, commiteados y
  reportados en verde porque la suite completa no corrió sobre el set focalizado inicial; ya
  corregido (`AsyncMock` con `.first()`, `project_exists` threaded), con lección mecanizable
  registrada en el ledger: al agregar una llamada dentro de una función, grep el símbolo cambiado
  en todo `tests/` e incluir cada match en el set focalizado.

### CHANGELOG

`CHANGELOG.md` `[Unreleased]` actualizado: nuevo párrafo de headline ("Confianza en la existencia
del proyecto — guardas simétricas frontend/backend"), dos bullets de `### Changed` actualizados
(`post-query` y `router-composition-root-...`) más uno nuevo (`jwt-decodificado-a-claims`), dos
bullets nuevos en `### Security`, **W8 cerrado** (tachado, no borrado, con referencia al headline),
y tres items nuevos de deuda en `### Known Issues` — cada uno con el change de origen entre
paréntesis para no colisionar con IDs de ledger homónimos ya presentes de `conversation-hard-delete`.

### Movimiento de carpeta — NO EJECUTADO, limitación de herramientas de esta sesión

**El merge de specs y la actualización de `CHANGELOG.md` están hechos y verificados. El movimiento
físico de las dos carpetas de cambio a `archive/` NO se ejecutó** — este ejecutor de archivado tuvo
en esta sesión únicamente `Read`/`Edit`/`Write`/`Glob` y las herramientas de Engram, sin `Bash` ni
ninguna primitiva de mover/borrar archivos. Escribir copias vía `Write` en el destino sin poder
borrar el origen habría dejado contenido duplicado y el checklist de verificación del skill
("Active changes directory no longer has this change") habría quedado falso de todos modos — por lo
que no se intentó una copia parcial. Esto **repite exactamente** la nota del `conversation-hard-delete`
en este mismo archivo ("delegated to the orchestrator, per skill boundary"), no es un caso nuevo.

**EJECUTADO por el orquestador**, con una correccion sobre los comandos propuestos: la convencion
real de `openspec/changes/archive/` NO lleva prefijo de fecha — las 14 entradas existentes
(`conversation-hard-delete`, `figma-conversation-chrome`, ...) usan el nombre del cambio a secas, y
la fecha vive en el nombre del reporte. Ejecutar los comandos propuestos al pie de la letra habria
introducido dos carpetas con un esquema de nombres distinto al del resto.

```bash
git mv openspec/changes/frontend-claims-shape-guard openspec/changes/archive/frontend-claims-shape-guard
git mv openspec/changes/query-project-existence-check openspec/changes/archive/query-project-existence-check
```

Verificado despues del movimiento: `openspec/changes/` contiene unicamente `archive/`, o sea que no
quedan cambios activos. Y los tres conteos de escenarios por requirement se re-verificaron
independientemente contra los specs mergeados, con **un solo heading por requirement** en cada
caso — que es el modo de falla del incidente anterior, donde un bloque MODIFIED quedo agregado al
lado del original en vez de reemplazarlo:

| Requirement | Spec | Escenarios | Headings |
|---|---|---|---|
| `jwt-decodificado-a-claims` | `frontend-auth` | 7 | 1 |
| `router-composition-root-set-tenant-guc-antes-de-retrieval` | `query-answering` | 11 | 1 |
| `post-query` | `api-endpoints` | 9 | 1 |

### Traceability

**Archivado (specs + CHANGELOG)**: 2026-08-22
**Archivado por**: Archive executor (SDD archive skill v2.0)
**Observation IDs**: spec #2175/#2176, tasks #2177/#2178, verify-report #2185/#2186; archive-report
propio: `sdd/frontend-claims-shape-guard/archive-report` y
`sdd/query-project-existence-check/archive-report` (Engram)
