# Tasks: areas-accesos-no-bloquean-borrado

**Carril**: Chico (sin migración, sin capability nueva, sin auth/RLS nueva). Es un camino de borrado:
la mutación es obligatoria. **Modo TDD estricto**: cada unidad lleva su RED observado antes del GREEN.

## Decisión del usuario (no se reabre)

Los ejes `acceso_propio` y `acceso_cruzado` de `DELETE /areas/{area_id}` dejan de bloquear: las
filas de `level_area_access` se borran con el Área, en la misma transacción. Siguen bloqueando, en
este orden y sin cambiar su `code`: `usuario_asignado`, `subarea_con_usuarios`, `carpeta_drive`,
`documentos`, `sincronizacion`, `conversaciones`, más el `en_uso` de la red de seguridad por FK.
Razón: las Áreas de la carga inicial traen accesos de nivel y había que apagarlos a mano; los
accesos son configuración, no contenido, y eliminar un rol es eliminar el Área.

## Diseño resuelto

- **D1 — Conjunto cerrado** (`application/services/area_deletion.py`): salen `ACCESO_PROPIO` y
  `ACCESO_CRUZADO` del `StrEnum` y de `AREA_IN_USE_PRIORITY`. Seis ejes, siete `code` con `en_uso`.
  No quedan como miembros latentes: el frontend no tiene que mapear valores que no pueden llegar.
- **D2 — Evaluación** (`api/routers/areas.py`): salen sus dos predicados de
  `_AREA_IN_USE_PREDICATES`; la consulta única se sigue armando desde la tupla. Los comentarios de
  numeración de ejes pasan a 1-6.
- **D3 — Secuencia de borrado**, en la misma transacción, después de los `FOR UPDATE` y de la
  evaluación (sin cambios en ambos):
  1. `platform_permission_grants` de sus Niveles (ya existía);
  2. **nuevo** `_DELETE_LEVEL_ACCESS_OF_AREA_LEVELS_SQL`: `level_area_access` cuyo
     `subject_level_id` es un Nivel del Área, hacia cualquier destino;
  3. `_DELETE_LEVEL_ACCESS_TARGETING_AREA_SQL` (ya existía, `WHERE area_id = :area_id`): verificado
     que cubre las filas del Admin **y** las `subject_kind='level'` de Niveles de otras Áreas — no
     filtra por `subject_kind`;
  4. subáreas, Niveles, carpetas, Área (sin cambios).
  El paso 2 va antes de borrar `area_levels`: la FK `level_area_access (subject_level_id, org_id) →
  area_levels` no declara `ON DELETE`; sin él, la red de seguridad lo convierte en un 409 `en_uso`.
  El `except IntegrityError` por FK queda igual.
- **D4 — Frontend**: salen los dos `code` de `AreaInUseCode` (`types/api.ts`) y de
  `areaDeleteErrors.ts` (si llegaran, caen en `en_uso` como cualquier desconocido). La
  confirmación de `DeleteAreaDialog.tsx` avisa **siempre** que también se eliminan los accesos de
  sus niveles y los que niveles de otras áreas tenían sobre ésta: el cliente no los conoce sin
  pedirlos.
- **D5 — Qué pierde el usuario**: configuración de OTRAS Áreas (sus accesos hacia la borrada).
  Declarado en el delta de `api-endpoints`, en la confirmación y en el inventario de radio de
  destrucción (spec y `test_destructive_route_authorization.py`). Nadie pierde acceso resuelto a
  contenido que siga existiendo: ningún usuario tiene un Nivel del Área (eje 1) y no hay documentos
  (eje 4).
- **D6 — Specs**: MODIFIED de `api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso`,
  `areas-folders-levels §el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo` y
  `conversation-endpoints §radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva`
  (fila de `/areas`). Grep de `acceso_propio`/`acceso_cruzado` en `apps/` y `openspec/specs/`: 8
  archivos, todos cubiertos por este cambio.

## Unidades

- [x] **B1** Tests (RED): unit del conjunto cerrado (seis ejes, siete `code`), lista del 409 en
  `test_rfc7807_handlers.py`; integración: los tres tests de bloqueo por acceso se reemplazan por
  `test_delete_areas_deletes_the_level_grants_of_its_levels_and_those_targeting_it` (204 y conjunto
  exacto de filas borradas y conservadas) y
  `test_delete_areas_with_grants_is_still_blocked_by_a_remaining_axis_and_keeps_them`.
- [x] **B2** GREEN: D1-D3, docstrings, inventario de radio de destrucción.
- [x] **B3** Mutación obligatoria sobre el guard de borrado (tabla en `apply-progress.md`).
- [x] **F1** Tests (RED) y GREEN de D4.
- [x] **S1** Deltas de spec (D6).
