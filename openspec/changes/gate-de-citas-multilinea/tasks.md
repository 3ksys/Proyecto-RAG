# Tasks — `gate-de-citas-multilinea`

Carril **Chico** (sin migración, sin capability nueva, sin auth/RLS; ningún cambio en `src/`).
Fuente autoritativa: `specs/ci-cd-scaffold/spec.md` (ADDED `gate-de-citas-lee-citas-multilinea`).
Un solo lote, escritor único. Precedente: `openspec/changes/archive/2026-10-21-gate-de-citas-con-calificador/`.

- **Strict TDD**: cada unidad arranca con su test en RED observado (fallo por aserción, exit 1; nunca
  por colección) y recién después GREEN.
- EOL por archivo: `scripts/check-spec-citations.py` y `openspec/specs/identity-provisioning/spec.md`
  son CRLF; el test, el delta y este archivo, LF. `openspec/specs/.citation-baseline.json` no se toca.

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas | ~560 (test ~330, script ~110, delta ~105, tasks ~120, spec 1) |
| Riesgo de presupuesto 400 líneas | Low (la mitad son tests y artefactos) |
| Entrega | mismo PR que `evaluacion-de-respuestas` |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Low

## Fase 1 — Lote único

- [x] 1.1 **Continuación y calificador partido.** RED: 6 tests nuevos en
  `apps/backend/tests/unit/test_spec_citation_checker_qualified_lines.py`. GREEN: `_citation_at` en
  `scripts/check-spec-citations.py` con `MAX_CONTINUATION_LINES = 4`, `SPLIT_QUALIFIER_RE` y
  `CONTINUATION_STOP_RE`; `CITATION_RE`, `NAME_RE`, el índice y la semántica del baseline no cambian.
- [x] 1.2 **Triage** de las citas que la continuación hace visibles (ver tabla abajo).
- [x] 1.3 **Falsos positivos del colector (clase a)**, cerrados en el colector con test: marcador
  entre backticks = mención; `citaba` = historia de la cita (corta donde aparece).
- [x] 1.4 **Corrección de cita (clase b)** en `openspec/specs/identity-provisioning/spec.md:680`.
- [x] 1.5 **Mutación** (el gate es un guard): M1–M9, todas muertas por aserción.
- [x] 1.6 **Docstring** del checker: la sección del falso negativo pasa de "abierto" a "cerrado", con
  los dos falsos positivos nuevos (7 y 8) y la limitación que queda.
- [x] 1.7 **Gates**: `python scripts/check-spec-citations.py` rc 0, `task ci:validate` rc 0,
  `ruff check .` y `ruff format --check .` (apps/backend) OK, tests dirigidos. Suite completa NO
  aplica (sin cambios en `src/`).

## Evidencia de apply

Comando dirigido (desde `apps/backend`):
`uv run pytest tests/unit/test_spec_citation_checker_qualified_lines.py tests/unit/test_spec_citation_checker_index.py --no-cov -q`.
Red de seguridad antes de tocar nada: 8 passed.

### RED / GREEN

| Test | RED | GREEN |
|---|---|---|
| `test_names_on_the_line_after_the_marker_are_extracted_at_the_marker_line` | exit 1, `assert [] == [(2, 'pytest', …)]` | pasa |
| `test_the_continuation_spans_several_lines_until_a_name_appears` | exit 1, `assert [] == [(1, 'pytest', 'test_third_line')]` | pasa |
| `test_another_marker_ends_the_continuation_and_keeps_its_own_citation` | exit 1, `assert [] == [(2, 'vitest', …)]` | pasa |
| `test_the_continuation_is_bounded` | exit 1, `assert [] == [(1, 'pytest', 'test_inside_the_bound')]` | pasa |
| `test_a_qualifier_split_across_two_lines_is_extracted` | exit 1, `assert [] == [(1, …), (4, …)]` | pasa |
| `test_the_real_tree_has_multiline_citations_in_the_corpus` | exit 1, la cita de `api-endpoints:1643` no está en el corpus | pasa |
| `test_each_stop_condition_ends_the_continuation` (8 casos) | pasa en RED (afirma ausencia; hoy no se extrae nada) — guard, validado por M2 | pasa |
| `test_a_split_qualifier_is_bounded` | pasa en RED (ídem) — guard, validado por M5 | pasa |
| `test_a_same_line_citation_is_unchanged` | pasa en RED (fija el comportamiento de hoy) — validado por el diff real: 0 citas perdidas | pasa |
| `test_a_marker_quoted_in_inline_code_takes_no_continuation` | exit 1 contra el primer GREEN: `assert [(1, 'pytest', …)] == []` | pasa |
| `test_a_historical_citaba_mention_is_not_taken_as_the_continuation_citation` | exit 1 contra el primer GREEN (extraía la cita retirada); segundo RED al agregar el caso `(Previously: citaba …)` tras la línea viva: faltaba `(11, 'pytest', 'test_live_name')` | pasa |

