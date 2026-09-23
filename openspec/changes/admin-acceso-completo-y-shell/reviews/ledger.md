# Ledger congelado — admin-acceso-completo-y-shell

- Operación: `review/start(origin/dev..HEAD)` con HEAD en el commit de métricas posterior al clúster 3 (17 commits, 66 archivos fuera de `openspec/`).
- Tier: **Alto** (permisos + migración de datos). Cuatro lentes iniciales en paralelo, una pasada cada una, Opus 5.5, effort `high`.
- No es un receipt: los lineages de este repo nunca avanzan más allá de la génesis, así que no hay receipt que se pueda obtener. Este archivo es el registro de lo que pasó.

## Resultado

**0 BLOCKER, 0 CRITICAL.** No hay hallazgo severo, así que no hubo refuter, ni transacción de corrección, ni validador acotado. Las 10 filas son `info` y no bloquean.

Las 10 se arreglaron después en un lote de limpieza decidido por el usuario (no es una transacción de corrección): ver `apply-progress.md`, sección "Lote de limpieza post-4R". La columna `estado` se agregó entonces; el resto del ledger queda como se congeló.

| id | severidad | ubicación | claim | evidencia | estado |
|---|---|---|---|---|---|
| RISK | — | — | Ledger vacío. Se intentó refutar: FORCE apagado ante una falla a mitad, filas en la org equivocada, downgrade que borra filas ajenas, cruce entre orgs, rutas sin gate, bucket `unattributed`, chat, frontend antes del gate | — | — |
| RESILIENCE-001 | WARNING | `design.md:212,405-407` | El runbook de detección post-deploy de D11 no se entregó. Nada detecta las áreas que se crean sin filas del Admin | deterministic | fixed (`768cbcc`) |
| RESILIENCE-002 | WARNING | `.gitlab/ci/deploy.yml:280-284` | La migración commitea antes de `helm --atomic`. Si Helm hace rollback, la imagen vieja corre contra la base migrada: la ventana no tiene límite y el backfill no vuelve a correr | inferential | fixed (`768cbcc`) |
| READABILITY-001 | WARNING | `apps/backend/src/mobeats_kb/api/main.py:212-219` | El comentario de registro dice que la bitácora usa `require()` y argumenta a favor de aflojar el gate | deterministic | fixed (`7905dd6`) |
| READABILITY-002 | WARNING | `apps/backend/tests/unit/test_require_dependency.py:995-1028,868` | El guardrail de `collection_id` corre sobre cero rutas (`require()` ya no tiene llamadores) y su comentario dice que el caso está cerrado; `:868` dice "3 endpoints" y son 8 | deterministic | fixed (`19089b6`) |
| READABILITY-003 | WARNING | `apps/backend/tests/integration/test_api_endpoints.py:532-534,679-680` | Los docstrings dicen que la validación del body corre antes del RBAC, lo que contradice `:599-600` del mismo archivo | deterministic | fixed (`d436551`) |
| READABILITY-004 | WARNING | `apps/backend/tests/integration/test_upload_source_endpoint.py:782-791` | El párrafo "WHAT REPLACES IT" argumenta contra la forma del test que documenta y cita líneas desplazadas | deterministic | fixed (`7905dd6`) |
| READABILITY-005 | SUGGESTION | `access.py:57-65`, `useCan.ts:55-60`, `PlatformPermissionsPanel.tsx:17-23` | `gestionar_fuentes_propias` no está marcada como reservada sin efecto (D7) | inferential | fixed (`a58ae20`) |
| READABILITY-006 | SUGGESTION | `apps/frontend/components/organisms/AdminSubjectGate.tsx:23-25` | La razón del gate por sujeto solo vale para 2 de las 5 pantallas | deterministic | fixed (`a58ae20`) |
| RELIABILITY-001 | WARNING | `apps/backend/tests/integration/test_api_endpoints.py:655-702` | `test_post_sources_invisible_project_returns_403` usa un no-Admin: su 403 ya no prueba el chequeo de pertenencia a la colección. Mitigado por `test_sources_admin_subject_gate.py:308-314` | deterministic | fixed (`d436551`) |
| RELIABILITY-002 | SUGGESTION | `apps/backend/tests/integration/test_api_endpoints.py:533,912-913,921` | Los docstrings nombran el orden y el gate viejos (`require(Action.WRITE)`) | deterministic | fixed (`d436551`) |

## Costo

| lente | min | tokens | tools |
|---|---|---|---|
| risk | 1,6 | 119.887 | 25 |
| resilience | 3,4 | 137.534 | 41 |
| readability | 4,2 | 186.132 | 46 |
| reliability | 6,0 | 236.341 | 75 |

Wall clock del conjunto: 6,0 min, que es lo que tardó la lente más lenta. En serie habrían sido 15,3 min.
