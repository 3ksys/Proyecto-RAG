# Verify report: areas-eliminar-y-ordenar

Rama `feat/areas-eliminar-y-ordenar`, HEAD `9758936`, árbol limpio. Pasada de **solo lectura**
(sin re-ejecutar suites ni gates, por instrucción del orquestador): la evidencia de ejecución es la
ya producida y se cita abajo. El último commit de código es `c7d2f22`; la mutación corrió sobre
`ec3dedf` (sólo agrega un escenario al delta), así que cubre el código que se embarca.

## Veredicto

**PASS WITH WARNINGS**: 0 CRITICAL, 3 WARNING (las tres deudas declaradas, no bloquean), 2 SUGGESTION.
Listo para `sdd-archive` con la lista de la última sección.

## Evidencia de ejecución (citada)

| Qué | Resultado |
|---|---|
| Suite backend completa (`--no-cov`, `KB_REQUIRE_INTEGRATION=1`, partida + memory aparte) | 2081 + 321 + 238 + 298 + 16 = **2954 passed, 1 skip deliberado, 0 failed** |
| Frontend `test:coverage` | **183/183 archivos, 1794 passed + 2 skip**; statements 92,58% / branches 86,88% |
| Playwright completo | **21 passed** |
| Estáticos | ruff check/format, mypy, lint, typecheck verdes (lote post-4R); `lint-imports` 3 kept |
| `task ci:validate` | rc 0, sin citas nuevas |
| 4R (effort `medium`, decisión del usuario) | 0 severos, 7 `info`, todos `fixed`/`verified` (`reviews/ledger.md`) |
| Mutación obligatoria | 28 mutantes, 0 sobrevivientes; el control B08 contra los tests viejos sobrevive, como debe (`apply-progress.md` §Mutación) |

## Requirements vs. código y verificadores

Barrido de los 43 identificadores `test_*` citados por los tres deltas contra `apps/*/tests`
(patrón con `def`, `it`, `it.each`, `test`, `test.each`): **37 nombres de test resuelven, cada uno
en exactamente un archivo**. Los 6 restantes no son tests: 5 son nombres de archivo
(`test_area_deletion`, `test_areas_router`, `test_areas_write_surface`,
`test_destructive_route_authorization`, `test_rfc7807_handlers`) y 1 es el nombre histórico de un
"reapuntado desde" heredado tal cual del spec base (`conversation-endpoints:1039-1040`).

| Requirement | Tipo | Código | Verificadores | Estado |
|---|---|---|---|---|
| `api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso` | MODIFIED | `api/routers/areas.py` `delete_area`: `uuid.UUID` en la firma (422); `FOR UPDATE` sobre el Área (404 si falta, antes de cualquier eje), luego Niveles, subáreas y carpetas; una consulta `CASE` armada desde `AREA_IN_USE_PRIORITY` (8 ejes; eje 6 sin filtrar `deleted_at`; eje 7 con `suspended_from_collection_id`; eje 3 excluye al Admin filtrando sujetos de tipo Nivel); `DELETE` de grants de Niveles, `level_area_access`, subáreas, Niveles, carpetas y Área; `try` fuera de `session.begin()`, 23503 por nombre a `conversaciones`/`en_uso`, cualquier otro `IntegrityError` se re-lanza. `application/services/area_deletion.py` puro; `_area_in_use_error_handler` con `detail` fijo, registrado antes del catch-all | los 11 escenarios citan tests existentes (ejes, prioridad, subáreas, FK ajena, sonda FK, handler HTTP, bloqueo, 404, 422, escritor concurrente, 204) | Cumple; cada rama muere por aserción (B01 a B17) |
| `conversation-endpoints §radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` | MODIFIED (sólo filas del inventario) | `why` de `DELETE /areas` y `DELETE /subareas` alineados con los handlers (`074b2fb`) | `test_every_destructive_route_declares_its_containment` y los 4 del guard, existentes | Cumple |
| `areas-folders-levels §el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo` | ADDED | `AreaDetail.tsx`: botón sólo con `useCan("crear_editar_eliminar_areas")`, `reset()` al reabrir, navegación en el `onSuccess` por llamada con `router.replace`; `useDeleteArea.ts`: 404 resuelve, éxito invalida con `refetchType: "none"`, timeout con `"active"`; `DeleteAreaDialog.tsx`: irreversible, aviso de subáreas sólo con `hasSubareas`, `role="alert"`, cierre bloqueado mientras está pendiente; `areaDeleteErrors.ts` con fallback `en_uso` | 7 tests citados, todos existentes | Cumple; F01 a F04 y F08 mueren |
| `areas-folders-levels §la-lista-de-areas-se-ordena-por-cualquier-columna` | ADDED | `areasSort.ts` (collator `es`, `base`, `numeric`; desempate por nombre ascendente y luego `id`; toggle de 2 estados); `AreasList.tsx` ordena `filtered`, `aria-sort` en los 3 `<th>` ordenables, la columna de la flecha sin él | 3 tests citados + `SourcesTable*` sin cambios | Cumple; F05 a F07b mueren |

## Decisiones del usuario