`MAX_CONTINUATION_LINES` se agregó antes del primer RED (constante estructural) para que los tests
del tope fallaran por aserción y no por `AttributeError`. Corridas: RED 6 failed / 14 passed; GREEN
24 passed; RED clase (a) 2 failed / 20 passed; RED de truncado 1 failed; GREEN final 26 passed.

**Regresión propia atrapada por el gate, no por los tests:** la primera versión de la regla `citaba`
descartaba la línea entera, y la cita corregida en 1.4 (`test_vivo … (Previously: citaba test_viejo)`
en la línea de abajo del marcador) desapareció: 2111 → 2110. Se agregó el caso al test (RED) y la
regla pasó a cortar donde aparece `citaba` (GREEN, 2111). M9 fija ese comportamiento.

### Mutación (backup con `cp` inmediatamente antes, revert con `cp`, sha256 verificado)

sha256 de `scripts/check-spec-citations.py` con el fix: `52e36a3c…`. Literales con `chr(92)`; cada
reemplazo con conteo == 1 antes de aplicar. Corre solo el archivo de tests del colector.

| # | Mutante | Aplicado | Resultado | Lo mata | Restaurado |
|---|---|---|---|---|---|
| M1 | sin continuación (vuelve a por-línea) | OK `52e36a3c`→`fbe7eb15` | exit 1, 7 failed | los 6 tests de continuación/partido + el de `citaba` | `52e36a3c` igual |
| M2 | sin corte por bullet | OK →`39306667` | exit 1, 2 failed | `test_each_stop_condition_ends_the_continuation[bullet]`, `[star-bullet]` | igual |
| M3 | sin tope de continuación | OK →`fcf9a215` | exit 1, 1 failed | `test_the_continuation_is_bounded` | igual |
| M4 | sin unión del calificador partido | OK →`d1d4b0b1` | exit 1, 2 failed | `test_a_qualifier_split_across_two_lines_is_extracted`, `test_the_real_tree_has_multiline_citations_in_the_corpus` | igual |
| M5 | sin tope del calificador partido | OK →`64638ebc` | exit 1, 1 failed | `test_a_split_qualifier_is_bounded` | igual |
| M6 | marcador entre backticks no es mención | OK →`15229b9d` | exit 1, 1 failed | `test_a_marker_quoted_in_inline_code_takes_no_continuation` | igual |
| M7 | `citaba` en el cuerpo propio no frena | OK →`1d1bbae9` | exit 1, 1 failed | `test_a_historical_citaba_mention_is_not_taken_as_the_continuation_citation` | igual |
| M8 | `citaba` en la continuación no corta | OK →`94fd3425` | exit 1, 1 failed | ídem | igual |
| M9 | `citaba` descarta la línea entera | OK →`7e34004c` | exit 1, 1 failed | ídem | igual |

Todas mueren por `AssertionError` (ninguna por colección).

### Triage de las citas que la continuación hace visibles

Antes: 2008 citas tipadas, 27 no resueltas. Con la continuación sin reglas de clase (a): 2117 (+109),
6 nuevas no resueltas. Final: **2111** (+103 respecto de HEAD, 0 perdidas), **27** no resueltas, las
mismas 27 de antes.

| Clase | Cantidad | Acción |
|---|---|---|
| (a) falso positivo del extractor | 6 | cerrado en el colector con test (no se baselinean) |
| (b) rename obvio | 1 | cita corregida en el spec |
| (c) colgada de verdad | 0 | — |
| resuelven contra un test vivo | 102 | ninguna |

Clase (a):

