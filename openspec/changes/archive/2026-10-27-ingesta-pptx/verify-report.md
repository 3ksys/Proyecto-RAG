# Verify report — `ingesta-pptx`

```yaml
schema: gentle-ai.verify-result/v1
verdict: pass_with_warnings
blockers: 0
critical_findings: 0
warnings: 2
suggestions: 0
requirements: 5/5
scenarios: 67/67
test_command: suite completa del backend por chunks con KB_REQUIRE_INTEGRATION=1 --no-cov; suite completa del frontend (vitest con coverage)
test_exit_code: 0
build_command: ruff check . && ruff format --check . && mypy src && lint-imports && next lint && tsc --noEmit && python scripts/check-spec-citations.py && task ci:validate
build_exit_code: 0
```

Esta verificación **cita** evidencia medida por el orquestador en `d410bf1f` y no re-corre la suite.

- Carril: **Medio** (capability nueva de ingesta; sin migración, sin auth/RLS). Rama
  `feat/ingesta-pptx`. Modo: Strict TDD, store híbrido. Sin `proposal` ni `design` (carril Medio).
- Artefactos: `specs/text-parsers/spec.md` (3 ADDED), `specs/archive-decompression-bound/spec.md`
  (1 MODIFIED), `specs/sources-management/spec.md` (1 MODIFIED), `tasks.md` (13/13 hechas),
  `reviews/ledger.md` (terminal `approved`).

## Veredicto: **PASS WITH WARNINGS**

0 CRITICAL abiertos (RISK-001 y SCOPED-001 en `fixed`), 2 WARNING (W1 receipt nativo, W2 agente de gates).

## Evidencia medida

| gate | resultado |
|---|---|
| Apply | extractor escrito a mano (`zipfile` + `defusedxml`, sin dependencia nueva): `infrastructure/parsers/pptx_parser.py`, `pptx_bounds.py`; solo el MIME de `.pptx` registrado |
| Topes | `pptx_max_slides` 1000, bytes por parte 16 MiB, elementos por parte 250k, XML acumulado 100 MiB, formas 100k, profundidad de grupos 32, salida 16 MiB; corrección 1: `pptx_max_tag_bytes` 65536, `pptx_max_xml_name_chars` 256, `pptx_max_part_distinct_names` 4096, `pptx_max_part_attributes` 1.000.000, `pptx_max_members` 8192 (aprobado por el usuario; `ooxml_max_members` sigue en 1024) |
| Mutación (apply) | M1–M5 muertos por aserción (rc=1) |
| Mutación (corrección 1) | 7 mutantes muertos; 13 tests RED→GREEN |
| Mutación (corrección 2) | regla del byte NUL: mutante muerto; 5 tests RED→GREEN |
| Techo de memoria | peor caso 122,9 MiB contra techo de 160 MiB (`test_pptx_memory_ceiling.py`) |
| `ruff check` / `ruff format --check` | rc=0 / rc=0 (549 archivos) |
| `mypy src` | rc=0 (243 archivos) |
| `lint-imports` | 3 kept, 0 broken |
| Frontend `next lint` / `tsc --noEmit` | rc=0 / rc=0 |
| Suite completa del backend (`KB_REQUIRE_INTEGRATION=1 --no-cov`) | 3936 recolectados = 1106 + 1 skip deliberado preexistente (`test_e2e_auto_instrumentation.py:495`) + 2810 + 19; chunks rc 0/0/0 |
| Suite completa del frontend (vitest con coverage) | 213/213 archivos, 2331 passed, 2 skipped, statements 94,57% (gate 80%), rc=0 |
| `python scripts/check-spec-citations.py` | en `d410bf1f` rc=0, 27 no resueltas (baseline); después del archivado rc=0, citas tipadas 2269 → 2327, 27 no resueltas |
| `task ci:validate` | rc=0 |

## Review

Un lente (`risk`, Opus, effort `high`) → **RISK-001** CRITICAL (amplificación por la forma de los
nombres XML), subido a `deterministic` por experimento del orquestador (parte de 0,13 MiB → 100,9 MiB,
786×). Corrección 1 (`654acf4d`, `c4ddbbbb`): scanner de etiquetas sobre bytes crudos, tope de URI de
namespace al declararse, topes de nombres distintos, atributos y largo de nombre. Validador acotado 1 →
`escalate` por **SCOPED-001** CRITICAL (UTF-16 sin BOM que empieza con espacio evadía la detección de
UTF-16; premisa corroborada por experimento). Corrección 2, autorizada explícitamente por el usuario
(`2c45a847`, `ad2fda28`): toda parte con un byte NUL se rechaza, reemplazando `_UTF16_STARTS`.
Validador acotado 2 → `approve`. Ledger terminal `approved` (`d410bf1f`).

## Spec compliance (5 requirements, 67 escenarios)

| capability | requirement | escenarios | verificadores |
|---|---|---|---|
| `text-parsers` | `pptx-parser` (ADDED) | 22 | nombrados en cada escenario; todos resuelven con `def` en `apps/backend/tests` |
| `text-parsers` | `pptx-projection-bounds` (ADDED) | 26 | ídem, incluidos los de RISK-001 y SCOPED-001 y el techo de memoria |
| `text-parsers` | `pptx-format-registration` (ADDED) | 5 | ídem, incluido `test_every_registered_content_type_is_tabular_or_explicitly_excluded` |
| `archive-decompression-bound` | `governed-read-cumulative-cap` (MODIFIED) | 6 (4 sin cambios + 2 nuevos) | los 2 nuevos resuelven con `def` |
| `sources-management` | `alta-por-area-valida-contra-los-formatos-del-backend` (MODIFIED) | 8 | títulos vitest de `NewAreaSourceModal.test.tsx`, todos resuelven |

Barrido sin truncar de los 66 nombres `test_*` de los deltas: 57 resuelven con `def` en
`apps/backend/tests`, 8 con títulos vitest en `apps/frontend`, y el restante (`test_tabular_formats`)
es el nombre de archivo `tests/unit/rag/test_tabular_formats.py`, no una cita de test. COMPLIANT.

## Hallazgos

- **W1** (WARNING): sin receipt nativo de review; la aprobación descansa en el ledger espejo
  (`reviews/ledger.md`, terminal `approved`). Limitación conocida del repo: los lineages nunca pasan de
  la génesis.
- **W2** (WARNING): el agente de gates murió por un error de red antes de reportar. El orquestador leyó
  directamente los archivos de resultado de las dos suites completas y volvió a correr inline los gates
  estáticos; los números de arriba salen de esa lectura.

### Observaciones / seguimiento (no bloquean)

- **S-07** (pendientes): XLSX tiene el mismo mecanismo de amplificación por forma de nombres XML que
  RISK-001; queda como pendiente propio.
- **I-08** (pendientes): las tablas de DOCX no se ingestan; encontrado al explorar este cambio.
