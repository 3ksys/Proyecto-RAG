# Proposal: Ingest `application/json` (deferred from ingest-markdown-json-and-decompression-bound)

> Read `exploration.md` in this same folder before starting. It contains the exact
> attack case, the measured amplification table, the arithmetic, and the required
> bound shape. This proposal does not repeat that detail — it states scope and status.

## Status

**Implemented** (2026-08-14: all 7 phases / 34 tasks, `tasks.md`), then corrected
by a bounded 4R review's Units 1-5 (2026-08-15: input-cap re-derivation for
RISK-001, per-format upload caps, a registry contract test, output-cap coverage
at shipped defaults, and several WARNING-tier fixes — see the review's own
record for the full ledger). `application/json` is registered in
`parser_factory.py`'s `_REGISTRY` and served via `/formats`. This proposal's
original text (below) is kept for its reasoning and evidence; it originally
existed to preserve why `application/json` was descoped from
`ingest-markdown-json-and-decompression-bound` on 2026-08-14, so this
implementation would not have to rediscover that history.

## Why this exists

`ingest-markdown-json-and-decompression-bound` shipped a `JSONParser` (key-path
flattening), then a verify-phase correction added `Settings.json_max_output_bytes`
and `Settings.json_max_leaves` to close a measured OOM (25 MiB upload of
many-tiny-leaves → 994 MiB worker peak). A bounded 4R review of that correction
**escalated**: both new caps are structurally blind to a worse attack shape — deep
nesting with large keys and a single leaf, where the flattener's own recursive
prefix-construction (`child_prefix = f"{prefix}.{key}"`) amplifies the input by
`(D+1)/2` before either cap can see it. Measured: 24.89 MiB in, 1331 MiB peak,
**accepted** by both caps. See `exploration.md` for the full derivation.

Given this was the second time a JSON size cap turned out to be blind to an
unanticipated attack shape, the orchestrator chose to descope rather than ship a
third patch under time pressure. JSON never reached production — no rollback, no
migration, no user-facing change from removing it.

## Scope (as implemented)

### In Scope (carried forward, still valid)

- `application/json` parser producing key-path flattening: `key.path: value`, one
  line per leaf, arrays dot-indexed, no escaping (see exploration.md's "Decisions
  already made that still hold").
- A depth guard consistent with `json_max_depth`'s original intent (hard reject,
  not truncation).
- **A size/memory bound that charges recursion-time prefix construction to the
  budget as it happens** — not a leaf-count or final-output-byte cap alone. This is
  the actual new work this change must do; everything else already exists in
  `reference/json_parser.py.txt` as a starting point (with its defect fixed).
- `ValueError` handling in `parse()` for the CPython int-string-digit-limit edge
  case documented in exploration.md, wrapped into `ParseError`.
- `_REGISTRY` / `_FORMAT_META` entries for `application/json`, added together (the
  `test_formats_contract.py` drift gate requires it).
- A new test asserting the exact measured attack shape (deep nesting, large keys,
  few leaves) is rejected — not just the many-tiny-leaves shape the previous
  correction targeted.

### Out of Scope

- Everything `ingest-markdown-json-and-decompression-bound` already scoped out:
  XLSX/PPTX ingestion, image OCR, a Markdown stripper, JSON schema
  inference/type-coercion/`$ref` resolution, retroactive re-scan of already-ingested
  sources, frontend changes (the `/formats`-driven derivation already handles a new
  registry entry with zero source changes, per the prior change's SC-10).
- Reopening the key-path convention, no-escaping decision, or root-null-handling
  decision — those are carried forward as-is (see exploration.md).

## Before implementing

1. Re-read `exploration.md`'s measured table and confirm the new bound rejects the
   exact attack shape at the depths and key sizes recorded there, not just at a
   convenient smaller scale.
2. Do not reuse `reference/json_parser.py.txt` verbatim — its header states why.
3. Get the new bound's design reviewed BEFORE a verify pass, given this shape's
   history of passing a first review and failing a second, deeper one.

## Dependencies

None new. Builds on `text/plain`/`text/markdown` already being registered and on
`archive_bounds.py`'s governed-read discipline as the pattern to mirror (incremental
accounting, abort within one unit of crossing — never accumulate-then-measure).

## Rollback Plan

Implemented — matches design.md's Migration/Rollout section: revert the
`_REGISTRY["application/json"]` entry (`parser_factory.py`) and the matching
`_FORMAT_META["application/json"]` entry (`api/schemas/formats.py`) in the
SAME commit, delete `infrastructure/parsers/json_bounds.py` and
`json_parser.py`, restore `test_text_parsers.py`'s
`test_application_json_is_not_registered` tripwire (or the review Unit 3
registry-contract tests that replaced it), and revert the 5 JSON-prefixed
`Settings` fields. No migration, no retroactive re-scan of already-ingested
sources — `application/json` never reached production before this change.

---

# Plan acordado (2026-08-14)

> El modelo de costo está medido y persistido en `exploration.md`. **Este plan sale de esa
> medición, no de intuición** — que es precisamente lo que faltó en el intento anterior.

