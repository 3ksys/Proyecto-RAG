# Ledger congelado — drive-sync-aislar-cambio-y-alertar

- Operación: `review/start(ef57b55..c09019f)`; carril Grande, 4R (`review-risk`, `review-readability`, `review-reliability`, `review-resilience`) lanzada en un solo mensaje, Opus 5.5, effort `high`.
- Un refutador para el lote de severos inferenciales, una transacción de corrección (`c09019f..16b98fa`) y un validador acotado del delta del fix.
- No es un receipt: los lineages de este repo nunca pasan de la génesis.

## Resultado

**0 BLOCKER. 1 CRITICAL corroborado, corregido y verificado.** El resto son filas `info` (WARNING/SUGGESTION), que no bloquean.

| id | severidad | ubicación | claim | evidencia | estado |
|---|---|---|---|---|---|
| RESILIENCE-001 | CRITICAL | `apps/backend/src/mobeats_kb/application/use_cases/sync_drive_corpus.py` (`_drain`, `_route_tracked_file`) | Un cursor retenido indefinidamente relee la ventana, re-marca `pending` en orden de feed y el despacho `ORDER BY last_seen_at LIMIT` deja sin despachar los archivos posteriores, mientras la corrida registra `ok`, `run_health` no alerta y la tarjeta dice correcta. El cambio agregó tres caminos de retención indefinida que antes abortaban la corrida de forma visible | inferential → corroborated (refutador) | fixed → verified |
| RESILIENCE-002 | WARNING | `sync_drive_corpus.py` (`run`: `_dispatch` después de `_drain`) | Una falla a nivel de página, de credenciales o una excepción que no es de Drive sigue abortando antes del despacho. Es lo que manda el spec | inferential | info |
| RESILIENCE-003 | WARNING | `apps/backend/src/mobeats_kb/infrastructure/workers/sync_drive.py` (rama `CancelledError`) | Una corrida cancelada por timeout cuenta como `failed` en `run_health` pero no emite `drive_sync_consecutive_failures` | deterministic | info |
| READABILITY-001 | WARNING | `DriveSyncEventsTableSection.tsx` (checkbox "Fuera de toda carpeta vinculada"), docs del bucket sin colección | El bucket sin colección también contiene `change_isolated`, y el control que lo muestra afirma lo que la tabla se niega a afirmar | deterministic | info |
| READABILITY-002 | WARNING | `sync_drive_corpus.py` (`_hold_undetermined`, `_hold`) | Una falla de atribución de un archivo seguido emite dos WARNING, uno con nombre de "removed signal"; otra celda que retiene no emite `drive_sync_change_deferred` | deterministic | info |
| READABILITY-003 | SUGGESTION | `sync_drive_corpus.py` (`_event`), `sync_drive.py`, `drive_sync_event_log_port.py` | Tres comentarios describen el comportamiento viejo (25 códigos, nadie lee `drive_sync_runs`, "THREE METHODS") | deterministic | info |
| READABILITY-004 | SUGGESTION | `sync_drive.py`, `DriveSyncRun.skipped` | `skipped` significa dos cosas distintas en el mismo módulo | inferential | info |
| READABILITY-005 | SUGGESTION | `apps/backend/scripts/bootstrap_admin.py` | La salida por consola no distingue una promoción que revoca sesiones de un no-op | deterministic | info |
| RELIABILITY-001 | WARNING | `sync_drive_corpus.py` (etapa `fetch`, archivo seguido, error distinto de 404/403) | Esa celda retiene sin `drive_sync_change_deferred` y ningún test la cubre | deterministic | info |
| RELIABILITY-002 | WARNING | `sync_drive_corpus.py` (`_drain_change`) | Un cambio aislado no suma a `drained`; ningún test fija cuál de las dos lecturas vale | deterministic | info |
| RELIABILITY-003 | WARNING | `apps/frontend/components/molecules/DriveSyncEventsTable.tsx` | "Sin colección atribuida" no está en el spec, y el delta dice que un evento sin colección conserva su texto | deterministic | info |
| RELIABILITY-004 | WARNING | `sync_drive_corpus.py` (atribución fallida de un archivo seguido) | La retención indefinida no alertaba; queda cubierta por la corrección de RESILIENCE-001 | inferential | info |
| RELIABILITY-005 | SUGGESTION | `bootstrap_admin.py` (`floor_written`) | Falso positivo de auditoría si el piso previo coincide al segundo con el de esta corrida; sin impacto en tokens ni permisos (riesgo lo confirmó) | inferential | info |
| SCOPED-001 | WARNING | `drive_sync_event_log_repository.py` (run-health), deltas de spec | `now()` es el inicio de la transacción del lock, no el final del drenado: con pocos ms de desfasaje el aviso puede saltar con 3 corridas retenidas en vez de 4. La redacción del residuo declarado es imprecisa | deterministic | info |
| SCOPED-002 | WARNING | `tests/unit/test_drive_sync_worker.py` (`test_held_cursor_log_is_silent_with_the_event_log_disabled`) | El test no puede fallar por lo que afirma; el guard sigue cubierto por `test_the_production_runtime_reads_no_streak_with_the_event_log_disabled` | deterministic | info |

La lente de riesgo cerró con el ledger vacío: el alcance de `run_health`, la RLS, el texto de los errores, la ventana `NO FORCE` del downgrade y el piso de revocación quedaron verificados.

## Corrección

- Commits `d84bb3b` y `16b98fa`. `run_health` suma `held_runs`, `cursor_held_since`, `failures_alerting` y `held_alerting`. `CURSOR_HELD_ALERT_RUNS = 4`. El worker emite `drive_sync_cursor_held_too_long`. Hay una línea de aviso en la pantalla y la tarjeta muestra "correcta, con el cursor retenido".
- 15 mutantes, todos muertos. M11 sobrevivió al principio: la lectura del cursor con el rol de barrido no estaba acotada por organización (la policy `drive_sync_read_cursors` es `USING (true)`), y quedó corregido dentro de la misma transacción.
- La inanición del despacho durante una retención es anterior a este cambio y queda declarada como deuda, no se corrige acá (decisión del usuario).

## Costo

| operación | wall clock | tokens |
|---|---|---|
| 4 lentes en paralelo (manda la más lenta) | 6,3 min (17,4 en serie) | 687.439 |
| refutador | 2,1 min | 81.632 |
| corrección | 26,9 min | 234.050 |
| validador acotado | 4,0 min | 125.318 |
