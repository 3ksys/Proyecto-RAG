# Apply progress: admin-acceso-completo-y-shell

**Modo**: Strict TDD. **Clústeres hechos**: 1A y 1B (backend), 13/13 tareas. **Pendientes**: 2, 3, 4.
Docker verificado con `docker version` (server 28.1.1) antes de empezar. Todas las corridas desde
`apps/backend`, con `KB_REQUIRE_INTEGRATION=1`, `-m "not memory" --no-cov`, salida redirigida a
archivo (sin pipe) y exit code leído del proceso. Ningún archivo de techos de memoria en las
corridas.

## Commits

| Commit | Unidad | Subject |
|---|---|---|
| `74462c1` | 1A.1–1A.5 | `feat(migraciones): completar los grants del Admin en las áreas existentes` |
| `6025657` | 1A.6–1A.8 | `fix(areas): POST /areas siembra los grants del Admin en las tres sensibilidades` |
| `92c9029` | 1B.1–1B.4 | `fix(fuentes): la superficie de fuentes y la bitácora exigen el sujeto Admin` |
| `76818cd` | 1B.5 | `docs(rbac): los docstrings nombran seis rutas de sujeto Admin` |

1B.4 va en el commit de 1B.3 y no en uno propio: los tests existentes que cambian de sujeto se
ponen rojos con el cambio de dependencia, así que separarlos dejaba un commit rojo.

## TDD Cycle Evidence

| Tarea | RED (observado) | GREEN | REFACTOR |
|---|---|---|---|
| 1A.1 | N/A: mover un fixture no es conducta nueva | `test_reset_dev_wipe.py` 16 passed tras el movimiento | — |
| 1A.2–1A.4 | 7 tests: 5 ERROR (`Can't locate revision 'e4f5a6b7c8d9'` en el fixture `completed`) + 2 FAILED (`FileNotFoundError` del módulo) | 7 passed | — |
| 1A.5 | (mismo RED) | migración escrita; 7 passed | — |
| 1A.6 | 3 FAILED por aserción (`assert [] == [...3 sensibilidades]`) | 53 passed (archivo entero) | — |
| 1A.7 | (mismo RED) | loop en `create_area` | — |
| 1A.8 | Observado revirtiendo `areas.py` a HEAD por `cp` (hash verificado igual antes/después): 3 FAILED — `/query` 403, `assert 0 == 3` ×2 | 101 passed (set 1A) | `ruff format` de 3 archivos, sin `type: ignore` involucrado |
| 1B.1–1B.2 | 8 FAILED: 5 rutas dan 201/200 a un Miembro, el Admin recibe 403 en la subida, bucket 200, guard estructural rojo; 3 passed (DELETE ya era Admin, Admin fuera del conjunto ya era 403, control de no-vacuidad) | 11 passed | — |
| 1B.3 | (mismo RED) | dependencias cambiadas | — |
| 1B.4 | Barrido sobre todo archivo que toca las seis rutas: 16 unit + 48 integración rojos | 253 passed (set 1B final) | — |
| 1B.5 | N/A: solo docstrings | gates estáticos verdes | — |

## Work Unit Evidence

| Unidad | Comando dirigido | Resultado exacto | Runtime | Rollback |
|---|---|---|---|---|
| 1A | `uv run pytest tests/integration/test_admin_grants_backfill_migration.py tests/integration/test_areas_write_surface.py tests/integration/test_query_endpoint.py tests/integration/test_access_matrix_seed.py tests/integration/test_roles_permissions_write_surface.py -m "not memory" --no-cov` | **101 passed**, 0 skipped, rc=0 | Migración corrida por `alembic` (subproceso) como `kb_reset_rls_owner` NOSUPERUSER NOBYPASSRLS, afirmado por `pg_roles` dentro del fixture; `upgrade`, segunda corrida y `downgrade` + `upgrade head` | `alembic downgrade -1` borra solo los ids uuid5 del namespace propio (probado); revertir `6025657` saca el loop |
| 1A (cadena) | `tests/integration/test_drive_sync_event_log_rls.py` | **13 passed** | `downgrade`/`upgrade` reales | — |
| 1A (cadena) | `test_drive_sync_rls test_mvp1_access_model test_collections_rename_downgrade_guard test_conversations_migration test_personal_projects_migration test_vector_persistence` | **72 passed** | bajan a través de la revisión nueva | — |
| 1A (unit) | `test_alembic_single_head test_conversation_scope test_destructive_route_authorization test_postgres_endpoint_support` | **47 passed** | — | — |
| 1B | `uv run pytest tests/integration/test_sources_admin_subject_gate.py tests/unit/test_sources_routes_require_admin_subject.py tests/unit/test_destructive_route_authorization.py tests/integration/test_api_endpoints.py tests/integration/test_upload_source_endpoint.py tests/integration/test_drive_sync_events_api.py tests/unit/test_require_dependency.py tests/unit/test_rbac_service.py tests/unit/test_list_sources_endpoint.py tests/unit/test_formats_endpoint.py tests/unit/test_drive_sync_events_endpoint.py tests/unit/test_upload_bounded_read.py tests/integration/test_openapi_contract.py tests/integration/test_drive_sync_status_endpoint.py tests/integration/test_b3_e2e.py tests/integration/test_reingestion.py tests/integration/test_ingest_delete_race.py tests/integration/test_delete_source_endpoint.py -m "not memory" --no-cov` | **253 passed**, 0 skipped, rc=0 | httpx (`TestClient`) contra la app con un Miembro con los 5 permisos y un Admin, Postgres real | Revertir `92c9029` (dependencias + tests) y `76818cd`; sin datos |

