# Ledger congelado — asignar-rol-administrador

- Operación: `review/start(origin/dev..HEAD)` sobre 12 commits, 17 archivos fuera de `openspec/`.
- Tier: **Alto** (quién puede otorgar acceso total). Cuatro lentes iniciales en paralelo, una pasada cada una, Opus 5.5, **effort `medium`** por decisión del usuario (el repo recomienda `high`).
- No es un receipt: los lineages de este repo nunca pasan de la génesis. Este archivo es el registro de lo que pasó.

## Resultado

**0 BLOCKER, 0 CRITICAL.** No hubo refuter, ni transacción de corrección, ni validador acotado. Las 12 filas son `info` y no bloquean.

| id | severidad | ubicación | claim | evidencia | estado |
|---|---|---|---|---|---|
| RISK | — | — | Ledger vacío. Se intentó refutar: escritura de `is_admin` por un no-Admin, cruce de tenant, evasión de la guarda (pending, actor, carrera, deadlock), ventana de revocación, datos personales en el log, estado inválido | — | — |
| RESILIENCE-001 | WARNING | `apps/backend/src/mobeats_kb/api/routers/users.py:817-844` | Un `PATCH` concurrente con una promoción escribe `level_id` sobre una fila ya Admin: el CHECK la rechaza y responde 500 en lugar de 422 | inferential | fixed (c48c778) |
| RESILIENCE-002 | WARNING | `users.py:871-898` | Un `user_id` que no es UUID da 500 (`DataError`) en lugar de 404. El `PATCH` ya tenía la misma forma | inferential | fixed (6b37d40) |
| RESILIENCE-003 | WARNING | `apps/backend/scripts/bootstrap_admin.py:147-150` | El bootstrap no pone en NULL `level_id`/`subarea_id`: promover a un Miembro con Nivel choca con el CHECK y el camino de recuperación falla | inferential | fixed (12563c5) |
| READABILITY-001 | WARNING | `apps/frontend/components/organisms/EditUserModal.tsx:7-8` | El encabezado todavía dice que `PATCH` es "el único endpoint que escribe una fila existente" | deterministic | fixed (d680f4e) |
| READABILITY-002 | WARNING | `users.py:219-224` | El comentario dice que "no hay ninguna ruta de código" que escriba el tipo de sujeto; ahora existe `_UPDATE_ADMIN_ROLE_SQL` | deterministic | fixed (ed64d7e) |
| READABILITY-003 | WARNING | `apps/backend/src/mobeats_kb/api/settings.py:574-580`, `logging_config.py:45-67` | La auditoría depende del nivel INFO y eso no está advertido donde se configura `LOG_LEVEL` | deterministic / inferential | fixed (0dfc070) |
| READABILITY-004 | SUGGESTION | `apps/frontend/lib/users/adminRoleChange.ts:45-55` | El texto de promover afirma pérdidas y un cierre de sesión que no ocurren para un usuario "Sin asignar" o `pending` | inferential | fixed (6e9ac64) |
| READABILITY-005 | SUGGESTION | `apps/backend/tests/unit/test_require_dependency.py:949-951` | "uncheckable" invierte el sentido de "destildable" en la razón de la allowlist | inferential | fixed (52d7742) |
| RELIABILITY-001 | WARNING | `users.py:670-683` | No hay test de que el 409 y el 422 del alta no emitan `admin_role_changed`; un mutante con el log en `finally:` sobrevive | inferential | fixed (5e854e0) |
| RELIABILITY-002 | WARNING | `users.py:871-873,382` | Mismo hallazgo que RESILIENCE-002, visto desde los tests: el id no-UUID no tiene cobertura | inferential | fixed (6b37d40) |

Dos lentes coincidieron en el id no-UUID (RESILIENCE-002 y RELIABILITY-002).

`estado`: agregado en el lote de limpieza post-4R (ver `apply-progress.md`, "Lote de limpieza post-4R"). Las columnas anteriores quedan congeladas como las emitió cada lente; las ubicaciones citan el árbol de `83acc3e`.

## Costo

| lente | min | tokens | tools |
|---|---|---|---|
| risk | 1,8 | 93.526 | 17 |
| resilience | 2,1 | 92.281 | 18 |
| readability | 2,6 | 122.061 | 31 |
| reliability | 3,7 | 160.446 | 34 |

Wall clock del conjunto: 3,7 min (la lente más lenta); en serie habrían sido 10,2 min.
