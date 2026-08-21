# Verification Report: ingest-json-source-type

**Mode**: Full spec-driven verification (proposal/design/specs/tasks/apply-progress all present). Strict TDD mode active.
**Retry context**: Re-run after a prior attempt died to an API network error, not a code issue. This run re-executed all runtime evidence independently rather than trusting the orchestrator's prior claims at face value.

## Completeness

- Tasks: 34/34 checked (7/7 phases) in `sdd/ingest-json-source-type/tasks` -- confirmed against source: all described files exist with matching line counts.
- Prior full-suite run (orchestrator-verified, not repeated here): 1285 passed / 1 skipped, baseline 1238/1 (+47). Re-confirmed by re-running the new/changed test files directly (below) rather than the full 11-minute suite, since the delta is what's in question this pass.

## Runtime Evidence Executed This Pass

```
cd apps/backend && KB_REQUIRE_INTEGRATION=1 uv run pytest -o addopts="" \
  tests/unit/test_formats_contract.py tests/unit/test_text_parsers.py \
  tests/unit/test_json_bounds.py tests/unit/test_json_parser.py -q
-> 65 passed in 0.81s (exit 0)

KB_REQUIRE_INTEGRATION=1 uv run pytest -o addopts="" \
  tests/unit/test_json_time_ceiling.py tests/unit/test_json_memory_ceiling.py -q -v --durations=20
-> 8 passed in 32.68s (exit 0)

uv run ruff check <5 changed source/test files> -> All checks passed!
uv run ruff format --check json_bounds.py json_parser.py -> 2 files already formatted
```

Plus standalone Python scripts executed directly against the installed package to probe specific claims (see per-item evidence below), including one temporary source mutation (`json_parser.py:169`, `budget.charge_prefix` call commented out, then restored byte-for-byte and re-verified clean via `ruff check`/`ruff format --check`).

## Spec Scenario Compliance Matrix

### Domain: text-parsers (specs/text-parsers/spec.md)

| # | Scenario | Covering test | Status |
|---|---|---|---|
| 1 | Booleans render as JSON literals, not Python repr | test_json_parser.py:89-94 test_booleans_render_as_json_literals_not_python_repr | PASS (ran) |
| 2 | Key-path collision renders identically without escaping | test_json_parser.py:46-51 test_flat_key_and_nested_key_collide_without_escaping | PASS (ran) |
| 3 | Root null/{}/[] to "" (no_text_extracted path) | test_json_parser.py:67-70 test_root_null_or_empty_container_yields_empty_string (parametrized x3) | PASS (ran) |
| 4 | Internal null leaf still emits its line | test_json_parser.py:84-86 test_internal_null_leaf_still_emits_its_line | PASS (ran) |
| 5 | Nesting past configured depth is a hard reject | test_json_parser.py:119-123 test_nesting_one_level_past_configured_depth_is_hard_rejected | PASS (ran) |
| 6 | Oversized integer literal to ParseError, not bare ValueError | test_json_parser.py:143-148 test_oversized_integer_literal_raises_parse_error_not_bare_value_error | PASS (ran) |
| 7 | JSON registration and tripwire removal land atomically | test_formats_contract.py (both tests, drift gate) + source inspection: parser_factory.py:79, formats.py:40, tripwire absent from test_text_parsers.py | PASS (ran + inspected; the "same commit" clause is a process/git-history claim, not independently runtime-testable, but the resulting registry/metadata state is verified consistent and drift-gated) |

Behaviors stated in the requirement prose but not broken into formal scenarios (dot-indexed arrays, root-array index addressing, bare-scalar root, malformed-JSON to ParseError, invalid-UTF-8 to ParseError) are ALSO covered by passing tests (test_array_renders_dot_indexed_never_bracket_indexed, test_root_array_is_index_addressed, test_bare_scalar_root_renders_the_bare_value_no_key_prefix, test_malformed_json_raises_parse_error, test_invalid_utf8_bytes_raise_parse_error_not_unicode_decode_error) -- bonus coverage beyond the formal scenario list, not a gap.

### Domain: json-ingestion-memory-bound (specs/json-ingestion-memory-bound/spec.md)

