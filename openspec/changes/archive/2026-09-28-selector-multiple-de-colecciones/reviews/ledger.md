# Ledger congelado — selector-multiple-de-colecciones

- Operación: `review/start(origin/dev..HEAD)` sobre 9 commits, 27 archivos fuera de `openspec/`.
- Tier: **Medio**. Una lente (`review-reliability`), una pasada, Opus 5.5, **effort `medium`** por decisión del usuario.
- No es un receipt: los lineages de este repo nunca pasan de la génesis.

## Resultado

**1 CRITICAL (deterministic → corroborated, sin refuter)**, 3 `info`.

| id | severidad | ubicación | claim | evidencia | estado | post-review |
|---|---|---|---|---|---|---|
| RELIABILITY-001 | CRITICAL | `openspec/specs/sources-management/spec.md:1114-1119` | El spec principal cita `test_sources_table_exposes_no_sort_control_on_project_sync_or_actions`, renombrado en U4; `lint:spec-citations` falla en el MR, y el escenario sigue diciendo que "Colección" no se ordena | deterministic | corroborated — se corrige en la fusión del archive | abierto — lo resuelve el archive |
| RELIABILITY-002 | WARNING | `apps/frontend/tests/unit/lib/api/useSources.test.ts:232-236` | El test de reintento no afirma que no se re-pida la colección sana; el cableado real de cada `refetch` no se prueba | inferential | info | fixed — `8d1d462`: paths exactos antes/después + test de integración panel+hook; mutante "refetch re-pide todas" muere por aserción en 2 |
| RELIABILITY-003 | WARNING | `apps/frontend/lib/sourcesSelection.ts:68-75` | Una lista guardada que cubre todo el conjunto actual se muestra como "Todas" sin ser el "todas" simbólico: una colección nueva no entra | inferential | info | fixed — `c297cec`: "Todas" y `aria-checked="true"` solo con `"all"`, sin normalización; 3 mutantes mueren por aserción |
| RELIABILITY-004 | WARNING | `apps/frontend/tests/e2e/analyst-flow.spec.ts:262-280` | `admin_ve_control_alta_source` se editó y no se corrió | insufficient | inconclusive — lo cubre la suite de Playwright del orquestador | verified — Playwright completo, 21 passed |

## Costo

| lente | min | tokens | tools |
|---|---|---|---|
| reliability | 3,4 | 169.260 | 44 |
