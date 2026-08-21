# Design: Ingest `application/json`

> Inputs: `proposal.md` (agreed plan), `exploration.md` (measured cost model),
> `reference/json_parser.py.txt` (retired implementation), `archive_bounds.py`
> (the discipline this mirrors). The arithmetic below is derived from
> `exploration.md`'s measurements, not chosen.

## Technical Approach

Four bounds, one per *enumerated allocation site*, each with its own counter and
its own error message. The root defect of the previous attempt was budgeting the
*visible* costs (leaves, output bytes) instead of enumerating every allocation.
This design enumerates four: `json.loads`' tree, prefix strings, leaf lines, and
the final `join`. Each is charged where it happens.

> **Review Unit 6 correction (2026-08-15):** this section previously said
> "Three bounds" while the very next sentence says "four" — a contradiction
> introduced during editing, not a change in scope. It has always been four:
> the pre-parse input cap, `charge_prefix`, `charge_leaf`, and `charge_output`.

## Architecture Decisions

### D1: Pre-parse input cap lives in the parser, via a format-agnostic helper

**Choice**: new `infrastructure/parsers/json_bounds.py` exposing
`assert_input_within_bounds(raw, *, max_input_bytes)` and `FlattenBudget`. No
`Settings` import, no JSON knowledge beyond the budget shape. `json_parser.py`
reads `Settings` and passes numbers in.

**Alternatives**: (a) inline in `JSONParser.parse` — untestable without 8 MiB
fixtures, and mixes policy with mechanism; (b) in the upload router — the
transport layer would own format-specific memory economics, and the bound would
not hold for any non-HTTP ingestion path.

**Rationale**: exact precedent — `ooxml_max_decompressed_bytes` is checked inside
`DOCXParser`, not the upload router, through a format-agnostic helper with no
`Settings` coupling. Parse cost is a property of the format. `infrastructure`
importing `api.settings` is established (`docx_parser.py:28`).

### D2: Charge the prefix per EDGE (each `child_prefix` construction), not per node entry

**Choice**: charge the *projected UTF-8 byte length* of `child_prefix` to the
budget immediately before the f-string is built. `_flatten` carries
`prefix_bytes: int` so the length is computed incrementally
(`prefix_bytes + 1 + len(str(key).encode())`) — never by re-encoding the whole
prefix per level, which would be quadratic.

**Alternatives**: charge on entry to each *node* (once per container).

**Arithmetic**. Keys of `L` bytes, depth `D`, one leaf: per-edge charges
`L + 2L + … + D·L = L·D(D+1)/2` — exactly the live-prefix sum measured in
`exploration.md` (50.5x at D=100). Per-node-entry charges the same total for a
chain, but **charges nothing for leaf edges and nothing for empty-container
edges**, because those nodes are never entered. Both variants bound the attack;
only the per-edge variant charges every string that is actually allocated.