## El bound tiene TRES partes

### 1. Pre-parseo — `json_max_input_bytes = 8_388_608` (8 MiB)

La parte que **faltaba entera** en el intento anterior. `json.loads` materializa el árbol
antes de que exista presupuesto alguno, así que ningún cap del aplanado puede acotarlo.

**Derivación del número, no elección:**

| Cap de input | Pico de parseo (peor forma, 25.1x) | + baseline (~100 MiB) | vs 512Mi |
|---|---|---|---|
| 4 MiB | 100 MiB | 200 MiB | 39% |
| 6 MiB | 151 MiB | 251 MiB | 49% |
| **8 MiB** | **200 MiB** | **300 MiB** | **59%** ← elegido |
| 12 MiB | 302 MiB | 402 MiB | 78% |
| 16 MiB | 401 MiB | 501 MiB | 98% |
| 25 MiB | 628 MiB | 728 MiB | **142%** |

8 MiB deja ~200 MiB bajo el límite de 512Mi para el aplanado, que **se suma** al parseo
porque el árbol parseado sigue vivo mientras se aplana.

**Descartado y por qué**: el pre-scan de contenedores. Se validó y falla — `["ab","ab",...]`
tiene UN contenedor y cuesta 282 MiB, así que el estimador diría 0 MiB. La variante de contar
elementos (contenedores + comas) subestima 2x en `[{"a":1},...]` y sobreestima 5x en
`[0,0,0,...]`: falla en las dos direcciones, y la peligrosa es la subestimación. La relación
entre conteo de tokens y cantidad de objetos depende de la estructura de formas que un conteo
lineal no captura.

**También descartado (por ahora)**: subir `worker.resources.limits.memory`. El límite de 512Mi
es real y quizá deba subir, pero afecta a TODOS los formatos y merece su propio cambio con
datos de PDF/DOCX/MD, no colgarse de éste. Si sube, el cap de JSON puede subir con él.

### 2. Aplanado — cobrar los bytes del prefijo AL CONSTRUIRLOS

Cierra el hallazgo del escalate. `child_prefix = f"{prefix}.{key}"` se construía fuera de todo
presupuesto y cada nivel quedaba vivo en el stack: amplificación `(D+1)/2` = 50.5x a
profundidad 100. El presupuesto debe cobrar `len(child_prefix)` en cada construcción.

### 3. Aplanado — cap de hojas y de bytes de salida

Se conservan del intento anterior. **No eran inútiles** — acotan el camino de salida; el error
fue creer que eran suficientes.

## Qué se reusa de la referencia y qué se reescribe

`reference/json_parser.py.txt` pasó un review 4R completo. Lo que quedó **validado y se reusa**:

- Renderizado de key-paths `a.b.c: valor`, arrays dot-indexados, sin escapado (colisión fijada).
- Manejo de raíces: `null`/`{}`/`[]` → `""` → `no_text_extracted`; leaf `null` interno sí emite.
- Renderizado de booleanos como literales JSON (`true`/`false`, nunca el repr de Python), con
  el chequeo de `bool` ANTES de cualquier rama numérica (en Python `bool` es subclase de `int`).
- Guard de profundidad 100, rechazo duro, chequeado al entrar antes de descender.
- Wrap de `UnicodeDecodeError` → `ParseError`.

Lo que se **reescribe**: el presupuesto (para que cobre prefijos) y el pre-parseo (nuevo).
Lo que se **agrega**: wrap de `ValueError` → `ParseError` (hallazgo residual: CPython 3.12
limita int↔str a 4300 dígitos, así que `b"9"*5000` levanta `ValueError`).

## El corpus de ataque es parte del entregable, no un extra

Cada forma medida se convierte en un caso de test con su costo esperado. **Esto es lo que
habría atrapado el defecto anterior**: no había ni un test con un documento ancho, ni con
claves largas, ni con muchos objetos chicos.

| Forma | Por qué está en el corpus |
|---|---|
| `[[0],[0],...]` | peor amplificación de parseo medida (25.1x) |
| `[{"a":1},...]` | 3 allocations por objeto; el que subestimaba el estimador de elementos |
| `["ab","ab",...]` | UN contenedor, 282 MiB — el que rompió el pre-scan |
| `[0,0,0,...]` | muchas hojas diminutas; el ataque del primer intento |
| claves de 261 KB × profundidad 100 | el ataque del prefijo; UNA hoja |
| un string gigante | caso barato que NO debe rechazarse (guard de falsos positivos) |

## Verificación exigida antes de declararlo hecho

1. Cada forma del corpus, con su pico medido y su veredicto esperado.
2. **Un test que afirme el techo**: ninguna entrada que pase el cap de input puede llevar el
   pico por encima de un presupuesto declarado. Es el test que faltaba.
3. Mutación sobre cada una de las tres partes del bound: quitando cualquiera, algún test falla.
4. El caso barato (string gigante) NO se rechaza — sin falsos positivos.
5. Que el tripwire `test_application_json_is_not_registered` se elimine en el mismo commit que
   registra el formato, y no antes.