- **Borrar sólo si nada la vincula, nunca cascada, nunca 500**: los 8 ejes + `en_uso` están en
  `_AREA_IN_USE_PREDICATES`; la red de seguridad cubre lo que RLS esconde (conversaciones ajenas) y
  cualquier FK no prevista; el único `IntegrityError` que sigue siendo 500 es el que no es 23503
  (legítimo, no es un vínculo). Cumple.
- **Subárea sin usuarios se borra con el Área; con usuarios bloquea**: eje 4 +
  `_DELETE_AREA_SUBAREAS_SQL`, con las subáreas bloqueadas antes de evaluar. Cumple
  (`test_delete_areas_deletes_its_subareas_without_users`, `test_delete_areas_blocked_by_a_subarea_with_users`;
  B04 y B14 mueren).
- **Grilla ordenable por las 3 columnas**: Nombre, Subáreas y Estado de conexión. Cumple.

## Tareas

1.1 a 3.3, 4.3 y 4.4 ya estaban `[x]` con evidencia RED/GREEN y commits en `apply-progress.md`. En
esta pasada se marcaron **4.1, 4.2 y 4.5** con los números de arriba, y se agregó a
`apply-progress.md` la sección "Suites completas". Todo `tasks.md` queda `[x]`.

## Findings

| id | severidad | claim |
|---|---|---|
| VERIFY-W1 | WARNING (deuda declarada) | Las demás rutas `/areas/{area_id}` (subáreas, alias, link de carpeta, detalle) y `/subareas/{subarea_id}` siguen tipadas `str`: un id mal formado da 500. Declarado en el delta `api-endpoints`, en el docstring de `delete_area` y en `apply-progress.md` |
| VERIFY-W2 | WARNING (deuda declarada) | `RoleAreaDetail` no tiene rama 404: un marcador viejo a `/roles-permissions/area/{id}` de un Área borrada muestra el error genérico. Declarado en `tasks.md` §"Las tres preguntas" |
| VERIFY-W3 | WARNING (deuda declarada, decisión del usuario) | Un Área con link de Drive (verificado o no) o con documentos, aunque estén borrados lógicamente, queda imborrable: no existe acción de desvincular carpeta ni de purgar. El texto de la UI lo dice |
| VERIFY-S1 | SUGGESTION | `test_areas_default_order_is_name_ascending_accent_and_case_insensitive` no distingue `sensitivity: "base"` (F05 sólo muere por el test de nombres iguales por id): el nombre promete más de lo que su aserción discrimina |
| VERIFY-S2 | SUGGESTION | El escenario "orden por defecto" afirma `aria-sort="ascending"` pero cita sólo `areasSort.test.ts` (puro, no ve `aria-sort`); lo verifica `test_areas_list_default_order_is_name_ascending_with_aria_sort` (`AreasList.test.tsx`), que no está citado. Sumarlo al archivar |

## Deudas declaradas

VERIFY-W1, W2 y W3 quedan anotadas; ninguna tiene cambio abierto. Candidatas a un próximo cambio
Chico: tipar los `area_id`/`subarea_id` restantes como `uuid.UUID` (mismo arreglo que `c7d2f22`) y
la rama 404 de `RoleAreaDetail`. W3 requiere decisión de producto (desvincular o purgar).

## Lista para el archive

- **Mapa de procedencia** `openspec/specs/api-endpoints/spec.md:32`: sumar "Modificado por
  `areas-eliminar-y-ordenar`" (no es normativo).
- **Texto fuera de bloques**: los preámbulos de los tres deltas ("Base:", el grep, la lista de
  `MODIFIED`/`ADDED`) son contexto del delta y NO se copian. Dentro del requirement MODIFIED de
  `api-endpoints`, el blockquote "Decisión del usuario (2026-09-25)" y el párrafo "Previously" van
  con él. En `conversation-endpoints`, el preámbulo sobre el `ON DELETE SET NULL` inexistente es
  contexto; el "Previously" de la fila de `/subareas` va dentro.
- **Marcas "a crear"**: quitarlas todas (7 líneas en `api-endpoints`, 9 en `areas-folders-levels`):
  los tests existen. También "hoy responde 500" del escenario de subáreas.
- **Tests que cambian de conducta sin renombrarse**: `test_delete_areas_blocked_by_assigned_user`,
  `test_delete_areas_blocked_by_own_grant`, `test_delete_areas_blocked_by_cross_area_grant`,
  `test_delete_areas_blocked_by_own_level_granted_to_another_area` (suman `code`) y
  `test_delete_areas_without_use_returns_204` (suma grants del Admin). La marca "EXISTENTE, suman
  la aserción de `code`" puede quedar en "EXISTENTE".
- **Cita a agregar**: VERIFY-S2.
- **Después de fusionar**: re-grepear citas por número de línea de los tres specs y cada nombre de
  test citado en `openspec/specs/` (el barrido de esta pasada da 37/37 contra el código).
- Las citas "comparte propiedad con `test_delete_areas_blocked_by_an_assigned_user`" del requirement
  viejo desaparecen con el MODIFIED (reemplazo entero).
