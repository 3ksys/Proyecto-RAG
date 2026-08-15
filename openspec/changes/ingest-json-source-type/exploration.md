# Exploration: `application/json` ingestion (deferred)

> This change starts from a known-bad history, not a blank page. It exists because
> `ingest-markdown-json-and-decompression-bound` shipped a `JSONParser`, shipped a
> verify-phase correction to cap its output size, and then a bounded 4R review of
> that correction **escalated** — the two new caps are structurally blind to a
> different, worse attack shape than the one they were built for. Read this file
> before writing a single line of a new parser; the failure mode below is not
> obvious from the API surface and has now bitten this repo twice.

## The exact attack case

Payload shape: an object nested **100 levels deep**, where **every level's key is a
single ~261,000-byte string**, with **one scalar leaf** at the bottom (depth 100).
Conceptually:

```json
{"<261KB key>": {"<261KB key>": {"...": {"<261KB key>": 1}}}}
```

100 levels deep, one leaf. Constructed programmatically (not hand-written) for the
actual reproduction — see `reference/json_parser.py.txt` for the parser shape this
was run against.

### Measured (orchestrator-executed, not inferred)

| Upload size | Worker memory peak | Note |
|---|---|---|
| 1.91 MiB | 102 MiB | ~53x |
| 9.54 MiB | 510 MiB | crosses `values.yaml`'s 512Mi worker limit |
| 24.89 MiB | **1331 MiB** | crosses `values-aws.yaml`'s 1Gi worker limit |

For comparison: a `text/plain` upload of 25 MiB (no structure, no amplification)
costs **52 MiB** of worker peak. The JSON attack shape at a *smaller* upload size
(24.89 MiB) costs **25x more memory** than a full-size plain-text upload, and both
`json_max_output_bytes` and `json_max_leaves` — the caps added specifically to stop
a JSON memory attack — **accept it**.

## The amplification arithmetic

`JSONParser._flatten()` builds `child_prefix = f"{prefix}.{key}"` at every recursion
level, and passes it down as an argument — so each level's full accumulated prefix
string exists as a live Python object on the call stack for the duration of that
branch's recursion.

With a key of `L` bytes repeated at every level and a nesting depth of `D`:

- The **input** (the encoded JSON) contains each key once per level: `L·D` bytes
  total, plus braces/structure overhead.
- The **sum of all live prefix strings** across the recursion, because level `k`'s
  prefix contains all `k` keys above it concatenated, is:

  `L + 2L + 3L + ... + D·L = L·(1 + 2 + ... + D) = L·D(D+1)/2`

- Amplification factor: `L·D(D+1)/2 / (L·D) = (D+1)/2`.

At the shipped default `json_max_depth = 100`, that is `(100+1)/2 = 50.5x`. This is
**multiplicative in depth**, not a fixed overhead — a future default depth increase
directly multiplies the blast radius, independent of any byte or leaf cap.

## Why the two existing caps both fail — structurally, not by a bad value

| Cap | Why it is blind to this shape |
|---|---|
| `json_max_leaves` (counts leaves) | This attack shape has **exactly one leaf**. A leaf-count cap literally cannot distinguish it from a tiny, harmless document. |
| `json_max_output_bytes` (counts flattened output bytes) | The flattened output for this shape is **one line**: `<261KB-key>.<261KB-key>....<261KB-key>: 1` — its size is bounded by input size (`~L·D`), not by the amplified prefix-accumulation cost (`~L·D²/2`). The cap is checked against the wrong quantity: it measures what comes OUT of the flattener, but the memory cost is incurred by structures that never reach the output — they live and die on the call stack, one level's prefix at a time. |

Both are **structural** failures — no choice of threshold value fixes them, because
both caps measure a quantity (leaf count, final output bytes) that is decoupled from
the actual memory-cost driver (live prefix bytes across recursion depth) for this
specific attack shape. This is the second time in this repo's history that a
JSON size cap turned out to be blind to an attack shape it wasn't designed against
(the first was the leaves-vs-bytes distinction that motivated adding
`json_max_leaves` in the first place) — treat "one more cap" as a suspect solution
class here, not a quick fix.

## The shape of a correct bound

**Charge the prefix's bytes to the budget at the moment they are constructed, not
just at leaves or at final output.** Concretely, before (or as) `_flatten` builds
`child_prefix = f"{prefix}.{key}"` at each recursion level, that operation must
consume the SAME budget that leaves and output already consume — so the cumulative
cost of `L + 2L + 3L + ... + D·L` bytes of prefix construction is itself bounded,
not just the final line's length. This turns the recursion's own memory footprint
into a budgeted resource, mirroring the discipline `archive_bounds.py` already uses
for OOXML decompression (governed, incremental, abort within one unit of crossing —
never accumulate-then-measure). A cap expressed only in terms of the flattener's
*output* (lines, bytes, leaves) can never see this, because the attacker's cost is
paid entirely on the way there, not in what comes out.

Whatever the mechanism, it must be validated against this exact attack shape (deep
nesting, large keys, few leaves) as an explicit test case — not just against the
many-tiny-leaves shape the previous correction targeted. A future implementation
should also re-measure at the SHIPPED `json_max_depth` default, not just at
convenient smaller depths, since the amplification is depth-dependent.

## Decisions already made that still hold

These were explicitly decided (not defaults or oversights) during the original
change and are not being reopened by this deferral — they describe *what* JSON
ingestion should produce, independent of *how* it is bounded:

- **Key-path flattening convention**: one `key.path: value` line per leaf. Separator
  `.`; delimiter `: `. Arrays are dot-indexed (`items.0.sku`), never
  bracket-indexed, so the chunker never sees a second delimiter grammar.
