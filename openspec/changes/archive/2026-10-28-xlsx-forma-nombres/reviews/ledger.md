# Review ledger — xlsx-forma-nombres

Ordinary bounded review of the change at `4c0bbee5` (branch `feat/ingesta-pptx`), one lens.
Findings froze after the initial sweep; one correction transaction fixed RISK-001.

| id | lens | location | severity | evidence_class | status |
|---|---|---|---|---|---|
| RISK-001 | risk | `apps/backend/src/mobeats_kb/infrastructure/parsers/xml_shape_guard.py` (`XmlShapeGuard.__init__`, `feed`) | CRITICAL | deterministic | verified (fixed in `cb99f1d7`) |
| RISK-002 | risk | `apps/backend/src/mobeats_kb/infrastructure/parsers/xml_shape_guard.py` (every `ParseError` message) | WARNING | deterministic | info |
| RISK-003 | risk | XLSX whole-member lxml DOM (`styles.xml`, `workbook.xml`, rels, manifest) | SUGGESTION | inferential | info |

## RISK-001 — quadratic guard cost on one large comment or PI

**Claim.** The guard called `SetReparseDeferralEnabled(False)` and fed expat in 16 KiB slices. A
comment or processing instruction is one expat token, so every slice re-tokenized the whole open
token from its start. The cost was quadratic in the token's size. XLSX parts are bounded only by the
176 MiB total decompression cap, which puts one upload at about 50 min of CPU. PPTX had the same flaw,
bounded by its 16 MiB part cap. Before this change XLSX parts reached only openpyxl's defusedxml
`iterparse`, which leaves deferral at its default, so the guard introduced the regression.

**Corroboration.** Deterministic measurement with the real `XmlShapeGuard` (expat 2.7.1, Python
3.12.10, 64 KiB feeds). Going from 2 MiB to 8 MiB cost 14x to 20x, against 4x for linear work.

**Design correction during the fix.** The first proposed fix, leaving expat's default deferral on
everywhere, was refuted before it was implemented. Deferral makes expat skip a whole `Parse` call
until its buffer holds twice the previous partial token. After a large comment, the start tags that
follow therefore go unparsed while `GuardedPartStream._admit` and PPTX `_GovernedPartStream.read`
release the chunk to the real parser. Measured with deferral forced on, as bytes released past the
over-cap name before the rejection:

| Case | Deferral off | Deferral on |
|---|---|---|
| 1 MiB comment, then an over-cap name | 0 | 983,030 |
| 4 MiB comment, then an over-cap name | 0 | 1,048,883 (the rest of the document) |
| 1 MiB comment, then 5,000 distinct names | 0 | 7,236 (every byte after the 4,097th name) |

In the last case the stream released the whole document; the guard rejected it only at end of part,
in `close()`.

**Fix (`cb99f1d7`).** `MarkupScanner.feed` now returns whether the chunk lay wholly inside ONE
comment, CDATA section or PI that began before it. `XmlShapeGuard.feed` scans each 16 KiB slice just
before expat parses it. Expat may defer only a slice the scanner reports that way, since such a slice
adds no name. The slice that closes the comment always parses with deferral off, so a name after the
comment is checked before its chunk is released.

**Evidence.**

- Before and after, the guard alone over 64 KiB feeds (`xlsx-shape-risk001-exp.py`, same machine,
  same session):

  | Token | 1 MiB | 2 MiB | 4 MiB | 8 MiB |
  |---|---|---|---|---|
  | Comment, before | 0.02 s | 0.08 s | 0.29 s | 1.16 s |
  | Comment, after | 0.00 s | 0.01 s | 0.02 s | 0.04 s |
  | PI, before | 0.01 s | 0.06 s | 0.20 s | 0.84 s |
  | PI, after | 0.01 s | 0.01 s | 0.02 s | 0.03 s |

  Absolute times vary with machine load: the review run measured 2.80 s and 6.94 s at 8 MiB.

- **RED → GREEN.** `test_guard_cost_is_linear_in_the_size_of_one_comment_or_pi[comment|pi]` failed
  at `4c0bbee5` with 16.6x and 20.5x, against a bound of 8. Both pass after the fix.
  `test_no_byte_past_an_over_cap_name_after_a_long_comment_reaches_the_real_parser` has 8 cases:
  comment, PI, CDATA and comment followed by a new long comment, each through the XLSX and the PPTX
  stream. It passed at `4c0bbee5` and still passes. It exists to reject global deferral.
- **Mutations.** Each used a fresh `cp` backup and a single-match edit, ran pytest, then restored
  with `cp` and verified the sha256.
  - (a) Force deferral on globally: rc=1, 6 leak cases fail.
  - (b) Force deferral off globally: rc=1, both linearity cases fail.
  - (c) The scanner reports "inside" whenever a chunk ends inside such markup, even after a
    transition (`return i == 0` → `return True`): rc=1, both comment-then-new-comment cases fail.
- **Performance.** The dense fixture (220k rows × 12, `XLSXParser.parse`) took 26.2 s before the
  guard, 31.9 / 34.6 s at `4c0bbee5`, and 31.8 / 31.7 s with the fix. On the 85 MB, 11M-tag sheet:
  - scanner over 64 KiB chunks against 16 KiB slices: 0.96 vs 1.12 s, and 1.10 vs 1.08 s in a second
    run;
  - whole guard: 3.76 s at `4c0bbee5`, 3.80 s with the fix.

  The per-slice scanner adds no cost above the noise.
- **Gates.** The focused set (`test_xml_shape_guard.py`, `test_xlsx_parser.py`,
  `test_xlsx_bounds.py`, `test_pptx_parser.py`) passed 197. `ruff check`, `ruff format --check`,
  `mypy src` and `lint-imports` are clean. The memory-ceiling files are deferred to the gates phase.

## RISK-002 — untruncated part name in guard messages

Every guard `ParseError` interpolates `{part_name!r}` untruncated. That is inconsistent with
`xlsx_bounds._truncate_for_message`, which bounds every attacker-controlled string before a message,
log line or persisted error field. The part name comes from the uploaded zip. Non-blocking and not
corrected in this change; tracked as S-09 in `docs/planning/pendientes.md`.

## RISK-003 — whole-member lxml DOM without element or attribute caps

The S-08 class. The lxml DOM built for `styles.xml`, `workbook.xml`, the relationships and the
manifest has no element or attribute cap of its own. Out of scope for a name-shape change; tracked as
S-08 in `docs/planning/pendientes.md`.

## Scoped fix-delta validation

One detached, read-only scoped validator over the frozen ledger and the fix delta `cb99f1d7`.

- **Verdict: `approve`.** No `SCOPED-*` findings were appended.
- **RISK-001: `verified`.** The fix-touched lines resolve the finding.
- Two earlier validator runs stalled with no output. They produced no result and do not count.

**Terminal state: `approved`** (mirror only; no native content-bound receipt exists).