| Cita | Por qué no es una cita | Regla |
|---|---|---|
| `auto-instrumentation/spec.md:163` `test_sqlalchemy_span_appears_as_child_under_http_root` | "**SIN VERIFICAR.** Este scenario citaba …": nombre retirado | `citaba` |
| `auto-instrumentation/spec.md:180` `test_sqlalchemy_span_has_db_system_attribute` | "**SIN VERIFICAR** … Lo citaba …": fusionado en otro test | `citaba` |
| `auto-instrumentation/spec.md:223` `test_redis_span_appears_as_child_for_arq_pool_operation` | "**SIN VERIFICAR.** Lo citaba …" | `citaba` |
| `auto-instrumentation/spec.md:280` `test_httpx_span_appears_for_ollama_embeddings_call` | "**SIN VERIFICAR.** Lo citaba …" | `citaba` |
| `semantic-retrieval/spec.md:125` `test_lint_imports_ports_do_not_import_infrastructure` | la verificación es `uv run lint-imports`; el nombre es el que "citaba" antes y "no existe" | `citaba` |
| `ingestion-pipeline/spec.md:371` `test_manual_source_ingestion_produces_chunks_with_metadata` (resolvía) | nota de recuento que menciona `` `_Verificación pytest:_` `` entre backticks | marcador entre backticks |

Clase (b): `openspec/specs/identity-provisioning/spec.md:679-680`, escenario "un email verificado sin
fila se aprovisiona activo y sin ningún acceso". Citaba
`test_login_unknown_email_provisions_active_user_with_self_service_grant`, que el propio spec mandaba
"reescribir y renombrar" a `test_login_unknown_email_provisions_active_user_without_any_grant`. Ese
test existe (`apps/backend/tests/integration/test_identity_provisioning.py:1210`), su docstring dice
"se aprovisiona activo y SIN ningun acceso" y que "el renombre del test no es cosmetico", y afirma
`area_access == ()` y `collection_ids == ()`. La cita pasa a nombrar el test vivo primero y conserva
el viejo como `(Previously: citaba …)`. Re-grep sin `head`: el nombre viejo solo aparece en esa
misma línea, dentro del `(Previously: …)`; ningún otro spec ni test lo nombra.

Nota: `auto-instrumentation/spec.md:307` (**SIN VERIFICAR — diferido y DECLARADO.**) sí entra al
corpus y resuelve: nombra `test_opensearch_span_appears_for_lexical_search`, que existe con
`@pytest.mark.skip`. Un test salteado sigue siendo el verificador nombrado (regla del repo).

**Baseline**: sin cambios (0 entradas agregadas, 0 quitadas).

### Lo que la continuación NO cubre (limitación conocida, fuera de alcance)

Quedan 154 marcadores tipados sin cita; en 21 hay un `test_…` dentro de las 6 líneas siguientes.
Revisados uno por uno, todos caen en formas que el requirement excluye a propósito:

- cuerpo propio con un nombre que no es test (regla "un cuerpo con nombres no cambia"):
  `api-endpoints:2270`, `:2279`, `:2737`, `chat-query:1559`, `embedding-provider-switch:166`,
  `frontend-auth:559`, `:1143`, `sources-management:798`;
- la continuación encuentra primero un nombre que no es test (`` `false` ``), y solo cuenta el
  primero: `frontend-auth:1099`;
- marcador mencionado en prosa, en una tabla o en los escenarios que describen el gate:
  `ingestion-pipeline:368`, `:371`, `frontend-auth:663`, `:1487`, `:1488`, `ci-cd-scaffold:108`, `:129`;
- los cinco de clase (a) con `citaba`.

### Gates

`python scripts/check-spec-citations.py` (como en `.gitlab/ci/lint.yml`) rc 0: 2111 citas, 27 no
resueltas, OK · `task ci:validate` rc 0 · `ruff check .` OK · `ruff format --check .` OK (521 files)
· tests dirigidos 26 passed. `scripts/` no lo lintea CI; `ruff check` sobre el script reporta los 2
`UP020` que ya existían en HEAD (un `B007` introducido por el lote se corrigió).

## Corrección (review de un lente, `review-reliability`) — 2026-10-21

Una transacción, dos hallazgos del ledger congelado, un commit por hallazgo. Inicio en `6345ba5f`.

- [x] **RELIABILITY-001** (WARNING, determinístico) — `381bb946`. Un marcador entre backticks
  solo perdía la continuación; los nombres de su PROPIA línea se seguían extrayendo. El GIVEN del
  primer scenario de este delta (`:38`) mencionaba el marcador y `test_on_the_next_line` en la misma
  línea: archivarlo fabricaba una cita colgada y el gate salía 1. Ahora un marcador citado no
  produce NINGUNA cita, y si más adelante en la línea hay un marcador real, la cita es de ése. El
  GIVEN usa el placeholder `test_…`, como el resto de los ejemplos.