- **No escaping, collision accepted**: `{"a.b": 1}` and `{"a": {"b": 1}}` both
  render as the identical line `a.b: 1`. This is a deliberate, tested decision, not
  a bug — the output is embedding text with no reverse parser and none planned, and
  escaping would degrade the embedded text for zero retrieval gain.
- **Root handling**: a root `null`, `{}`, or `[]` (no addressable leaves) flattens
  to `""`, landing on the existing `no_text_extracted` guard — same as a genuinely
  empty document. A `null` LEAF inside a structure (e.g. `{"status": null}`) is
  different and DOES emit its line (`status: null`), because the surrounding key
  gives it context that a bare root `null` lacks.

## Residual finding: `ValueError` escapes `parse()`

Independent of the amplification defect above: CPython 3.12 limits int↔str
conversions to 4300 digits by default (`sys.set_int_max_str_digits`). A payload
containing an integer literal built from a very long digit string —
`b"9" * 5000`, for example — makes `json.loads()` raise `ValueError`, not
`json.JSONDecodeError`, when converting that literal. The shipped `JSONParser.parse()`
only catches `json.JSONDecodeError`, `UnicodeDecodeError`, and `RecursionError`; a
bare `ValueError` is not one of those, so it propagates out of `parse()` uncaught —
violating the `Parser` ABC's contract that only `ParseError` may escape `parse()`
(`base.py`). Whoever implements this change must add a `ValueError` catch (or a
narrower `json.decoder.JSONDecodeError`-compatible check) alongside the existing
exception handling, and add a test with an oversized digit-string literal to pin it.

## Reference implementation

`reference/json_parser.py.txt` in this same folder is the exact code that shipped
and was then deleted. It has a header explaining the defect and stating plainly:
**do not copy it as-is.** The key-path convention, root handling, and depth-guard
shape it implements are still correct starting points; the missing prefix-budget
accounting is not.

---

## Modelo de costo — MEDIDO por el orquestador (2026-08-14)

> Esto es lo que faltaba cuando el review escaló, y es la razón por la que la corrección
> falló: se acotaron los costos **visibles** (hojas, bytes de salida) en vez de enumerar
> **todas** las asignaciones y acotar cada una.

### Hay DOS costos sin presupuesto, no uno

| # | Costo | Amplificación | Cuándo ocurre |
|---|---|---|---|
| 1 | `json.loads` materializando el árbol | **25.1x** | **antes** de que exista presupuesto alguno |
| 2 | Construcción del prefijo del key-path al aplanar | **(D+1)/2 = 50.5x** a `depth=100` | durante el aplanado |

**El #1 es el que ningún presupuesto de aplanado puede tocar.** Cuando `_flatten` arranca,
`json.loads` ya corrió y ya pagó la memoria. Ése es el defecto de raíz del intento anterior:
`json_max_leaves` y `json_max_output_bytes` viven en el aplanado y son estructuralmente
incapaces de observar el costo del parseo.

### Medición de `json.loads` solo, input fijo de 25 MiB

| Forma | bytes/objeto | Pico | Amplificación |
|---|---|---|---|
| `[[0],[0],...]` | 4 | **628.0 MiB** | **25.1x** |
| `[{"a":1},...]` | 8 | 626.2 MiB | 25.0x |
| `[{},{},{}...]` | 3 | 625.5 MiB | 25.0x |
| `[[],[],[]...]` | 3 | 558.8 MiB | 22.4x |
| `[0,0,0,...]` | 2 | 132.5 MiB | 5.3x |

**El techo de 25x es DERIVABLE, no un valor empírico afortunado**: el contenedor JSON más
pequeño ocupa 3 bytes (`{}`, `[]`) y un `dict`/`list` de CPython cuesta ~64-80 bytes, así que
el cociente máximo es ~75/3 ≈ 25. Por eso tres formas estructuralmente distintas convergen
al mismo número. Un cap derivado de este techo es defendible; uno elegido por intuición no.

**Con el cap de upload actual de 25 MiB, el peor caso de parseo es 628 MiB** — por encima del
límite de 512Mi del worker (`charts/mobeats-kb/values.yaml`) **por sí solo**, sin contar el
baseline (~100 MiB con el tokenizer bge-m3 cargado) ni el aplanado posterior.

### Qué cap de input hace seguro al parseo

Presupuesto disponible ≈ 512 MiB (límite) − ~100 MiB (baseline) ≈ 400 MiB, y de ahí hay que
reservar para el aplanado y el texto resultante:

| Si `json.loads` puede usar | Cap de input necesario |
|---|---|
| 400 MiB | 15.9 MiB |
| 300 MiB | 11.9 MiB |
| 200 MiB | 8.0 MiB |
| 150 MiB | 6.0 MiB |

### El bound correcto tiene TRES partes, y una es pre-parseo

1. **Pre-parseo** — acotar el costo del parseo ANTES de llamar `json.loads`. Es la parte que
   faltaba por completo.
2. **Durante el aplanado** — cobrar los bytes del prefijo **al construirlos** (cierra el
   hallazgo del escalate).
3. **Durante el aplanado** — cap de hojas y de bytes de salida (lo que ya existía; no es
   inútil, acota el camino de salida, simplemente no era suficiente).

### Lección transferible

**Enumerá todas las asignaciones, después acotá cada una.** Un cap sobre una cantidad
observable no acota la memoria si el costo dominante vive en otra cantidad. En este caso el
costo dominante vivía en una fase anterior a donde estaba puesto el presupuesto.