| # | Scenario | Covering test | Status |
|---|---|---|---|
| 1 | Oversized array-of-arrays rejected before decoding | test_json_parser.py:260-273 parametrized id array-of-arrays-25.1x-parse-amplification | PASS (ran) |
| 2 | Oversized array-of-small-objects rejected before decoding | same test, id array-of-small-objects | PASS (ran) |
| 3 | Oversized single-array-of-strings rejected before decoding | same test, id single-container-array-of-strings | PASS (ran) |
| 4 | Payload at/under cap proceeds to parsing | test_json_parser.py:338-346 test_payload_at_or_under_input_cap_proceeds_to_decoding | PASS (ran) |
| 5 | Escalated deep-nesting/large-key/single-leaf attack rejected, with raw size AT OR UNDER json_max_input_bytes | NONE at required specificity -- see CRITICAL-1 below | CRITICAL -- UNTESTED |
| 6 | Ordinary, shallow key-paths unaffected | test_json_parser.py:110-116 test_nesting_at_configured_depth_succeeds, test_nested_object_renders_dot_separated_key_path | PASS (ran) |
| 7 | Many tiny leaves exceed the leaf cap | Only a shrunk-cap (JSON_MAX_LEAVES=2) demo exists -- see CRITICAL-2 below | CRITICAL -- UNTESTED at shipped-default scale |
| 8 | A single large string value is accepted (false-positive guard) | test_json_parser.py:296-306 test_corpus_shape_6_one_giant_cheap_string_is_accepted | PASS (ran) |
| 9 | Every corpus shape stays under the declared 300 MiB ceiling at the input cap | test_json_memory_ceiling.py (7 parametrized cases, tracemalloc) | PASS (ran, 32.68s this session; peaks well under 314,572,800 bytes) |

## CRITICAL Findings (execution-verified; implementation is correct, tests are the gap)

### CRITICAL-1 -- spec's own "escalated deep-nesting" scenario has no asserting test

specs/json-ingestion-memory-bound/spec.md:65-76 requires: a document nested 100 levels deep with large keys and one leaf, AT OR UNDER json_max_input_bytes (so the pre-parse cap alone does not explain rejection), must raise ParseError during flattening.

- test_json_parser.py:276-293 (test_corpus_shape_5_deep_nesting_large_keys_rejected_before_decoding) uses key_size = 84_000, which the test itself asserts is OVER _CAP (assert len(raw) > _CAP) -- it explicitly proves rejection via json_max_input_bytes (asserted via the json.loads spy), the opposite of what this scenario requires.
- The only fixture in the repo that actually satisfies the scenario's precondition (raw <= 8 MiB, deep nesting, rejected via the flatten-time prefix cap) is test_json_memory_ceiling.py:53-61 (_deep_large_keys_at_cap, key_size = 80_000) -- but that test's assertion is `assert peak <= _DECLARED_CEILING_BYTES` after a bare `except ParseError: pass`. It never asserts that ParseError was raised at all, let alone that it names json_max_prefix_bytes. If a regression silently ACCEPTED this shape (cap fails to fire), this test would still pass.
- I built the exact _deep_large_keys_at_cap fixture and ran it directly against the installed parser:
  key_size=80_000, depth=100 -> raw=8,000,601 bytes (under 8,388,608 cap)
  -> REJECTED: "JSON key-path prefixes accumulate to 34,800,406 bytes, exceeding the configured limit of 33,554,432 bytes (json_max_prefix_bytes)."
  The implementation is correct. No test in the suite asserts this outcome.
- test_prefix_over_shrunk_prefix_cap_names_its_own_setting (test_json_parser.py:197-211) only proves the mechanism exists at a trivial, artificially shrunk scale (JSON_MAX_PREFIX_BYTES=50, depth 20, 10-byte keys) -- it does not prove the shipped defaults (8 MiB input cap / 33.5 MiB prefix cap) actually catch a realistic deep-chain attack under the input cap.

Action needed: add an assertion-bearing test in test_json_parser.py using a fixture shaped like _deep_large_keys_at_cap (raw strictly under 8 MiB, depth 100) that asserts pytest.raises(ParseError, match="json_max_prefix_bytes").

