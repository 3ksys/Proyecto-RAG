# Design: Ingest Markdown + JSON, and bound archive decompression

> Closes the four numbers left open by `proposal.md`. Decisions D1-D5 there are
> settled and not reopened. Paths verified against `dev`; root package is
> `mobeats_kb` (not `src/` — the proposal's shorthand).

> **Scope update (2026-08-14)**: JSON ingestion was descoped after a bounded
> review escalate (see `proposal.md`'s "Scope update" note and
> `reviews/verify.md`). Decision 2 (JSON depth), Decision 3 (key-paths), and
> Decision 5 (JSON size caps) below are marked **MOVED to
> `openspec/changes/ingest-json-source-type/`** — kept here, not deleted,
> because Decision 5 in particular records a lesson (its own justification
> turned out to be false) that must not be lost.

## Technical Approach

One seam, three additions. `parser_factory.py`'s module-level `_REGISTRY` dict gains
two keys; `formats.py`'s `_FORMAT_META` dict gains the matching metadata (drift gate).
Cited by symbol, not line number, since both dicts move as the registry grows — see
`RISK-002-CAP`'s own mis-citation lesson (previously fixed 4 times in this repo for the
same reason). A new format-agnostic helper `infrastructure/parsers/archive_bounds.py`
performs a **governed read** of the raw zip before `docx.Document(...)`. A new
`infrastructure/parsers/json_parser.py` flattens by key-path with a depth counter.

## Decision 1 — Cap: flat cumulative bytes, 100 MiB, in `Settings`

**Ratio caps are dilutable; flat byte caps are not.** Arithmetic, not opinion: 24 MiB
of incompressible padding (ratio 1.0) plus a 1 MiB bomb inflating to 1 GiB yields a
25 MiB upload, ~1.02 GiB expanded, **overall ratio ~41x** — under any sane ratio cap,
while still delivering the gigabyte. The attacker chooses the denominator. Flat bytes
bound the resource we actually care about (worker RSS). Repo precedent agrees:
`upload_max_bytes` and `_MAX_NAME_LENGTH` are flat. Rejected: ratio-only; and
`min(flat, k x compressed)` — the flat term dominates at every input size under the
25 MiB upload cap, so the second knob buys nothing.

**Measurement evidence — MEDIDA el 2026-08-14 por el orquestador.**

La fila que este ejecutor no pudo producir (no tenía herramienta de ejecución, y los
`.docx` son binarios) se midió después con una lectura gobernada real —`.open(entry)`
+ chunks de 64 KiB sumando bytes producidos, o sea el mismo mecanismo que propone este
design— sobre los fixtures del repo y sobre perfiles generados con `python-docx`:

| Profile | Compressed | Expanded | Ratio | Members | Source |
|---|---|---|---|---|---|
| Synthetic all-zero bomb | 49.9 KiB | 50 MiB | **1026x** | 1 | medido, `exploration.md:82` |
| `tests/fixtures/sample.docx` | 36.0 KiB | 807.6 KiB | 22.4x | 17 | **medido** |
| `tests/fixtures/sample_empty.docx` | 35.7 KiB | 806.8 KiB | 22.6x | 17 | **medido** |
| Texto largo (3000 párrafos) | 52.0 KiB | 2411.2 KiB | **46.4x** | 17 | **medido** |
| Con imagen (ruido 900×900) | 2413.9 KiB | 3184.8 KiB | 1.3x | 18 | **medido** |

**Peor ratio legítimo observado: 46.4x. Mayor expansión absoluta: 3.11 MiB.**

**La medición no solo confirma el rechazo del cap por ratio — lo vuelve demostrable.**
El argumento original era aritmético: el atacante elige el denominador, así que 24 MiB
de relleno incompresible (ratio 1.0) más 1 MiB de bomba que infla a 1 GiB dan un upload
de 25 MiB con **ratio global ~42x**. Ahora sabemos que un DOCX **legítimo** cargado de
texto llega a **46.4x**. Los rangos **se superponen**: cualquier umbral de ratio que
acepte el documento legítimo (>46x) deja pasar el gigabyte. No es que el cap por ratio
sea peor — es que **no existe un valor que funcione**. Bytes planos acumulados es la
única familia de cap que separa los dos casos.

