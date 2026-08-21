# Verify Report: ingest-markdown-json-and-decompression-bound

Mode: Strict TDD verify (full spec/design/tasks artifact set present). Date: 2026-08-14.

## 0. Already re-verified upstream (not repeated here)

Confirmed by real execution before this pass: backend 1253 passed / 1 skipped (base 1220/1, +33); frontend 481 passed / 2 skipped (base 479/2, +2); tsc --noEmit clean. 4 gates green: ruff check, ruff format --check (261 files), mypy src (126 files), lint-imports 3 kept / 0 broken. Bound empirically rejects a 1 GiB single-member bomb (0.12s), 200x1 MiB members under per-member cap (cumulative proof), 5000 empty members (member-count guard); accepts both legitimate DOCX fixtures. Mutation test on the DOCX wiring call fails when disabled, passes when restored (27 tests). MG-1 measured live: 32.2x headroom. Frontend has zero production diff. JSON root-null/empty-object/empty-array flatten to empty string; internal null leaf renders as null; colliding key paths render identically by design; malformed JSON raises ParseError; depth 101 raises ParseError.

This report covers what that pass did not: scenario-by-scenario spec coverage, Success Criteria one by one, a vacuous-test audit, cross-artifact coherence, comment truthfulness, and the estado-actual.md risk row.

## 1. Independent re-execution

Re-ran, independently of the report cited in section 0:

cd apps/backend && KB_REQUIRE_INTEGRATION=1 uv run pytest tests/unit/test_archive_bounds.py tests/unit/test_json_parser.py tests/unit/test_ooxml_expansion_headroom.py tests/unit/test_ingest_document_json_failures.py tests/unit/test_text_parsers.py tests/unit/test_formats_contract.py tests/unit/test_formats_endpoint.py -q

Result: 52 passed, 1 warning. Matches apply-progress's reported count exactly, from a fresh execution.

## 2. Spec scenario coverage matrix

### specs/api-endpoints/spec.md - markdown-and-json-uploads-accepted

- Scenario "markdown upload now accepted (201)": covered by test_markdown_upload_now_accepted_returns_201, tests/integration/test_upload_source_endpoint.py lines 406-417. Executed. Uses a fake parser registry (class _FakeParserFactory, lines 209-216) - legitimate, because the upload endpoint only calls list_supported_types() and never parses at upload time, so this proves the 415-to-201 flip without needing real DOCX/JSON parsing.
- Scenario "JSON upload now accepted (201)": covered by test_json_upload_now_accepted_returns_201, same file lines 420-431. Executed, same caveat.
- Scenario "/formats lists both new entries": covered by test_get_formats_lists_markdown_and_json_with_non_empty_metadata, tests/unit/test_formats_endpoint.py lines 161-186. Executed against the REAL, live registry (no get_parser_factory override) - this is the test that actually proves text/markdown and application/json are registered in production code, not merely in a fake.

### specs/archive-decompression-bound/spec.md - governed-read-cumulative-cap

- Scenario "true decompressed size crosses cap, rejected, bounded read": test_cumulative_over_cap_raises_parse_error, tests/unit/test_archive_bounds.py lines 76-105. Spies on zipfile.ZipExtFile.read and asserts the total bytes actually read stays under cap+chunk_size - a real byte-count assertion, not a mock-call count.
- Scenario "forged file_size header does not prevent rejection": test_forged_small_file_size_with_real_inflation_still_rejected, same file lines 113-129. Executed and passes, but the mechanism differs from what the scenario names - see Finding F1.
- Scenario "many members each under cap, cumulatively over it, rejected": test_cumulative_cap_is_enforced_across_members_not_per_member, lines 137-148. Executed: 5 members of 30 KiB each under a 100 KiB cap, 150 KiB cumulative, rejected.
- Scenario "archive within cap is accepted": test_archive_within_cap_completes_without_raising, lines 172-177. Executed.
- Member-count guard (required by the requirement text, not a numbered scenario): test_member_count_over_limit_raises_parse_error (lines 156-164). Corrupt-bytes wrapping: test_corrupt_bytes_raise_parse_error_not_bad_zip_file (lines 185-192). Both executed.