Gates estáticos, verbatim de `.gitlab/ci/lint.yml` (`lint:backend`), al cierre: `ruff check .` →
All checks passed; `ruff format --check .` → 447 files already formatted; `mypy src` → no issues
in 202 files; `lint-imports` → 3 kept, 0 broken.

## Decisiones y desvíos

- **1A.1**: `rls_owner_url` pasó a `tests/integration/conftest.py` (no existía el archivo). No
  altera a otros módulos: `postgres_endpoint` reusa el servidor pero cada módulo recibe **su
  propia base** clonada del template; el `ALTER TABLE ... OWNER` corre en la base del módulo que
  pide el fixture. Solo el rol es cluster-wide, con `IF NOT EXISTS`.
- **Guarda extra en la migración**: `_insert_missing` y `_assert_no_missing` exigen
  `current_setting('row_security') = 'off'` y levantan si no. Sin eso, el mutante "borrar el
  `row_security = off`" sobrevive (el `NO FORCE` solo ya da visibilidad al dueño) y el test de 1A.4
  no podía pasar tal como lo pide el diseño.
- **`_without_rls` sin `try/finally`**: un `finally` que ejecute SQL sobre una transacción abortada
  taparía el error original; el rollback de la transacción única de Alembic ya restaura `FORCE`.
- **Resolver de contenido real para el Admin**: `tests/support/admin_subject.py` resuelve el
  `AccessProfile` con `PostgresIdentityAdapter._access_profile` sobre una fila `users` Admin real,
  reemplazando solo `admin_permissions`. Sin eso `GET /collections` y `/query` no pueden ver las
  filas sembradas (los resolvers existentes arman el perfil a mano con `collection_ids` vacío).
- **Tests que la tarea no listaba y hubo que tocar**: `test_drive_sync_event_log_rls.py` (fijaba
  `head == d3e4f5a6b7c8`; ahora baja a su revisión antes de fijarla), `test_b3_e2e.py`,
  `test_drive_sync_status_endpoint.py`, `test_ingest_delete_race.py`, `test_reingestion.py`,
  `test_list_sources_endpoint.py`, `test_formats_endpoint.py`, `test_drive_sync_events_endpoint.py`,
  `test_upload_bounded_read.py`.
- **Renombres en unit** (no citados por ningún spec, verificado con grep):
  `test_get_sources_viewer_returns_200` → `test_get_sources_admin_subject_returns_200`,
  `test_get_sources_analyst_returns_200` → `test_get_sources_member_with_every_platform_permission_returns_403`,
  `test_get_formats_viewer_returns_200` → `test_get_formats_non_admin_subject_returns_403`. Los dos
  de `list_sources` pasaron a `RbacService` real: con el RBAC mockeado no podían fallar.
- `test_destructive_route_authorization.py`: sin cambios; el `DELETE` de fuentes ya era sujeto Admin.

## Contradicciones y hallazgos para el orquestador

1. **`lint:spec-citations` queda rojo hasta el archive.** `scripts/check-spec-citations.py` reporta
   2 citas nuevas sin resolver: `openspec/specs/api-endpoints/spec.md:189`
   (`test_post_sources_analyst_returns_201`) y `openspec/specs/source-duplicate-detection/spec.md:143`
   (`test_a_member_with_gestionar_fuentes_propias_overwrites_but_cannot_delete`). Los renombres los
   exigen los deltas, pero los specs vivos recién cambian al archivar. No lo resolví: o se archiva
   antes del push, o se tocan esas dos líneas ahora. (Aparte, preexistente: 3 citas del baseline ya
   resuelven.)
2. **`require()` quedó sin NINGÚN llamador de producción**, no solo con permiso nombrado como dice
   V6: `grep "Depends(require("` sobre `api/` da cero. Documentado en el docstring del módulo.
3. **Las docstrings de `test_api_endpoints.py` afirman "body validation runs before RBAC"** y es
   falso: los tests de 422 con un Miembro pasaron a 403. El delta tenía razón. Corregí las de los
   tests que tocaba; quedan otras copias viejas de esa frase.
4. `test_post_areas_creates_area_with_three_folders_and_three_levels` no contaba filas de
   `level_area_access`; 1A.8 decía "filtrar por sujeto Nivel". Agregué los dos conteos por sujeto
   (0 de Nivel, 3 de Admin), que es lo que pide el scenario.
5. Cita preexistente rancia, no la toqué: `tests/unit/observability/test_logging_bootstrap.py:196`
   cita `sources.py:510` como `logger.info`, pero ahí ya había otra cosa en la base del cambio.

## Lo que el clúster 2 necesita saber

- El backend ya rechaza con 403 a todo no-Admin en las seis rutas, incluidos `/formats` y la
  bitácora con o sin `unattributed`. Para un Miembro, toda pantalla de fuentes o bitácora que
  todavía pida datos recibe 403 (hoy lo tapa el frontend viejo).
- Los e2e con mock backend no se ven afectados por el backend; el fixture de sujeto Admin del
  mock de `/me` sigue siendo trabajo de 2.8.
- Mutación (clúster 4): la migración quedó separada en `_without_rls`, `_insert_missing`,
  `_assert_no_missing` + `_require_rls_guard`; el guard estructural expone `find_offenders` y
  `surface_routes` para mutar el filtro.