### CRITICAL-2 -- "many tiny leaves exceed the leaf cap" untested at shipped-default scale

specs/json-ingestion-memory-bound/spec.md:96-102 requires a [0,0,0,...] array sized so leaf count exceeds json_max_leaves (500,000 shipped default) to raise ParseError, and the parent requirement explicitly demands the leaf/output caps be "revalidated against json_max_input_bytes so that a document at the input cap cannot still produce leaves... past either limit."

- test_json_parser.py's only json_max_leaves-shipped-scale-adjacent fixture is corpus shape id many-tiny-leaves (test_corpus_shapes_1_to_4_rejected_before_decoding), which is sized OVER _CAP and asserts rejection via json_max_input_bytes -- it never reaches the leaf-counting code at all (confirmed by the json.loads spy assertion in that same test).
- The only test naming json_max_leaves at the JSONParser level is test_leaves_over_shrunk_leaf_cap_names_its_own_setting (test_json_parser.py:179-185), using JSON_MAX_LEAVES=2 -- again a shrunk-cap demo of the mechanism, not proof that the shipped 500,000 default is actually reachable-and-enforced for an under-input-cap document.
- test_json_bounds.py's leaf tests exercise FlattenBudget directly (max_leaves=1 or 2), not JSONParser, and not shipped scale.
- I constructed the exact scenario the spec/requirement describes and ran it:
  [0,0,0,...] x 600,000 elements -> raw=1,200,001 bytes (well under 8 MiB cap)
  -> REJECTED: "JSON flattens to more than 500000 leaves (json_max_leaves exceeded)."
  and independently confirmed that test_json_memory_ceiling.py's own many-tiny-leaves fixture (sized at/just under the 8 MiB cap, ~4.19M potential leaves) also hits this exact cap when run standalone -- again, only inside a test that swallows the exception generically and never asserts it.

Action needed: add an assertion-bearing test in test_json_parser.py, sized so raw stays under json_max_input_bytes but leaf count exceeds the shipped 500,000, asserting pytest.raises(ParseError, match="json_max_leaves").