### specs/text-parsers/spec.md

Requirement markdown-content-type-aliases-txt-parser:
- Scenario "ParserFactory returns TXTParser for text/markdown": test_parser_factory_returns_txt_parser_for_markdown, tests/unit/test_text_parsers.py lines 154-164. Executed, asserts object identity (same singleton), matching the requirement's exact wording.
- Scenario "markdown bytes parse identically regardless of declared content type": test_markdown_bytes_parse_identically_to_plain_text, same file lines 167-179. Executed, but does not use a .md fixture and the fixture used contains no markdown syntax at all - see Finding F2.

Requirement json-parser-key-path-flattening: all seven scenarios map onto tests/unit/test_json_parser.py's parametrized table (lines 39-74: nested object with arrays and unicode, empty object, empty array, root null, root array of scalars, root bare scalar) plus test_malformed_json_raises_parse_error (lines 82-85) and test_unescaped_dot_in_key_collides_with_nested_path_by_design (lines 95-106). All executed and passing. One leaf-type gap found in this requirement's implementation - see Finding F3 (boolean-leaf rendering untested).

Requirement json-parser-depth-guard: test_depth_exactly_at_configured_limit_parses_successfully (lines 114-121) and test_depth_beyond_configured_limit_raises_parse_error_not_recursion_error (lines 124-129). Traced the recursion arithmetic by hand: a 100-layer nested fixture drives _flatten's depth argument through 1..100, and the boundary check (depth greater than max_depth) evaluates false exactly at 100, so it parses; a 101-layer fixture drives depth to 101, which raises before descending further. Both executed and the arithmetic matches the "checked on entry, before descending" design claim.

Requirement docx-parser (MODIFIED): the three pre-existing scenarios are unmodified byte-for-byte (test_docx_parser_returns_text_from_sample_docx, test_docx_parser_returns_empty_for_empty_docx, test_docx_parser_raises_parse_error_for_invalid_bytes, lines 277-307) and still pass. The new scenario "a DOCX that crosses the decompression bound is rejected before python-docx runs" is covered by test_docx_parser_rejects_before_reaching_docx_document_when_over_bound (lines 316-354), which spies on docx.Document and asserts it is never called; independently mutation-verified per section 0.

## 3. Success Criteria (proposal.md), one by one

- SC-1: Met, with a caveat. Unit identity plus an integration test asserting chunk_count >= 1 and status completed. The proposal's own "exact text" claim is not independently re-asserted anywhere with literal markdown syntax present - see F2. Not unsatisfiable, just under-exercised.
- SC-2: Met. The flattening table, executed.
- SC-3: Met. test_fitting_key_value_line_lands_in_a_single_chunk (tests/unit/test_json_parser.py lines 139-149) asserts exactly one chunk is produced and that the literal key-value pair is a substring of it - a real assertion, not a count-only check.
- SC-4: Met. Both a unit depth test and a use-case test (test_json_nested_beyond_max_depth_marks_source_failed_with_parse_prefix, tests/unit/test_ingest_document_json_failures.py lines 79-107) assert the exact status and error-prefix.
- SC-5: Met. Byte-count assertion executed and passing.
- SC-6: Met on outcome, with a mechanism note - see F1.
- SC-7: Met.
- SC-8: Met. Three pre-existing DOCX tests confirmed byte-identical and passing.
- SC-9: Met. The drift-gate contract test plus the real-registry formats test, both executed.
- SC-10: Met, verified by reading plus two new vitest cases. deriveContentType() in CreateSourceForm.tsx is unchanged; two new tests exercise both its MIME-match and extension-match branches with the new formats. Correctly scoped as derivation-logic-only, per the proposal's own honesty caveat.
- SC-11: Met. Four gates plus the full suite, independently re-verified in sections 0 and 1 of this report and by the orchestrator's prior run.