El default **`104_857_600` (100 MiB = 4x `upload_max_bytes`)** queda con **32x de
headroom** sobre la peor expansión legítima observada (3.11 MiB), muy por encima del
≥4x que exigía MG-1. Los perfiles medidos usan 17-18 miembros, así que
`ooxml_max_members = 1024` es holgado por ~57x.

Nota sobre el modelo de memoria del peor caso — **medido 2026-08-14 por el orquestador**,
reemplaza la estimación derivada anterior (~425 MiB): un DOCX cuyo `document.xml` expande
a 90.8 MiB (o sea que PASA el cap de 100 MiB) tiene un **pico real medido de 316 MiB**
para un perfil denso de texto, no los ~425 MiB que modelaba la suma ingenua 25 MiB
(BytesIO) + 100 MiB (partes) + ~300 MiB (árbol lxml, ~3x los bytes XML) — esa suma
sobreestima porque no todo coexiste en el pico al mismo tiempo. El cap quedó validado en
las dos direcciones: **hacia abajo**, 32x de headroom sobre la peor expansión legítima
observada (§ tabla arriba); y **hacia arriba**, 316 MiB + el baseline del propio worker
(~100+ MiB) ≈ 420 MiB sobre un límite de pod de 512Mi (`charts/mobeats-kb/values.yaml`) —
**margen ajustado, no holgado**. Subir `ooxml_max_decompressed_bytes` por encima del
default requiere revisar `worker.resources.limits.memory` en el chart antes de cambiar
el número acá; no es un cambio de una sola línea. MG-1 mantiene honesto el lado de abajo
(headroom sobre expansión legítima) si el corpus cambia; el margen contra el límite del
pod es responsabilidad de quien mueva el cap, no de un test automatizado.

**In `Settings`, not a constant.** Decisive reason is testability, not ops:
`tests/conftest.py`'s `_set_anthropic_api_key_for_tests` autouse fixture already clears
the `get_settings` lru_cache before and after every test, so
`monkeypatch.setenv("OOXML_MAX_DECOMPRESSED_BYTES", "4096")`
shrinks the cap with zero fixture plumbing — otherwise SC-5/SC-7 need 100 MiB fixtures.
`infrastructure` importing `api.settings` is established here
(`workers/ingest.py:100`, `persistence/postgres/session.py:32`). The **helper stays
settings-free**; `DOCXParser` reads settings and passes values in — that is what keeps
it reusable by XLSX/PPTX.

Also `ooxml_max_members: int = 1024`: a cumulative byte cap does not stop 10M zero-byte
entries, each of which allocates a decompressor. Real DOCX packages hold ~10-20 parts,
plus one per embedded medium.

`ZipInfo.file_size` remains rejected on the record (proposal D3): header field,
attacker-controlled, and `ZipExtFile.read()` inflates the full DEFLATE stream before
CRC validation. **SC-6 is what makes that executable.** The bound is single-level —
python-docx never recurses into nested zips, so neither do we.

**Cost**: double inflation per legitimate DOCX. zlib runs in C at ~200-400 MB/s, so a
25 MiB-expanded document costs ~60-125 ms extra, in an async worker off the request
path. Estimate, not a measurement — MG-1 records the real figure.

## Decision 2 — JSON depth: 100, hard reject — **MOVED to `ingest-json-source-type`**

> This decision shipped, then was descoped along with the rest of JSON
> ingestion (see the scope-update note at the top of this file). It is a
> starting point for the deferred change, not a currently-shipped bound.