- [x] **RELIABILITY-002** (WARNING, inferencial) — `416b6114`. `citaba` cortaba el resto de la
  línea de continuación y le negaba la continuación a todo cuerpo que lo dijera. Ahora excluye SOLO
  el nombre que gobierna (el backtick que le sigue inmediatamente, aun a través del salto de línea),
  un `citaba` sin nombre gobernado no bloquea la continuación, y la línea que resuelve la historia
  termina la continuación.

### RED / GREEN

| Test | RED | GREEN |
|---|---|---|
| `test_a_quoted_marker_produces_no_citation_even_with_a_name_on_its_own_line` | exit 1, `AssertionError`: extraía `(1, pytest, test_named_in_prose)` y otro | pass |
| `test_a_real_marker_after_a_quoted_one_on_the_same_line_is_extracted` | exit 1, `AssertionError`: `(1, 'vitest', …)` en vez de `pytest`; faltaba la cita por continuación | pass |
| `test_a_live_name_after_a_citaba_mention_on_a_continuation_line_is_extracted` | exit 1, `AssertionError`: `[] == [(1, …test_new_one), (4, …test_new_two)]` | pass |
| `test_citaba_in_a_marker_body_without_a_governed_name_does_not_block_the_continuation` | exit 1, `AssertionError`: extraía `test_old_same_line`, perdía `test_the_live_one` | pass |
| `test_the_line_that_resolves_a_citaba_mention_ends_the_continuation` | pasa en RED (afirma ausencia; es la exclusión de hoy) — la custodia el mutante G3 | pass |

### Mutación (contra el código final, sha `e4e043b6`; backup inmediato, OK/MISS, revertido con `cp`, sha igual)

| Mutante | Muere | Por |
|---|---|---|
| F1 la mención solo pierde la continuación (vuelta al comportamiento previo) | 2 failed | `AssertionError` |
| F2 un marcador citado a la izquierda se lleva la línea entera | 1 failed | `AssertionError` |
| G1 `citaba` vuelve a cortar el resto de la línea | 1 failed | `AssertionError` |
| G2 `citaba` en el cuerpo vuelve a bloquear la continuación | 1 failed | `AssertionError` |
| G3 la línea que resuelve la historia ya no termina la continuación | 1 failed | `AssertionError` |
| G4 el nombre gobernado queda en el cuerpo devuelto | 4 failed | `AssertionError` |

### Corpus

`python scripts/check-spec-citations.py`: antes **2111 / 27**, después **2110 / 27**. La única
diferencia, línea por línea (volcado completo de `collect_citations()` antes y después):
`frontend-auth/spec.md:1489`, `test_api_client_clears_and_attempts_no_renewal_on_401` (resolvía).
Es la fila 3 de la tabla de restauraciones, con el marcador TACHADO y entre backticks
(`` ~~`_Verificacion vitest:_ …`~~ → `test_…` ``): una mención, no una cita. El mismo test sigue
citado por `:694`, `:1049` y `:1257`. El arreglo de 002 no cambia ninguna fila del volcado;
`auto-instrumentation:163/180/223/280` y `semantic-retrieval:125` siguen sin cita,
`identity-provisioning:679` y `:196` y `auth-integration-tests:118` siguen citando el nombre vivo.

**Archivado simulado**: `_citation_at` sobre cada línea de este delta → 16 citas, las 16 resuelven,
0 no resueltas (antes: `:38` `test_on_the_next_line` no resolvía).

**Gates**: checker rc 0 (2110/27) · `task ci:validate` rc 0 · `ruff check .` OK · `ruff format
--check .` OK · los dos archivos de tests del checker 31 passed. Sin cambios en `src/`.

**Limitación nueva, declarada**: un nombre vivo que cae recién en la línea de abajo de la que
resuelve un `citaba` ("citaba `a`; ahora" + `b` abajo) no se ve: esa línea termina la
continuación. Medido con esa regla quitada (mutante G3 sobre el árbol real):
`auto-instrumentation:223` fabrica `test_redis_span_appears_as_child_for_blacklist_check` ("renombrado
desde", otro nombre retirado; no resuelve → gate rojo) y `:180` fabrica
`test_exporter_captures_db_system_postgresql_attribute_smoke` (resuelve: una verificación falsa
de un scenario **SIN VERIFICAR**). Distinguir esos casos del "ahora `b`" exige leer prosa.