No criterion was found unsatisfiable by construction, and none names a test that does not exist. One cosmetic note: proposal.md's Success-Criteria checkboxes are all still unchecked even though every one is demonstrably met and tasks.md's own checkboxes are 100 percent checked. Not a coverage defect - tasks.md is this repo's authoritative completion tracker - but worth a housekeeping pass so the proposal does not read as unfinished at a glance.

## 4. Vacuous-test audit

Scanned every new or modified test file in this change for tautologies, mock-call-count assertions, log-capture-only proof, ghost loops over possibly-empty collections, and smoke-test-only patterns.

- No log-capture (caplog) usage anywhere in this change's new or modified files. The pre-existing caplog usages elsewhere in test_upload_source_endpoint.py are unrelated pre-existing tests, untouched by this change.
- No mock-call-count assertions in the new files. The DOCX wiring test's assertion that the Document spy was never called is an emptiness assertion on a real spy of a real call site, which is exactly the behavior under test, not an implementation-detail count.
- No ghost loops: the one loop-with-assertion pattern (the markdown integration test iterating chunks to assert non-empty text) is preceded by an assertion that at least one chunk exists, so the loop cannot silently pass over an empty collection.
- One genuine coverage gap was found by this audit - see Finding F3 below (an untested code branch, not a vacuous assertion).
- The table-driven JSON parser tests assert exact-string equality per case with distinct expected values, not type-only checks - real triangulation.

Assertion quality: 0 CRITICAL, 1 WARNING (F3, an untested branch rather than a bad assertion). No tautologies found, and no assertion is disconnected from a real production-code call.

## 5. Cross-artifact coherence

Checked spec vs design vs tasks vs code beyond the two contradictions the orchestrator already resolved (key-path escaping, root-null handling):

- No further contradictions found. Design decisions on the byte cap, member cap, and depth limit match Settings' defaults exactly. The text-parsers spec's flattening requirement now matches the design's key-path decision verbatim (no escaping, root null renders empty), matching the code.
- The design document's helper-signature sketch matches archive_bounds.py's actual signature exactly.
- The design document's claim that the bound call sits outside the existing try block is confirmed by reading docx_parser.py - the call precedes the try statement.
- tasks.md's coverage table names test functions verbatim; spot-checked the SC-1, SC-4, SC-5 through SC-7, and SC-9 rows during this pass, and every named test exists.

## 6. Comment and docstring truthfulness audit

archive_bounds.py: the module docstring's claim that ZipInfo.file_size is never trusted is confirmed true by reading the code - there is no reference to that attribute anywhere in the file. The claim that the cap is cumulative across every member is confirmed by the loop structure (a single running total across every member, never reset per member). The claim that a member-count guard exists is confirmed. No false claims found.

json_parser.py: the depth-guard description (checked on entry, before descending) is confirmed by code order - the depth check precedes the loop over children. The root and leaf rendering claims are confirmed by the flatten and render-leaf functions. One claim is broader than what is tested: the docstring states that empty containers at any level render or contribute an empty result, and this is true of the code (a nested empty dict or list is skipped silently), but no test exercises a nested empty container - only root-level empty object and empty array are tested. This is a minor, spec-irrelevant gap (the spec only discusses root-level emptiness), noted for completeness rather than as a defect.

docx_parser.py's new module comment, that the bound call sits outside the try block so its diagnostic reaches the operator verbatim, is confirmed structurally correct by reading the file.

No false comments were found in the three files named for this audit.

## 7. docs/architecture/estado-actual.md, the RISK-002-CAP row

Read the current row. Confirmed: it uses the RISK-002-CAP identifier (not the old RISK-002), states the risk is resolved, and describes the actual shipped mechanism - archive_bounds.py doing a governed read in 64 KiB chunks, never trusting the declared file size, with a 100 MiB cumulative cap and a 1024-member cap, invoked by DOCXParser before constructing the Document object. Every one of these facts matches the code read during this pass. The row also states the helper is format-agnostic (no Settings import, no DOCX-specific knowledge), which is confirmed true by reading archive_bounds.py's imports. The row's claim that XLSX/PPTX will reuse the helper unchanged, rather than it having been left deferred, is consistent with the proposal's stated deliberate deviation. The row is accurate; no issue found.