`ParseError`, never truncation: a truncated document is silently partial knowledge, and
retrieval then returns confident incomplete answers. A visible `parse_failed`
(`ingest_document.py:249-269`) is repairable by the uploader. Consistent with malformed
JSON. 100 is above any real document (OpenAPI, lockfiles, CI configs sit under 15) and
far under CPython's 1000-frame recursion limit, so **our explicit `ParseError` fires
before any `RecursionError`** — the entire point of the guard. Depth is checked on
entry, before descending. Caveat recorded: for absurd input `json.loads` may raise
`RecursionError` first; that path is already caught and classified `parse_failed`.

## Decision 3 — Key-paths: `.`, `: `, dot-indexed arrays, no escaping — **MOVED to `ingest-json-source-type`**

> This decision shipped, then was descoped along with the rest of JSON
> ingestion (see the scope-update note at the top of this file). The
> key-path convention itself is still considered correct and is carried
> forward unchanged into the deferred change — what descoped is the
> vulnerable implementation, not this convention.

`items.0.sku: ABC`. Dot-indexing over `items[0]` avoids a second delimiter grammar the
chunker does not understand. **Ambiguity accepted explicitly**: `{"a.b": 1}` and
`{"a":{"b":1}}` both render `a.b: 1`. Not escaped, because the output is embedding text
with no reverse parser and none planned; backslash-escaping degrades the embedded text
and drags in a second rule (escaping the escape) for zero retrieval gain. This is a
**pinned behaviour with a test**, not an oversight; an escaping mode is a later,
additive change if structured retrieval ever appears.

Roots and leaves: one line per leaf, always. Root object → normal. Root array → `0: a`.
Root scalar → the bare value. Un leaf `null` DENTRO de una estructura emite `null`
(`status: null`) porque ahí la clave aporta el contexto que lo hace informativo.

**Raíz `null` → `""` → `no_text_extracted` → `failed`**, igual que `{}` y `[]`.

> **Resuelto por el orquestador (2026-08-14).** El design original emitía la línea
> `null` para una raíz `null`, y marcó la desviación respecto del proposal pidiendo que
> se fijara en un lado o el otro. Se resuelve a favor del proposal.
>
> El argumento de consistencia interna ("SC-2 dice *cada* leaf") es real pero no aplica
> acá: un leaf `null` dentro de un objeto viene con su clave, y `status: null` es
> información. Una raíz `null` pelada no tiene clave — emitir la línea `null` mete en el
> índice vectorial un chunk cuyo único contenido es la palabra "null", que ninguna
> consulta debería matchear jamás. Es basura indexada.
>
> `no_text_extracted` es además la respuesta honesta: un documento cuyo contenido entero
> es `null` **no tiene texto**. El usuario ve un motivo claro en vez de una ingesta
> "exitosa" que no le sirve para nada.
>
> El spec ya es compatible: su escenario solo afirma que no levanta excepción y declara
> la representación exacta como detalle de implementación, así que no necesita cambio.

## Decision 4 — Helper location: `infrastructure/parsers/`

| Option | Verdict |
|---|---|
| `infrastructure/parsers/archive_bounds.py` | **Chosen.** Sits beside `docx_parser.py`, its only consumers are parsers, XLSX/PPTX inherit it by import |
| `application/services/upload_policy.py` | Rejected. import-linter permits it (`zipfile` is stdlib), but it puts OOXML container decompression into a layer the repo's own contract calls *pure*; `assert_within_limit` counts bytes, it does not inflate them |

## Decision 5 — Caps de tamaño del JSON: hojas + bytes de salida, acumulativos — **MOVIDA a `ingest-json-source-type`, y su justificación resultó FALSA**

