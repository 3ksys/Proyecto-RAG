# Ledger congelado — areas-eliminar-y-ordenar

- Operación: `review/start(origin/dev..HEAD)` sobre 12 commits, 24 archivos fuera de `openspec/`.
- Tier: **Alto por categoría de riesgo** (camino de borrado) en carril Medio. Cuatro lentes en paralelo, una pasada cada una, Opus 5.5, **effort `medium`** por decisión del usuario.
- No es un receipt: los lineages de este repo nunca pasan de la génesis.

## Resultado

**0 BLOCKER, 0 CRITICAL.** Sin refuter ni transacción de corrección. Las 7 filas son `info`.

Las filas `info` se arreglaron igual en el lote post-4R (ver `apply-progress.md` §"Lote post-4R"); la columna `estado` lo registra. No reabre el review: ningún arreglo lo exigía.

| id | severidad | ubicación | claim | evidencia | estado |
|---|---|---|---|---|---|
| RISK | — | — | Ledger vacío: cross-tenant, cascada silenciosa, vínculos fuera de los ejes, carrera, fuga en el 409 y gates backend/frontend | — | — (vacío) |
| RESILIENCE | — | — | Ledger vacío: orden de locks, red del 23503, rename futuro de constraint, errores del frontend, orden estable | — | — (vacío) |
| READABILITY-001 | WARNING | `apps/backend/tests/unit/test_destructive_route_authorization.py:151-173` | Los `why` de `DELETE /areas` (3 ejes, sin subáreas) y `DELETE /subareas` (`ON DELETE SET NULL` inexistente) contradicen los handlers | deterministic | `fixed` — `074b2fb` |
| READABILITY-002 | WARNING | `apps/frontend/lib/areas/areaDeleteErrors.ts:47-49` | El texto de `acceso_propio` dice "accesos a otras áreas", pero el eje también dispara con un grant sobre la propia área | inferential | `fixed` — `c678891` (RED por aserción antes del texto) |
| READABILITY-003 | SUGGESTION | `apps/frontend/components/molecules/DriveSyncEventsTable.tsx:63-64` | El comentario ubica `ariaSortFor` en `SourcesTable.tsx`; ahora vive en `SortHeaderButton.tsx` | deterministic | `fixed` — `91dc272` |
| RELIABILITY-001 | WARNING | `apps/backend/tests/integration/test_area_deletion.py:338-371` | Quitar la rama del eje 8 deja verdes los tests de conversación propia: la red por FK devuelve el mismo `code` | deterministic | `verified` — `c158ed3`; mutante B08 muere, y contra los tests previos sobrevive (control) |
| RELIABILITY-002 | WARNING | `apps/frontend/lib/api/useDeleteArea.ts:50,78-81` | En timeout el detalle no se vuelve a pedir (`refetchType:"none"`) aunque el texto y el spec dicen que se actualiza; el test fija el no-refresco | inferential | `verified` — `c2b12ea`; RED por aserción; mutantes F08 (timeout sin refetch) y F01 (éxito con refetch) mueren |
| RELIABILITY-003 | WARNING | `test_destructive_route_authorization.py:151-162` | Mismo defecto que READABILITY-001, visto desde el radio de destrucción declarado | deterministic | `fixed` — `074b2fb` (mismo arreglo que READABILITY-001) |
| RELIABILITY-004 | SUGGESTION | `test_area_deletion.py:435-491` | El test del `FOR UPDATE` verifica el orden de sentencias, no que un escritor concurrente quede esperando | inferential | `verified` — `c158ed3` + `ec3dedf`; mutantes B15/B15b (sin `FOR UPDATE`) mueren |

Fuera de lente (nota de risk): `area_id` tipado `str` → un UUID mal formado da 500. **Estado**: `verified` — `c7d2f22` tipa `area_id` como `uuid.UUID` sólo en `DELETE /areas/{area_id}` (422 con test; mutante B17 muere). Deuda declarada: las demás rutas `/areas/{area_id}` y `/subareas/{subarea_id}` siguen en `str`.

## Costo

| lente | min | tokens | tools |
|---|---|---|---|
| risk | 1,8 | 76.496 | 19 |
| readability | 2,3 | 102.597 | 33 |
| resilience | 2,5 | 95.532 | 27 |
| reliability | 4,3 | 167.726 | 50 |

Wall clock del conjunto: 4,3 min; en serie, 10,9 min.