## 8. Findings

### F1 (SUGGESTION): the SC-6 test passes via a different mechanism than the one it names

test_forged_small_file_size_with_real_inflation_still_rejected forges the declared uncompressed size to a tiny value while the member truly inflates to 500 KiB. Per CPython zipfile internals (as already disclosed in apply-progress's own Learned note), a forged small declared size causes the stdlib's own read routine to truncate near the declared size and then fail its CRC check, raising BadZipFile - which this change's except clause converts to ParseError. So the test is satisfied via the invalid-archive path, not via the cumulative-byte-counter comparing real decompressed bytes against the cap for this specific input; that comparison is only proven reachable, for a correctly-declared header, by the neighboring unforged-cap test. The outcome the spec requires - still rejected, the header value never consulted to decide acceptance - does hold, since archive_bounds.py never reads the declared size anywhere. But SC-6 alone does not exercise the specific comparison line for this input. Both tests together fully cover the required property. Non-blocking, and already transparently disclosed in apply-progress.

### F2 (WARNING): the markdown verbatim-preservation scenario is tested with a fixture containing no markdown syntax

The text-parsers spec's scenario for cross-content-type parity says, given a .md fixture's raw bytes, both calls return the exact same string with markdown syntax present verbatim. The covering test uses a plain UTF-8 fixture (sample_utf8.txt) that was confirmed, by reading it, to contain no heading marks, no bold markers, and no code fences - and there is no .md fixture file anywhere in the fixtures directory at all. The test genuinely proves object-identity equivalence, which is a correct and sufficient proof given that text/markdown maps to the literal same parser singleton as text/plain - but it does not independently exercise "markdown syntax survives verbatim" with actual markdown syntax in any unit assertion. A separate integration test does feed real markdown syntax through the full pipeline, but its assertions only check that at least one non-empty chunk was produced - it never asserts that the markdown syntax characters literally appear in the resulting chunk text. So no test in the suite has an assertion of the form "the output contains the literal markdown syntax." Functional risk is low, since the parser is a proven pass-through, but the letter of the spec scenario is not met by its named covering test.

### F3 (WARNING): JSON boolean-leaf rendering is completely untested

The JSON parser's leaf-rendering function has a dedicated branch that renders a Python boolean as the lowercase strings true or false, diverging from Python's default string conversion. A search of every JSON-related test file for those two strings, case-sensitive, returns zero matches. One integration fixture payload does contain a boolean value, but that test's assertions only check two unrelated keys, never the boolean one. No unit test case in the parser's parametrized table includes a boolean leaf either. A mutation that deleted the boolean-specific branch, causing booleans to fall through to the default string conversion and render as capitalized True or False instead of lowercase true or false, would pass every test in the suite undetected. This is a real, executable gap; recommend adding one table case with a boolean leaf.

## 9. Summary

TDD Compliance: TDD evidence reported - yes. All tasks have tests - yes (12 of 12 rows have RED/GREEN evidence or an explicit rationale). RED confirmed - yes, all named test files exist. GREEN confirmed - yes, independently re-ran the seven-file subset (52 passed). Triangulation adequate - partial, F3 is a real triangulation gap (no boolean-leaf case). Safety net for modified files - yes, all four modified production files had their pre-existing tests re-run and confirmed green.

Assertion Quality: 0 CRITICAL, 2 WARNING (F2, F3 above).

## Verdict

PASS WITH WARNINGS. No CRITICAL issues. All three delta-spec requirement sets have executed, passing, covering tests for every scenario; two scenarios (the markdown-verbatim claim, the JSON boolean-leaf rendering) are covered by tests that pass for reasons narrower than their literal wording or full value space. All eleven Success Criteria are met by real execution evidence; SC-1 and SC-6 carry the same caveats as F2 and F1 respectively. The estado-actual.md risk row is accurate. No cross-artifact contradictions were found beyond the two the orchestrator already resolved. No false comments were found. No vacuous tests were found; F2 and F3 are coverage-breadth gaps, not sham assertions.

---

## Resolución de los hallazgos (orquestador, 2026-08-14)

Los dos WARNING se arreglaron antes de archivar, no se difirieron. Los dos eran de
la clase "test que pasa sin importar el comportamiento", que este repo ya pagó caro
en cambios anteriores, y los dos costaban minutos.

### F3 — rama booleana sin cubrir · **ARREGLADO**

**Confirmado por mutación antes de tocar nada**: borrando la rama
`isinstance(value, bool)` de `_render_leaf` (`json_parser.py`), los 16 tests del
archivo pasaban igual. Rama enteramente sin cubrir.

No era cosmético. `str(True)` en Python da `"True"`, así que sin esa rama un
`{"activo": true}` se indexaría como `activo: True` — texto que **ya no coincide
con el documento fuente**, justo en lo que alimenta el embedding.

Se agregaron 3 tests a `tests/unit/test_json_parser.py`:
`test_boolean_leaves_render_as_json_literals_not_python_repr`,
`test_boolean_leaves_inside_nesting_and_arrays_also_render_as_json_literals`,
`test_bare_boolean_root_renders_as_json_literal`. Cubren el camino plano, el
anidado, el de array y la raíz pelada.

El primero fija además el **orden dentro de `_render_leaf`**: en Python `bool` es
subclase de `int`, así que si el chequeo de `bool` cayera después de una rama
numérica, `True` se renderizaría como `1`. Eso ahora está pinneado.

**Verificado por mutación después**: con la rama borrada, 3 tests fallan.

### F2 — el test de markdown no probaba markdown · **ARREGLADO**

`test_markdown_bytes_parse_identically_to_plain_text` comparaba las dos rutas sobre
`sample_utf8.txt`, que **no contiene ni un `#`**. La igualdad se cumplía, pero no
afirmaba nada sobre markdown porque no había markdown en la entrada. El escenario del
spec pide explícitamente bytes de un fixture `.md` con la sintaxis presente verbatim.

- Se creó `tests/fixtures/sample.md` con sintaxis real: headings, listas ordenadas y
  no ordenadas, blockquote, code fence, tabla, énfasis, código inline, link con URL,
  acentuación UTF-8 y un emoji fuera del BMP.
- El test existente ahora usa ese fixture.
- Se agregó `test_markdown_syntax_survives_verbatim`, que afirma un marcador por
  familia de sintaxis. Sin él, alguien que "mejore" el parser agregando un stripper
  rompería la decisión de diseño (aliasear al `TXTParser`) con la suite en verde.

**Verificado por mutación**: apuntando `text/markdown` a un parser que stripea
headings, fallan los DOS tests — incluido el que antes era vacuo, que es la señal de
que se volvió real.

### F1 — el test de `file_size` forjado pasa por el corto de `zipfile` · **ACEPTADO, no arreglado**

El hallazgo es correcto y ya venía auto-declarado por la fase de apply. Se acepta
como SUGGESTION sin cambio, por dos razones:

1. **La propiedad de seguridad se sostiene y está probada por otro lado.** El código
   no lee `.file_size` en ningún punto (verificable por grep), y el orquestador probó
   empíricamente que el bound rechaza una bomba real de 1 GiB en 0.12s, el ataque
   acumulativo de 200 miembros y 5000 miembros vacíos, aceptando los DOCX legítimos.
2. Forzar que ese input concreto cruce la línea del cap acumulado en vez del corto de
   CRC de la stdlib exigiría construir un zip que miente en el header **y** cuyo
   stream infla más allá del cap sin disparar el CRC — un fixture frágil y acoplado a
   detalles internos de `zipfile`, para cubrir una línea que otros tests ya cubren.

Queda anotado acá para que nadie lo lea como cobertura olvidada.

### Estado final

Suite backend **1257 passed / 1 skipped** (era 1253 antes de estos arreglos; +4).
Cuatro gates estáticos verdes, `lint-imports` **3 kept / 0 broken**.

---

## Segunda pasada: review 4R acotado sobre la corrección de verify, y escalate (2026-08-14)

Después de la pasada de arriba, una corrección de verify posterior (no cubierta por
este archivo hasta ahora) agregó `Settings.json_max_output_bytes` y
`Settings.json_max_leaves` para cerrar un hallazgo CRÍTICO independiente: un ataque de
**muchas hojas diminutas** (`[0,0,0,...]`) — un upload de 25.0 MiB producía 13.107.201
hojas, un pico de **994 MiB**, y OOMKill (no `ParseError`) sobre el límite de 512Mi del
worker. Esa corrección se sometió a un review 4R acotado (fix-delta validator) antes de
darla por cerrada.

**Resultado: `escalate`.** El validador de fix-delta encontró — y el orquestador
**verificó midiendo, no infiriendo** — que los dos caps nuevos son **estructuralmente
ciegos** a una forma de ataque distinta y peor que la que motivó la corrección:

- `child_prefix = f"{prefix}.{key}"` (`json_parser.py`, dentro de `_flatten`) se
  construye **fuera de todo presupuesto**, y el prefijo de cada nivel queda vivo en el
  stack de recursión mientras dura esa rama de la recursión.
- Con claves de `L` bytes y profundidad `D`, la suma de todos los prefijos vivos a lo
  largo de la recursión es `L·D(D+1)/2` contra un input de solo `L·D` bytes —
  amplificación `(D+1)/2`. Con `json_max_depth=100` (el default shippeado) eso es
  **50.5x**.
- `json_max_leaves` no lo ve: el payload de ataque tiene **una sola hoja** al fondo de
  la anidación.
- `json_max_output_bytes` tampoco lo ve: para esta forma de ataque la salida flatten es
  **≤ al input por construcción** (una línea, un valor corto), así que el cap —
  configurado igual a `upload_max_bytes` — es **aritméticamente inalcanzable** para
  este vector, no solo insuficiente por un valor mal elegido.

**Medido por el orquestador** (payload: 100 niveles anidados, una clave de longitud
fija por nivel, una sola hoja al fondo):

| Upload | Pico de memoria del worker |
|---|---|
| 1.91 MiB | 102 MiB |
| 9.54 MiB | 510 MiB (cruza el límite de 512Mi de `values.yaml`) |
| 24.89 MiB | **1331 MiB** (cruza el límite de 1Gi de `values-aws.yaml`) |

24.89 MiB con **una sola hoja** fue **ACEPTADO** por ambos caps nuevos y peakeó en 1331
MiB — peor que los 994 MiB del ataque original de millones de hojas que la corrección
había sido escrita para cerrar. Como referencia de costo normal: un upload de
`text/plain` de 25 MiB (sin estructura, sin amplificación) cuesta **52 MiB** de pico.

**Desenlace: descope, no un tercer parche apresurado.** Un cap más no es la respuesta
correcta aquí — el defecto es de forma, no de valor: cualquier cap que mida hojas o
bytes de salida es ciego a un costo que vive en un lugar que ninguno de los dos mide
(el stack de recursión, no la salida). El bound correcto tiene que **cobrar los bytes
del prefijo al presupuesto en el momento en que se construyen**, lo cual es un cambio
de diseño del flattener, no un tercer cap superficial. Dado el patrón — esta es la
**segunda** vez que un cap de tamaño para JSON resulta ciego a una forma de ataque no
prevista — se decidió sacar `application/json` del alcance de este cambio en lugar de
intentar una tercera corrección bajo presión de cierre. El trabajo se preserva en
`openspec/changes/ingest-json-source-type/`, que arranca desde este hallazgo en vez de
redescubrirlo.

Markdown y el bound de descompresión OOXML (`RISK-002-CAP`) no están afectados por este
hallazgo — ninguno de los dos tiene una fase de "aplanado por key-path" ni construye
estructuras fuera de presupuesto — y se mantienen en el alcance entregado de este
cambio.