**Rationale**: per-node-entry is only sound via a liveness argument ("those
prefixes are transient, one at a time"). Reasoning about what the memory cost
"really is" instead of charging the allocation is precisely how this shipped
broken twice. Per-edge is strictly ≥ per-node, needs no liveness argument, and
its counter bounds *allocation traffic*, which upper-bounds *peak live bytes*.

**Double-charging**: there is none — each edge is visited once, and a container's
prefix is charged once, not once per descendant. The bound is conservative
relative to peak live memory (it never releases), not relative to allocations.

### D3: One `FlattenBudget` object, three independent counters

**Choice**: `charge_prefix(n_bytes)` (before building `child_prefix`),
`charge_leaf()` (before rendering the value), `charge_output(line)` (after
render, before append). Three counters, three caps, three distinct `ParseError`
messages each naming its own setting.

**Alternative rejected**: folding prefix bytes into the output-byte account. It
would make `json_max_output_bytes`' meaning ambiguous and its error message
misleading, and the counters have genuinely different reachability profiles.

### D4: Cap values are re-derived from the 8 MiB input cap — two change

The old values were chosen when input could be 25 MiB. Re-checked for
*reachability* (a cap that can never fire is the defect that escalated the last
review) and for *fit under the memory ceiling* (D5).

| Cap | Old | New | Max reachable from 8 MiB input | Verdict |
|---|---|---|---|---|
| `json_max_input_bytes` | — | `8_388_608` | — | new (proposal, closed) |
| `json_max_depth` | `100` | `100` (unchanged) | unbounded | reachable; still needed — 1-byte keys at D=100 charge only ~10 KB of prefix, so the prefix cap cannot replace it |
| `json_max_leaves` | `1_000_000` | **`500_000`** | `4_194_303` (`[0,0,…]` = `2n+1` bytes) | reachable either way; lowered to fit D5 |
| `json_max_output_bytes` | `26_214_400` | **`16_777_216`** | ~TiB (a 4 MiB key × 500k leaves ⇒ ~2 TiB output) | reachable; re-coupled to `2 ×` JSON's own input cap instead of the now-stale `upload_max_bytes` |
| `json_max_prefix_bytes` | — | `33_554_432` | ~TiB, same construction | new; set to `2 ×` output cap because legitimate deep-but-narrow documents charge up to ~D/2 × their output bytes |

Neither surviving cap is vacuous. **The old pair does not fit** the ceiling:
`2 × 25 MiB + 64 B × 1M = 50 MiB + 61.0 MiB = 111.0 MiB` (review Unit 6
correction: a prior revision of this line said "104.4 MiB" — arithmetic
error, not a different derivation; `64 B × 1_000_000 = 64,000,000 B =
61.0 MiB`, not the smaller figure that was here) already exceeds the 99 MiB
flatten headroom before the prefix cap is added. That is why two values move.

### D5: Declared total ceiling — 300 MiB of `parse()`-attributable allocation

Conservative sum of independent per-phase worst cases:

| Term | Bytes | Derivation |
|---|---|---|
| `json.loads` tree (stays live through flatten) | 210,554,061 (200.8 MiB) | `8_388_608 × 25.1` — the 25.1x ceiling is structural (~75 B CPython container ÷ 3 B minimal JSON container) |
| flatten: leaf `str` objects + list slots | 32,000,000 (30.5 MiB) | `64 B/leaf × 500_000`; 64 B/leaf derived from the measured `[0,0,…]` case (994 MiB peak / 13.1M leaves, minus tree and baseline ⇒ ~61 B/leaf) |
| flatten: output text + the `"\n".join` duplicate | 33,554,432 (32 MiB) | `2 × json_max_output_bytes` |
| flatten: live prefix bytes | 33,554,432 (32 MiB) | `json_max_prefix_bytes` |
| **Total** | **309,662,925 (295.3 MiB)** | ≤ **declared 314,572,800 (300 MiB)** |

Pod arithmetic: `100 MiB baseline (bge-m3 tokenizer) + 300 MiB = 400 MiB` of
`512Mi`, i.e. 78%, leaving ~112 MiB for allocator fragmentation and the rest of
the pipeline. The sum is conservative: the 25.1x parse shape
(`[[0],[0],…]`) yields 2,097,152 leaves at 8 MiB, so it aborts on the leaf cap
and its real joint peak is ~232 MiB, not 295 MiB.

> **Review Unit 1 correction (RISK-001, 2026-08-15).** The table above is the
> ORIGINAL derivation and is kept for audit trail, but its Term 1 (`json.loads`
> tree) undersold the real worst case: the 25.1x figure came from a
> SIBLING-heavy corpus (`[[0],[0],…]`); a NESTED shape (`[[[…[]…]]]`, no
> commas paid per level) reaches ~45x, not 25.1x — measured 44.97x, peak
> 282,819,327 B at the (now-lowered) 6 MiB input cap. `json_max_input_bytes`
> moved from `8_388_608` to `6_291_456` for this reason (see that field's own
> comment in `api/settings.py` for the full derivation), which changes Term 1
> to 269.7 MiB (282_819_327 B) at THIS cap. Es UN valor, no un rango: los dos
> numeros son el mismo dato, uno en bytes y otro en MiB.
>
> This does **not** mean the framing above is a sum that must be re-added to
> 364+ MiB: it was never actually additive for one request, and the SAME
> shape that maximizes Term 1 (the nested-list shape) has ZERO leaves, ZERO
> output bytes, and a per-edge key too short to move Term 4 either — Terms
> 2-4 are each maximized by a DIFFERENT shape, not the same one. The correct
> framing (also applied to `api/settings.py`'s NOTE, and the ceiling
> discipline is checked PER-SHAPE, never summed, in
> `tests/unit/test_json_memory_ceiling.py`) is: **the 300 MiB ceiling is a
> per-shape maximum across four independent worst cases, not an additive
> total for a single request.** Every individual shape in the corpus stays
> `<= 314,572,800` — that is the actual invariant, and it is what the test
> asserts.

### D6: Ceiling measurement — tracemalloc for memory, wall clock for time, never together

**Choice**: two separate test modules, never the same process.
- `test_json_memory_ceiling.py`: `tracemalloc.start()` → `parse()` (or
  `pytest.raises(ParseError)`) → assert `get_traced_memory()[1] ≤ 314_572_800`.
  Runs at **shipped defaults**, over the full corpus. **No timing assertion.**
- `test_json_time_ceiling.py`: `time.perf_counter()`, **no tracemalloc**, generous
  wall-clock bound. Needed because the empty-container-fanout shape (D7) is an
  allocation-*traffic* attack, not a peak-memory one.

**Rationale**: measured in this session — `tracemalloc` inflates wall time ~10x
(24.77 s reported for a 2.65 s operation) while remaining accurate for memory. A
test that asserts both in one process asserts one of them wrong. `tracemalloc`
counts Python allocations only, which is why the ~100 MiB native/tokenizer
baseline is excluded from the 300 MiB figure and reconciled separately above;
RSS ≥ tracemalloc peak, absorbed by the ~112 MiB headroom.

### D7: Corpus gains a shape the proposal's table does not have

`{"<4 MiB key>": {"a": {}, "b": {}, … }}` — **zero leaves, zero output bytes**,
and every `child_prefix` is still constructed (the reference builds it before the
`isinstance` check, `json_parser.py.txt:222`). `json_max_leaves` and
`json_max_output_bytes` are both structurally blind to it; only
`json_max_prefix_bytes` sees it. Same failure class as the escalate, different
shape. It goes in the corpus.

> **CONFIRMADO MIDIENDO por el orquestador (2026-08-14).** Se construyó el payload y se
> simuló el bucle de aplanado de la referencia, que construye `child_prefix` ANTES del
> `isinstance` (`reference/json_parser.py.txt:222-223`). Resultado:
>
> | Métrica | Valor |
> |---|---|
> | Input | 8.29 MiB |
> | Hijos internos (contenedores vacíos) | 307.529 |
> | **Hojas producidas** | **0** ← `json_max_leaves` CIEGO |
> | **Bytes de salida** | **0** ← `json_max_output_bytes` CIEGO |
> | **Bytes de prefijo construidos** | **1201.29 GiB** |
> | **Tiempo del aplanado** | **91.23 s** |
> | Amplificación de tráfico de asignación | **≈148,000× del input** (review Unit 6 correction: una revisión previa escribió "148.328x", que en notación inglesa se lee 148.3× — el valor real es del orden de 148 MIL, no 148; ver nota debajo sobre por qué se usa "≈" en vez de una cifra falsamente precisa) |
>
> **Dos correcciones sobre una primera lectura de esta misma medición**, anotadas porque el
> artefacto tiene que decir lo que la medición dice y no lo que se supuso primero:
>
> 1. Una corrida anterior se pasó de un timeout de 600 s y se atribuyó eso al aplanado. **Es
>    falso**: el aplanado tarda **91.23 s**. Los 600 s estaban dominados por la CONSTRUCCIÓN
>    del payload en Python (armar un dict con 300k claves y serializarlo con `json.dumps`),
>    no por el ataque. El test del corpus debe construir el payload de forma eficiente o el
>    costo del fixture va a enmascarar lo que mide.
> 2. Este payload concreto pesa 8.29 MiB, o sea **queda por ENCIMA del cap de 8 MiB** y el
>    pre-parseo lo rechazaría. Escalado a justo por debajo del cap son ~296k hijos, ~1160 GiB
>    de tráfico y ~88 s. El hallazgo se sostiene intacto; el fixture del corpus tiene que
>    quedar bajo el cap para que ejercite el cap de prefijo y no el de input.
>
> Lo que la medición confirma:
> - Los dos caps viejos son **estructuralmente ciegos**: 0 hojas y 0 bytes de salida.
> - Es un ataque de **tráfico de asignación**, no de pico de memoria. Cada prefijo es
>   transitorio y se libera, así que **ninguna sonda de memoria lo ve**. Es un DoS de CPU:
>   ~88 s de worker por un upload de 8 MiB, y con `max_jobs = 1` eso demora la cola de todos
>   los demás tenants.
> - Por eso el techo de tiempo TIENE que ser un test separado del de memoria. Un test de pico
>   no puede cubrir las dos propiedades, y este payload es la prueba.
>
> `json_max_prefix_bytes` sí lo corta, porque cobra cada prefijo al construirlo y aborta
> muy antes de agotar los hermanos (200.213 al cap actual de 6 MiB; el fixture se
> dimensiona contra el cap, no contra un literal) (review Unit 6 correction: una revisión previa
> agregó acá una segunda línea — "mucho antes de las 450k iteraciones" — que
> contradecía esta cifra sin ningún cálculo detrás; eliminada, no reemplazada, porque
> no describía ninguna medición real).

## Data Flow

```
raw bytes ──► assert_input_within_bounds(raw, max_input_bytes)   ← REJECT here (8 MiB)
                    │  outside try/except: message reaches the operator verbatim
                    ▼
              json.loads(raw)  ──► ParseError on JSONDecodeError | UnicodeDecodeError
                    │                          | RecursionError  | ValueError (int-str digit limit)
                    ▼  tree stays LIVE below
              _flatten(value, prefix, prefix_bytes, depth, lines, budget)
                    │
                    ├─ depth > max_depth ─────────────────► ParseError
                    ├─ charge_prefix(prefix_bytes+1+key)  ─► ParseError (json_max_prefix_bytes)
                    │  └─ THEN build child_prefix
                    ├─ charge_leaf()  ────────────────────► ParseError (json_max_leaves)
                    │  └─ THEN render the value
                    └─ charge_output(line) ───────────────► ParseError (json_max_output_bytes)
                       └─ THEN lines.append(line)
                    ▼
              "\n".join(lines)
```

Every charge precedes the allocation it pays for — `archive_bounds`' discipline:
abort within one unit of crossing, never accumulate-then-measure.

## File Changes

| File | Action | Description |
|---|---|---|
| `apps/backend/src/mobeats_kb/infrastructure/parsers/json_bounds.py` | Create | `assert_input_within_bounds` + `FlattenBudget`. No `Settings`, no JSON specifics. Mirrors `archive_bounds.py`. |
| `apps/backend/src/mobeats_kb/infrastructure/parsers/json_parser.py` | Create | `JSONParser`. Reuses the reference's key-path rendering, root handling, bool-before-int check, depth guard; rewrites the budget; adds the pre-parse call and `ValueError` catch. |
| `apps/backend/src/mobeats_kb/api/settings.py` | Modify | 5 settings with the D4/D5 arithmetic in comments. |
| `apps/backend/src/mobeats_kb/infrastructure/parsers/parser_factory.py` | Modify | `_REGISTRY["application/json"] = JSONParser()`. |
| `apps/backend/src/mobeats_kb/api/schemas/formats.py` | Modify | `_FORMAT_META["application/json"] = ("JSON Document", (".json",))` — **same commit** as the registry entry (drift gate). |
| `apps/backend/tests/unit/test_text_parsers.py` | Modify | Delete `test_application_json_is_not_registered` (line 227) in the commit that registers the format, not before. |
| `apps/backend/tests/unit/test_json_parser.py` | Create | Behaviour + per-cap unit tests at shrunk caps (`monkeypatch.setenv`). |
| `apps/backend/tests/unit/test_json_memory_ceiling.py` | Create | D6 memory ceiling, shipped defaults, tracemalloc. |
| `apps/backend/tests/unit/test_json_time_ceiling.py` | Create | D6 wall-clock bound; imports `tracemalloc` only as an autouse guard (never traces). |
| `apps/backend/pyproject.toml` | Modify | Register a `memory` pytest marker for the two heavy modules. |
| `apps/backend/tests/support/json_attack_corpus.py` | Create (review Unit 6) | Shared corpus builders, unifying three previously-triplicated, divergently-parameterized constructors across the three test modules above. |
| `apps/backend/src/mobeats_kb/api/schemas/formats.py` | Modify (review Unit 2, RESIL-001) | `SupportedFormat.max_bytes` + `resolve_max_bytes()` — per-format effective upload cap. |
| `apps/backend/src/mobeats_kb/api/routers/sources.py` | Modify (review Unit 2, RESIL-001) | Upload endpoint rejects with 413 at the format-specific cap, before any DB/S3 write. |
| `apps/backend/tests/unit/test_text_parsers.py` | Modify (review Unit 3, RELI-001) | Added `test_parser_factory_returns_json_parser_for_application_json` + `test_list_supported_types_includes_application_json` — the tripwire's replacement. |

## Interfaces / Contracts

```python
# json_bounds.py — format-agnostic, no Settings import
def assert_input_within_bounds(raw: bytes, *, max_input_bytes: int) -> None: ...

class FlattenBudget:
    __slots__ = ("leaves", "output_bytes", "prefix_bytes",
                 "max_leaves", "max_output_bytes", "max_prefix_bytes")
    def __init__(self, *, max_leaves: int, max_output_bytes: int, max_prefix_bytes: int) -> None: ...
    def charge_prefix(self, n_bytes: int) -> None:  ...  # BEFORE building child_prefix
    def charge_leaf(self) -> None:                  ...  # BEFORE rendering the value
    def charge_output(self, line: str) -> None:     ...  # AFTER render, BEFORE append

# json_parser.py — prefix_bytes threaded so byte length is incremental, not re-encoded
def _flatten(value, prefix: str, prefix_bytes: int, depth: int,
             max_depth: int, lines: list[str], budget: FlattenBudget) -> None: ...
```

`str(key).encode()` allocates one transient copy per edge; total encode traffic
equals the input's key bytes, already bounded by `json_max_input_bytes`.

Import-linter: `json_bounds` imports only `parsers.base`; `json_parser` imports
`api.settings` (established precedent). No new layer edges — **3 kept / 0 broken**.

## Testing Strategy

| Layer | What to Test | Approach |
|---|---|---|
| Unit (cheap) | Key-path rendering, dot-indexed arrays, no-escaping collision, root `null`/`{}`/`[]` → `""`, internal `null` leaf emits, `true`/`false` literals with `bool` checked before `int`, depth-100 hard reject, `UnicodeDecodeError` → `ParseError`, `ValueError` (`b"9"*5000`) → `ParseError` | Carried over from the reference's validated behaviour; caps shrunk via `monkeypatch.setenv` (autouse `get_settings` cache clear already exists) |
| Unit (per cap) | Each of the 4 caps fires, with an error message naming its own setting; each aborts within one unit of crossing | Shrunk caps; assert message content, not just the exception type |
| Unit (corpus) | All 6 proposal shapes + D7's empty-container fanout, each with expected verdict | Programmatically constructed payloads at the **shipped** `json_max_depth` |
| Memory ceiling | No input passing the 8 MiB cap drives `parse()` peak above 300 MiB | `tracemalloc`, shipped defaults, **no timing assertion** (D6) |
| Time ceiling | D7's allocation-traffic shape terminates promptly | `perf_counter`, **no tracemalloc**, separate module (D6) |
| False positives | One giant string (cheap, legitimate) is NOT rejected | Shipped defaults |
| Mutation | Removing any one of the 4 bounds fails ≥1 test | Manual mutation checklist in tasks |
| Contract | `test_formats_contract.py` drift gate; tripwire removed in the registering commit | Existing gates, unchanged |

## Threat Matrix

N/A — no routing, shell, subprocess, VCS/PR automation, executable-file
classification, or process-integration boundary. The resource-exhaustion surface
is the entire subject of D1–D7 and is bounded there.

## Migration / Rollout

No migration. JSON never reached production; adding a `_REGISTRY` entry makes the
format appear via `/formats` with zero frontend changes (prior change's SC-10).
Rollback = revert the registry + `_FORMAT_META` entries. No retroactive re-scan
of already-ingested sources.

## Open Questions

- [ ] `json_max_output_bytes` drops from 25 MiB to 16 MiB and `json_max_leaves`
      from 1M to 500k. Both are forced by D5's ceiling, but no legitimate-corpus
      measurement backs the new values as *sufficient* — the largest real JSON
      source we have measured is far below either. If a real document is
      rejected, the fix is the 512Mi pod limit (its own change), not loosening a
      cap that the ceiling arithmetic requires.
- [ ] The 25.1x parse ceiling is derived and corroborated by three shapes, but
      measured only at 25 MiB input. D5 assumes it is linear in input size. The
      memory-ceiling test re-measures at 8 MiB and will contradict this if wrong.
