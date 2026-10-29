# Verify report — `xlsx-forma-nombres`

```yaml
schema: gentle-ai.verify-result/v1
verdict: pass_with_warnings
blockers: 0
critical_findings: 0
warnings: 1
suggestions: 0
requirements: 3/3
scenarios: 24/24
test_command: full backend suite in chunks (outside unit; unit without the memory-ceiling files; memory-ceiling files) --no-cov; full frontend suite (vitest with coverage)
test_exit_code: 0
build_command: ruff check . && ruff format --check . && mypy src && lint-imports && eslint && tsc --noEmit && typecheck:e2e && python scripts/check-spec-citations.py && task ci:validate
build_exit_code: 0
```

This verification **cites** evidence the orchestrator measured at `4f893720` and does not re-run the
suites.

- Lane: **Medio** (security fix in an untrusted-input parser; no migration, no auth/RLS). Branch
  `feat/ingesta-pptx`. Strict TDD, openspec store. No `proposal` or `design` (Medio lane).
- Artifacts: `specs/xlsx-ingestion-memory-bound/spec.md` (1 ADDED, 1 MODIFIED),
  `specs/text-parsers/spec.md` (1 MODIFIED), `tasks.md` (8/8 done), `reviews/ledger.md` (terminal
  `approved`).

## Verdict: **PASS WITH WARNINGS**

0 open CRITICAL findings: RISK-001 is `verified`. 1 WARNING (W1: no native receipt).

## Measured evidence (HEAD `4f893720`, all rc=0)

| gate | result |
|---|---|
| Apply | `e3d56e3b` (shared guard), `75a2e4b7` (XLSX), `4c0bbee5` (delta and tasks) |
| Correction | `cb99f1d7`: deferral off except for slices wholly inside one comment, CDATA section or PI (RISK-001) |
| Backend outside unit | 1106 passed, 1 skipped |
| Backend unit without the memory-ceiling files | 2887 passed |
| Backend memory-ceiling files | 19 passed |
| Backend collection | 4013 collected, equal to the run (1106 + 1 + 2887 + 19) |
| Frontend | 213 files, 2331 passed, 2 skipped, 94.57% statements |
| Static | `ruff check`, `ruff format --check`, `mypy`, `lint-imports`, `eslint`, `typecheck`, `typecheck:e2e` pass |
| Citations | 27 unresolved, equal to the baseline |
| `task ci:validate` | OK |

## Requirement → verifier

| requirement | action | verifiers (all exist, `def` grep in `apps/backend/tests`) |
|---|---|---|
| `xlsx-xml-name-shape-bound` | ADDED | 18 named tests across 12 scenarios |
| `xlsx-zip-container-bound-reuse` | MODIFIED | `test_zip_cap_over_cap_never_calls_load_workbook`, `test_zip_cap_within_bound_calls_load_workbook`. Both spy on `xlsx_parser._load_workbook` (`test_xlsx_parser.py`, `monkeypatch.setattr(xlsx_parser_module, "_load_workbook", ...)`) |
| `xlsx-parser` | MODIFIED | First paragraph only. The scenarios are carried over unchanged, and so are their verifiers. The new MUST NOT is verified by `test_xlsx_parser_never_calls_the_unguarded_openpyxl_load_workbook` |

20 distinct test names are cited across the two deltas; each resolves to exactly one definition.

## Warnings

- **W1 — no native receipt.** Approval exists only in the `reviews/ledger.md` mirror, which is not
  a content-bound receipt. This is structural in this repo: review lineages never advance past
  genesis.