Both gaps share the same root cause: every "shipped-default-scale" corpus test that names a specific over-cap shape is built to exceed json_max_input_bytes first (so it's caught by the pre-parse cap, never reaching the flatten-time caps), and the only fixtures that actually reach the flatten-time caps at shipped scale live in the memory-ceiling module, which deliberately does not assert which cap fired or that one fired at all. The mechanism is proven correct at toy scale (shrunk-cap tests), and the fixtures needed already exist elsewhere in the repo -- they are simply not wired to a correctness assertion.

## WARNING Findings

### WARNING-1 -- test_json_time_ceiling.py's 10s bound is a weaker regression pin than its own docstring claims

The module's docstring frames the fixture + 10s bound as pinning "the CPU-DoS finding" against a regression in charge_prefix. I tested this by mutating the code (temporarily commenting out `budget.charge_prefix(child_prefix_bytes)` in json_parser.py:169, then restoring it byte-for-byte and re-verifying ruff check / ruff format --check clean):

- With charge_prefix disabled entirely, the test DOES fail -- but via `Failed: DID NOT RAISE` at line 84 (`with pytest.raises(ParseError, match="json_max_prefix_bytes")`), after taking 66.62s to run to completion. The `elapsed <= 10.0` assertion at line 88 is NEVER REACHED -- pytest's raises() context manager fails as soon as the with-block exits without an exception, before the following code executes.
- To confirm the timing assertion has independent teeth for a narrower regression class (cap misconfigured rather than fully disabled), I re-ran the identical 296,000-sibling fixture with JSON_MAX_PREFIX_BYTES raised to 999_999_999_999_999 (a config-drift regression that leaves the charge_prefix call itself intact): the run did not complete within 150s (background command exit code 124 / timeout). This confirms the underlying O(n) child_prefix-string-building cost is real, and that the currently-fast 0.16s measured this session is due entirely to the cap firing after ~7 edges -- not because the shape is cheap.

Net: the module is not an unfalsifiable test -- it does fail under the most likely regression (disabling the cap), just via a different assertion than the one the docstring foregrounds, and it does have real, verified discriminating power against a subtler regression (cap raised/misconfigured without disabling the call). The 10s bound (33x the measured 0.16-0.30s) is not itself the load-bearing check for the primary regression shape; classified as WARNING rather than CRITICAL because the test module as a whole still fails on the mutation tried, just not via the line its own comments emphasize.

### WARNING-2 -- memory/time ceilings share a process, not just separate modules

test_json_memory_ceiling.py and test_json_time_ceiling.py correctly never mix tracemalloc and perf_counter assertions in the same test, and the _traced fixture properly pairs tracemalloc.start()/tracemalloc.stop() per test case. But both modules run inside the SAME pytest process (no subprocess boundary), relying entirely on the fixture's `finally: tracemalloc.stop()` to prevent cross-contamination -- this is functional isolation via disciplined start/stop pairing, not true process isolation. Verified tracemalloc is stopped before the time-ceiling test in this session's combined run (0.16s, matching the untraced baseline) -- no live evidence of actual contamination; this is a structural fragility note, not an active defect.

## Verified Findings from Earlier 4R / Prior Corrections (still intact)

- Key-path collision without escaping: intact (json_parser.py:170, no encoding), tested.
- Root null/{}/[] to "": intact (json_parser.py:108-119), tested.
- Internal null leaf still emits: intact, tested.
- Bool-before-int check: intact -- _render_leaf (json_parser.py:185-196) checks isinstance(value, bool) before any numeric branch; bool never falls into a numeric str() render. Tested.
- Depth guard checked on entry, before descending: intact -- _flatten (json_parser.py:151-155) raises before iterating items. Tested.
- UnicodeDecodeError and ValueError to ParseError: intact (json_parser.py:99-106), both tested.

## Comment/Docstring Veracity Sweep

- The previously-flagged self-contradictory settings.py comment ("unchanged" describing a value lowered from 1,000,000 to 500,000) is FIXED: settings.py:271 now reads "Lowered from a prior 1,000,000 (design.md D4)..." -- consistent with the actual 500_000 value on the next line.
- Cross-checked all D4/D5 arithmetic in settings.py:255-295 by hand: 25.1x amplification x 8 MiB ~ 200.8 MiB; 64 B/leaf x 500,000 ~ 30.5 MiB; 2x16,777,216 = 32 MiB (output); 33,554,432 = 32 MiB (prefix); sum 295.3 MiB <= 314,572,800 (300 MiB). All figures internally consistent -- no new false arithmetic claims found.
- Searched the full repo for "unchanged" (30 hits) -- none of the JSON-ingestion-related files carry a stale/self-contradictory instance; the one prior offender is the fixed line above.
- json_bounds.py and json_parser.py docstrings cross-checked line-by-line against actual code behavior (charge ordering, exception wrapping, root handling) -- all claims match implementation.

## Registration/Registry Atomicity

- parser_factory.py:79 -- "application/json": JSONParser() present in _REGISTRY.
- formats.py:40 -- "application/json": ("JSON Document", (".json",)) present in _FORMAT_META.
- test_application_json_is_not_registered tripwire: confirmed absent from test_text_parsers.py (grepped, zero matches).
- test_formats_contract.py drift gate (both directions: missing-metadata AND stale-metadata) ran and passed as part of the 65-test batch above.

## Design Coherence

No deviations from design.md that break a spec. Apply-progress's disclosed deviation (shape-7 test using ~20 siblings instead of ~296k) was independently re-verified by execution: the cumulative prefix charge crosses json_max_prefix_bytes at exactly n=7 siblings (tested n=1,3,5,6,7,8,10,20 -- rejection begins at n=7), confirming the disclosed deviation is accurate and the minimal fixture is not vacuous.

## Final Verdict: FAIL

Two CRITICAL findings block clean archive: spec scenario 5 (escalated deep-nesting/large-key/single-leaf, json-ingestion-memory-bound) and spec scenario 7 (many-tiny-leaves-exceed-leaf-cap, json-ingestion-memory-bound) have no assertion-bearing covering test at shipped-default scale, per the hard rule "a spec scenario is compliant only when a covering test passed at runtime." The underlying implementation was independently verified correct for both scenarios by direct execution against the installed package -- this is a test-suite gap, not a production defect, and the fix is a small, mechanical addition (2 new test functions, reusing fixtures that already exist elsewhere in the repo) rather than a design or implementation change.

---

## Resolución de los hallazgos (orquestador, 2026-08-14)

Los 2 CRITICAL se cerraron. El WARNING-2 se cerró con algo mejor que un parche.

### CRITICAL-1 y CRITICAL-2 — **CERRADOS**

Verificados ejecutando ANTES de tocar nada, y el diagnóstico del verify era exacto:
**el código ya rechazaba correctamente los dos ataques; ningún test lo afirmaba.**

| | Ataque a los defaults ENVIADOS | Veredicto del código | Test que lo afirmara |
|---|---|---|---|
| C1 | claves de 80 KB × 100 niveles, 1 hoja, **8.000.601 bytes** (bajo el cap) | rechazado por `json_max_prefix_bytes` (34.8 MB > 33.5 MB) | ninguno |
| C2 | 600.000 hojas, **1.200.003 bytes** (bajo el cap) | rechazado por `json_max_leaves` | solo con el cap encogido a `2` |

Dos observaciones que valen más que el arreglo:

1. **La cobertura parecía existir.** El test de la forma 5 declara en su docstring que
   el cap de prefijo "se ejercita por separado" — y ese *separado* consumía el fixture
   correcto (`test_json_memory_ceiling.py:53-61`) con `except ParseError: pass`, sin
   afirmar nada. Un lector del docstring concluye que está cubierto.
2. **Un cap probado solo con su valor encogido no prueba que el valor desplegado sirva.**
   `JSON_MAX_LEAVES=2` por monkeypatch valida el mecanismo, no el número que se envía.

Se agregaron dos tests que afirman **cuál** cap dispara, no solo que hubo `ParseError`:
`test_deep_large_keys_under_input_cap_are_rejected_by_the_prefix_cap` y
`test_many_leaves_under_input_cap_are_rejected_by_the_leaf_cap`. Los dos afirman primero
que el fixture queda BAJO `json_max_input_bytes`, porque si se pasa lo ataja el
pre-parseo y el test pasaría sin ejercitar nunca el cap que dice medir.

**Verificados por mutación**: desactivando `charge_prefix` (`json_parser.py:169`) falla el
primero; desactivando `charge_leaf` (`:179`) falla el segundo; restaurados, 30 pasan.

### WARNING-2 — **CERRADO convirtiendo disciplina en chequeo**

El aislamiento memoria/tiempo dependía de que cada test pareara bien
`tracemalloc.start()/stop()`. Nadie lo verificaba.

Se agregó un fixture autouse en `test_json_time_ceiling.py` que **se niega a medir tiempo
si `tracemalloc` está activo**. Verificado que discrimina: plantando un test que deja el
tracing abierto, el módulo de tiempo falla con su mensaje.

Importa porque el modo de falla no habría sido ruidoso: habría sido un techo de tiempo
**pasando por la razón equivocada**, inflado ~10x (medido en esta sesión: 24.77 s donde el
real era 2.65 s). Un test verde que mide mal es peor que uno ausente.

### WARNING-1 — **ACEPTADO sin cambio**

El bound de 10 s del techo de tiempo no es la causa próxima de fallo para la regresión más
probable (desactivar `charge_prefix` hace fallar por `DID NOT RAISE` a los 66 s, sin llegar
a la línea del tiempo). El propio verify confirmó que la aserción de tiempo **sí** tiene
dientes contra una regresión más estrecha (subir el cap sin desactivar la llamada: >150 s).
Se acepta: el test no es vacuo, y ajustar el bound para que sea la causa próxima lo haría
frágil frente a la varianza de CI.

### Estado final

Suite **1287 passed / 1 skipped** (era 1285; +2 tests nuevos). Cuatro gates verdes,
`lint-imports` 3 kept / 0 broken.

Nota sobre tiempos: la misma suite midió 811 s y 435 s en corridas consecutivas sin cambios
relevantes. **La varianza de testcontainers hace que un solo número no sirva** para juzgar
regresiones de tiempo; usar la medición por módulo aislado.
