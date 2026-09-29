# Ledger congelado — bitacora-seleccion-multiple

- Operación: `review/start(e23a7dd..HEAD)` sobre 17 commits, 35 archivos fuera de `openspec/` (`e23a7dd` es la punta de la rama base del selector, fuera de este cambio).
- Tier: **Alto** (control de acceso nuevo). Cuatro lentes en paralelo, una pasada cada una, Opus 5.5, **effort `high`**.
- No es un receipt: los lineages de este repo nunca pasan de la génesis.

## Resultado

**0 BLOCKER, 0 CRITICAL.** Sin refuter ni transacción de corrección. Las 8 filas son `info`; las 8 se arreglaron en el lote post-4R (columna `estado`, detalle en `apply-progress.md`).

| id | severidad | ubicación | claim | evidencia | estado |
|---|---|---|---|---|---|
| RISK | — | — | Ledger vacío: ids fuera del conjunto, origen de los ids, bucket sin colección, fuga en el 403, SQL parametrizado, guards, frontend | — | — |
| RESILIENCE | — | — | Ledger vacío: costo acotado, polling, deploy con bundle viejo, cursores, carrera de respuesta tardía, aviso de descarte, >50 | — | — |
| READABILITY-001 | WARNING | `apps/backend/src/mobeats_kb/api/dependencies/rbac.py:34-36,302-315`; `application/services/rbac.py:229-231` | Docstrings dicen que `require_scope` es "la única" que devuelve un valor; la factory nueva también devuelve uno | deterministic | fixed (`7467022`) |
| READABILITY-002 | WARNING | `apps/frontend/components/molecules/DriveSyncEventsTable.tsx:76-77` | El comentario de la columna Colección dice "mismo valor en casi toda fila" | deterministic | fixed (`0a6fcfe`) |
| READABILITY-003 | WARNING | `rbac.py:438-450,631-634`; `apps/backend/tests/unit/test_destructive_route_authorization.py:200-233,366-424` | El clasificador de rutas destructivas no reconoce `require_admin_subject_many`: un `DELETE` futuro con esa factory se reportaría como sin decisión. Hoy no rompe (única ruta es `GET`) | deterministic | fixed (`4be6ee1` + `7467022`; rojo por aserción sin el prefijo; specs fuera del delta anotados en `tasks.md` §Para el archive) |
| READABILITY-004 | SUGGESTION | delta `api-endpoints/spec.md:16`, `design.md:33,73` | Citas por número de línea a `rbac.py` corridas | deterministic | fixed (`0a6fcfe`) |
| READABILITY-005 | SUGGESTION | `api/routers/drive_sync_events.py:32,151`; `api/schemas/drive_sync_events.py:111` | El OpenAPI escribe "50" literal en vez de `COLLECTION_IDS_MAX` | deterministic | fixed (`c477c59`) |
| RELIABILITY-001 | WARNING | `apps/backend/tests/integration/test_drive_sync_event_log_listing.py:270-315,1080-1117` | Ningún test falla si se quita `seq` del ORDER BY interno de cada rama: el `LIMIT` por rama nunca corta dentro de un empate | inferential | fixed (`395a62e` + `4b6f5cf`; mutante `seq` interno: sobrevive a los tests viejos, muere con el nuevo) |
| RELIABILITY-002 | WARNING | `apps/frontend/tests/unit/app/drive-sync-log-page.test.tsx:531-574`; `page.tsx:300,308-315` | La regla "una resuelta vs varias" de "Última corrida" se prueba solo con `"all"`→2 y `["col-1"]`; un mutante `selection !== "all"` sobrevive | inferential | fixed (`2697db2`; 4 mutantes muertos por aserción) |
| RELIABILITY-003 | SUGGESTION | `apps/backend/tests/unit/test_require_dependency.py:1080,1128-1148` | El guard multi-colección no tiene control negativo de "lista opcional": quitar `is_required()` sobrevive | inferential | fixed (`15e928e`; mutante sin `is_required()` muerto por aserción) |

## Costo

| lente | min | tokens | tools |
|---|---|---|---|
| risk | 2,4 | 133.710 | 22 |
| resilience | 2,8 | 121.238 | 24 |
| readability | 5,4 | 203.222 | 62 |
| reliability | 6,5 | 231.315 | 51 |

Wall clock del conjunto: 6,5 min; en serie, 17,1 min.