> **Descope (2026-08-14).** Esta decisión se implementó y luego se revirtió junto con el
> resto de la ingesta JSON, tras un review 4R acotado sobre la corrección que la
> introdujo, que terminó en **escalate** (ver la nota de scope al principio de este
> archivo y `reviews/verify.md`). Se deja el contenido completo abajo, sin editar, porque
> contiene la lección más valiosa de todo este cambio: **la premisa de la línea 176-178
> de más abajo — "un JSON no puede producir más texto que el upload de texto plano más
> grande que ya aceptamos" — es FALSA.** Esa premisa confunde *bytes de salida* con
> *costo de memoria*. Un JSON con un único leaf y prefijos de clave gigantes produce una
> salida ≤ al input (la premisa se cumple al pie de la letra) mientras el pico de memoria
> del proceso la excede en más de 50x, porque cada prefijo vivo queda materializado en el
> stack de recursión, no en la salida final. Medido: la misma familia de upload que con
> `text/plain` cuesta 52 MiB de pico costó **1331 MiB** con esta forma de JSON. Un cap
> sobre bytes de salida nunca puede ver ese costo porque, por construcción, ese costo no
> está en la salida.

> **Agregada despues del review 4R** (2026-08-14). No estaba en el design original, y esa
> ausencia fue el defecto CRITICO del cambio: **tres lentes independientes** (R1, R3, R4) lo
> encontraron por separado. El design razonó explícitamente sobre memoria del worker para
> acotar OOXML (Decision 1) y no aplicó la misma disciplina al segundo parser que entró en el
> mismo diff. Queda escrito acá para que la asimetría no se repita con XLSX/PPTX.

**Medición que lo motiva** (orquestador, ejecutada, no inferida): un upload de 25.0 MiB con
forma `[0,0,0,...]` produce 13.107.201 hojas y 139.4 MiB de texto, con un **pico de 994 MiB**
— sobre el límite de 512Mi del worker (`charts/mobeats-kb/values.yaml`) y pegado al de 1Gi de
`values-aws.yaml`. El resultado no era `parse_failed` sino **OOMKill**, y en OOMKill
`_mark_failed` nunca corre: la fuente queda no-terminal con `failure_code = null`, el frontend
no muestra nada, y con `max_jobs = 1` el reintento demora la cola de otros tenants.

El guard de profundidad (Decision 2) no ayudaba: el payload es profundidad 2.

**Dos caps, porque uno solo no alcanza.**

| Setting | Default | Qué forma ataca |
|---|---|---|
| `json_max_output_bytes` | `26_214_400` (= `upload_max_bytes`) | salida grande en general |
| `json_max_leaves` | `1_000_000` | **muchas hojas diminutas** |

El de bytes solo NO acota la memoria cuando las hojas son diminutas: 13.1M hojas de ~10 bytes
son 131 MB de texto pero ~840 MB de objetos `str`, porque el overhead por objeto (~64 B) domina
sobre el contenido. El cap de hojas es el que ataca esa forma; el de bytes cubre el caso general.

Valor de `json_max_output_bytes` elegido por principio, no por intuición: **un JSON no puede
producir más texto que el upload de texto plano más grande que ya aceptamos**, así que JSON
queda no peor que el camino de `text/plain`, que existe desde B3.

**Se chequean DURANTE el aplanado, abortando al cruzarse — no al final.** Acumular todo y medir
después ya pagó la memoria: es el mismo error que confiar en `ZipInfo.file_size` en el bound de
OOXML. Espeja la disciplina de `assert_decompression_within_bounds`.

**Resultado medido con el fix puesto**: el mismo ataque pasa de **994 MiB a 163 MiB** y se
rechaza con `ParseError`. Los 163 MiB restantes son el costo de `json.loads` sobre 25 MiB densos,
que ocurre antes de que el budget del aplanado pueda intervenir y está acotado por
`upload_max_bytes`. Costo de CPU del peor caso: ~2.65s, en un worker asíncrono fuera del camino
del request.

## Data Flow

    raw bytes ──→ assert_decompression_within_bounds()   [1st inflate, chunked, discarded]
                        │ over cap / member count / BadZipFile
                        └─→ ParseError ─→ ingest_document :249 ─→ status=failed (parse_failed)
                  ──→ docx.Document(BytesIO)             [2nd inflate, bounded by the 1st]
                  ──→ sanitize_text() :279 ──→ ChunkingService

## Interfaces

