# Apply progress: areas-eliminar-y-ordenar

Modo: **Strict TDD**. Clúster 1 (backend, B1–B4) completo: 8/8 tareas. Clústeres 2–4 pendientes.

Todos los comandos desde `apps/backend`. Integración con `KB_REQUIRE_INTEGRATION=1`,
`-m "not memory" --no-cov`, salida a archivo y rc leído sin pipe. `docker version` → server 28.1.1.

## Work Unit Evidence

| Unidad | Commit | Comando dirigido | Resultado exacto | Runtime | Límite de rollback |
|---|---|---|---|---|---|
| B1 | `92c912e` | `uv run pytest tests/unit/services/test_area_deletion.py --no-cov -q` | RED: rc=2, `ModuleNotFoundError: mobeats_kb.application.services.area_deletion`. GREEN: rc=0, `10 passed` | N/A: módulo puro, sin I/O | Borrar `application/services/area_deletion.py` y su test |
| B2 | `92c912e` | `uv run pytest tests/unit/test_rfc7807_handlers.py tests/unit/services/test_area_deletion.py --no-cov -q` | RED: rc=1, `9 failed, 18 passed` — `Expected status 409, got 500` (cae en el catch-all). GREEN: rc=0, `37 passed` | N/A: app FastAPI de prueba con los handlers reales | Quitar `_area_in_use_error_handler`, `_AREA_IN_USE_DETAIL` y su `add_exception_handler` |
| B3 | `6073140` | `uv run pytest tests/integration/test_area_deletion.py tests/integration/test_areas_write_surface.py -k "delete_areas or deletion" -m "not memory" --no-cov -q` | RED: rc=1, `17 failed, 3 passed` — ejes 4/6/7/8: `got 500`; eje 5: `got 204`; los 4 `blocked_by_*` existentes: `'about:blank' == …area-in-use`; bloqueo: `no statement locking areas`. GREEN: rc=0, `20 passed` | testcontainers `pgvector/pgvector:pg16`; peticiones como `mobeats_app` (verificado `current_user`, `rolsuper=false`, `rolbypassrls=false`) | Volver a las tres constantes `_AREA_HAS_*` y al `HTTPException(409)` |
| B4 | (este commit) | igual que B3 + `tests/unit/test_destructive_route_authorization.py`, `-k "delete_areas or deletion or destructive"` | RED: rc=1, `4 failed, 25 passed` — subáreas sin usuarios `got 500`; conversación ajena (carpeta y scope `area`) `got 500` **después** de afirmar que la evaluación devolvió `None`; sonda FK `got 500`. GREEN: rc=0, `29 passed` | Igual que B3; tabla sonda creada y borrada como owner | Quitar `_DELETE_AREA_SUBAREAS_SQL`, el `try/except IntegrityError` y `_sqlstate` |

Set dirigido final sobre todos los archivos tocados (rc=0, `124 passed`):
`test_area_deletion.py` (integración y unit), `test_areas_write_surface.py` completo,
`test_openapi_contract.py`, `test_destructive_route_authorization.py`, `test_rfc7807_handlers.py`,
`test_areas_router.py`.

Gates estáticos verbatim de `lint:backend` (`.gitlab/ci/lint.yml`): `ruff check .` rc=0,
`ruff format --check .` rc=0 (454 archivos), `mypy src` rc=0 (204 archivos), `lint-imports` rc=0
(3 contratos kept).

## TDD Cycle Evidence

| Tarea | RED | GREEN | REFACTOR |
|---|---|---|---|
| 1.1/1.2 | import falla (rc=2; módulo nuevo) | 10 passed | — |
| 1.3/1.4 | 9 × 500 por aserción (rc=1) | 37 passed | tabla del docstring del módulo y lista numerada de `register_exception_handlers` |
| 1.5/1.6 | 17 fallos por aserción (rc=1) | 20 passed | predicados sin f-string (CTE `area_folders`) para `S608`; un solo `noqa: S608` justificado en la composición |
| 1.7/1.8 | 4 fallos por aserción (rc=1) | 29 passed | docstring de `delete_area` y `responses={409}` con el conjunto de `code` |

## Decisiones y desvíos

- **Commits por unidad** (pedido del orquestador) en vez de los dos commits de `tasks.md`: B1+B2 juntos
  (así lo agrupa `tasks.md` y comparten el contrato), B3 y B4 separados.
- `test_delete_areas_without_use_returns_204` ampliado: pasó en verde desde el principio, porque los
  grants del Admin ya se borraban (`DELETE level_area_access WHERE area_id`). No es RED: fija conducta
  existente. Afirma además que los grants existían antes (no vacuidad).
- La prueba de que la red atrapa la conversación ajena ejecuta `_AREA_IN_USE_SQL` como `mobeats_app`
  con los GUC del admin y exige `None` antes del `DELETE`.
- Los dos nombres de FK de `conversations` quedan probados contra la base real: si no coincidieran, la
  red devolvería `en_uso` y el test de conversación ajena fallaría.
- Citas por número de línea corridas por las inserciones, corregidas:
  `openspec/specs/areas-folders-levels/spec.md` (`areas.py:265-277` → `:271-283`) y el delta
  `conversation-endpoints` (`areas.py:351` → `:434`).

## Pendiente para gates (clúster 4)

- Mutación obligatoria (4.3). Las mutaciones de ramas del `CASE` se hacen sobre
  `_AREA_IN_USE_PREDICATES`/`AREA_IN_USE_PRIORITY`; el orden vive en la tupla.
- Suite completa una vez.
- `test_destructive_route_authorization.py`: el texto `why` de `DELETE /areas/{area_id}` sigue
  nombrando tres ejes y el de `/subareas` sigue atribuyendo el NULL a `ON DELETE SET NULL`. No se
  tocó (el brief pide dejarlo intacto); el test no compara ese texto, pero la prosa ya no es cierta.
