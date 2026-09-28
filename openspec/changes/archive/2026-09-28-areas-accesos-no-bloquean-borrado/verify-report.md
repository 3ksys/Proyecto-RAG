# Verify report: areas-accesos-no-bloquean-borrado

**Veredicto: PASS WITH WARNINGS.** Carril Chico, modo hybrid. Verify de lectura sobre `211f789`
(rama `feat/areas-accesos-no-bloquean-borrado`, ya mergeada a `dev`); no se corrieron tests en
esta fase: la evidencia ejecutada es la de abajo.

## Evidencia ejecutada

- **Pipeline de GitLab #10486 sobre `211f789`: verde** en `lint:backend`, `lint:frontend`,
  `lint:spec-citations`, `test:backend`, `test:backend:memory`, `test:frontend`, `test:e2e`,
  `build:api`, `build:frontend`, `plan:dev`.
- Suite local: unit 2079 passed; frontend 184/184 archivos, 1804 passed + 2 skip; Playwright 21
  passed; memory 16 passed; `task ci:validate` rc 0.
- Integración local: **30 errores de entorno**, no de conducta: el contenedor de OpenSearch no
  respondió en 90 s bajo carga, y un `alembic upgrade` se cortó sin salida en
  `test_personal_projects_migration.py`. El cambio no toca OpenSearch ni migraciones, y la misma
  integración pasa en CI (`test:backend` del pipeline #10486). Se declara como warning de entorno.
- 4R (effort `medium` por decisión del usuario): 0 BLOCKER, 0 CRITICAL; 1 fila `info`
  preexistente declarada como deuda (`reviews/ledger.md`, RESILIENCE-001: `PUT content-access`
  concurrente con `DELETE /areas` responde 500 en vez de 404; no deja fila huérfana).
- Mutación obligatoria sobre el guard de borrado: 5 mutantes, los 5 muertos por aserción
  (`apply-progress.md`).

## Requirements MODIFIED contra el código

| Requirement | Código | Verificadores (existen y afirman lo que dicen) | Estado |
|---|---|---|---|
| `api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso` | `AreaInUseCode` tiene seis ejes + `en_uso` (`application/services/area_deletion.py`); `_AREA_IN_USE_PREDICATES` sin los dos ejes de acceso; secuencia de borrado `platform_permission_grants` → `_DELETE_LEVEL_ACCESS_OF_AREA_LEVELS_SQL` (por sujeto, antes de `area_levels`) → `_DELETE_LEVEL_ACCESS_TARGETING_AREA_SQL` (por destino, sin filtro de `subject_kind`) → subáreas, Niveles, carpetas, Área (`api/routers/areas.py`, `delete_area`) | `test_delete_areas_deletes_the_level_grants_of_its_levels_and_those_targeting_it` afirma el conjunto exacto borrado y conservado con chequeo de no vacuidad; `test_delete_areas_with_grants_is_still_blocked_by_a_remaining_axis_and_keeps_them` afirma 409 `usuario_asignado` y el conjunto de grants idéntico; `test_area_in_use_priority_lists_the_six_axes_in_spec_order` afirma la ausencia de `acceso_propio`/`acceso_cruzado` | PASS |
| `areas-folders-levels §el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo` | `DeleteAreaDialog.tsx` avisa siempre de los accesos propios y ajenos; `areaDeleteErrors.ts` sin los dos `code` (caen en `en_uso`) | `test_delete_area_dialog_warns_that_access_configuration_is_deleted_too` (dos `toHaveTextContent`); `test_area_delete_error_message_has_one_text_per_code` | PASS |
| `conversation-endpoints §radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` (fila `/areas`) | `why` de `("DELETE", "/areas/{area_id}")` en `test_destructive_route_authorization.py` | `test_every_destructive_route_declares_its_containment` | PASS |

Las 36 citas `test_*` de los tres deltas resuelven contra `apps/`, salvo
`test_conversation_delete_is_the_only_destructive_route_without_a_capability`, que el delta cita
como historia ("reapuntado desde"), no como verificador.

`acceso_propio`/`acceso_cruzado` en `apps/`: sólo en docstrings que explican el retiro y en la
aserción de `areaDeleteErrors.test.ts` que prueba que un `code` viejo cae en `en_uso`.

## Tareas

5/5 marcadas `[x]` (B1, B2, B3, F1, S1).

## Warnings

1. Integración local con 30 errores de entorno (arriba); verde en CI.
2. RESILIENCE-001, `info` preexistente, deuda declarada fuera de este cambio.