```python
# infrastructure/parsers/archive_bounds.py — no DOCX knowledge, no Settings import
def assert_decompression_within_bounds(
    raw: bytes, *, max_total_bytes: int, max_members: int, chunk_size: int = 65_536
) -> None:
    """Sum bytes ACTUALLY produced by .open(entry) reads; abort on crossing.
    Raises ParseError on cap, member count, or BadZipFile."""
```

Called first in `DOCXParser.parse`, **outside** its existing `try`/`except Exception`
block (the one that wraps `docx.Document(...)`), so the bound's diagnostic reaches the
operator verbatim instead of being relabelled "Invalid or corrupt DOCX". Existing tests
stay green: `test_docx_parser_raises_parse_error_for_invalid_bytes` (in
`test_text_parsers.py`) asserts the exception type only, no message match.

## File Changes

| File | Action | Description |
|---|---|---|
| `infrastructure/parsers/archive_bounds.py` | Create | Governed-read bound, format-agnostic |
| `infrastructure/parsers/json_parser.py` | Create | Key-path flattening + depth counter |
| `infrastructure/parsers/docx_parser.py` | Modify | Guard call before `docx.Document` |
| `infrastructure/parsers/parser_factory.py` | Modify | 2 `_REGISTRY` entries (`text/markdown` → existing `TXTParser()` instance) |
| `api/schemas/formats.py` | Modify | 2 `_FORMAT_META` entries |
| `api/settings.py` | Modify | `ooxml_max_decompressed_bytes=104_857_600`, `ooxml_max_members=1024`, `json_max_depth=100` |
| `tests/unit/test_text_parsers.py`, `test_formats_contract.py` | Modify | New cases |
| `tests/fixtures/` | Create | Crafted bomb, forged-`file_size`, N-member zips; `.md` / `.json` samples |
| `docs/architecture/estado-actual.md` (fila `RISK-002-CAP` en §9 · Bloqueantes) | Modify | Close `RISK-002-CAP` |

## Testing Strategy

| Layer | What | Approach |
|---|---|---|
| Unit | Bound: cumulative-over-cap, forged `file_size`, N-member, member count, byte-consumption ≤ cap + one chunk | Crafted fixtures + instrumented reader (SC-5/6/7) |
| Unit | JSON: nested, arrays, mixed, unicode, `{}`/`[]`/root scalar/root `null`, `a.b` ambiguity pinned, depth 101 → `ParseError` | Table-driven exact-output (SC-2/4) |
| Unit | Registry/factory identity for `text/markdown`; drift gate | Existing suites (SC-1/8/9) |
| Integration | Full ingest of `.md` and `.json`; `parse_failed` classification | Existing ingest harness (SC-3/4) |
| Bench | **MG-1** (see below) | pytest, asserts headroom |

**MG-1 (blocking gate, replaces the missing table)**: a test that generates DOCX
profiles (long text; image-heavy; many styles) plus the two repo fixtures, measures
compressed vs cumulative expanded bytes, prints the table, and asserts the largest
legitimate expansion leaves **≥ 4x headroom** under `ooxml_max_decompressed_bytes`. If
it fails, the default moves and the table in this file is amended. This keeps the number
true as the corpus changes, which a one-off doc table would not.

## Threat Matrix

N/A — no routing, shell, subprocess, VCS/PR automation, executable-file classification,
or process-integration boundary. The archive-decompression threat is the change's own
subject and is covered by SC-5/6/7 above.

## Migration / Rollout

No migration. No dependency (`json`, `zipfile` stdlib). Three new env-configurable
settings, all with safe defaults. Revert reopens `RISK-002-CAP` (proposal rollback).

## Open Questions

- [x] MG-1 ran (2026-08-14, `tests/unit/test_ooxml_expansion_headroom.py`) and the
      measurement table in Decision 1 is now real: worst observed legitimate expansion
      46.4x / 3.11 MiB, 32x headroom under the 100 MiB cap. 100 MiB is a **measured**
      default, not derived — closed.
- [ ] `RecursionError` from `json.loads` before our depth check is CPython-version
      dependent; both paths classify `parse_failed`, so it is recorded, not blocking.
