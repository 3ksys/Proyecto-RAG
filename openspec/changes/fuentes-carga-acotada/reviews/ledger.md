# Ledger congelado — fuentes-carga-acotada

> **Espejo, NO es un receipt.** Este archivo es un registro no autoritativo, escrito por el actor de
> corrección. No existe cadena nativa de review para este cambio: no hay lineage en
> `<git-common-dir>/gentle-ai/review-transactions/v1/`, ni topics
> `sdd/fuentes-carga-acotada/review/*` en Engram. Los lineages de este repo nunca pasan de la
> génesis, y un receipt escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar
> contra este archivo.
> Fuente: el brief del orquestador para la transacción de corrección, contrastado con los commits de
> corrección listados abajo.

- Operación: review posterior al apply y anterior a la mutación (tarea 3.1), carril Chico. Target
  `dev..ead32eeb`.
- Lentes iniciales: **reliability** — una pasada, Opus, effort `high`.
- Hallazgos severos: **ninguno**. Las tres filas son WARNING (`info`); el orquestador decidió
  corregirlas las tres porque RELIABILITY-002 es una regresión visible para el usuario.
- Refuter: ninguno (sin hallazgos severos inferenciales).
- Transacción de corrección: **una**, de tres unidades de trabajo, cada una con su propio límite de
  rollback:
  1. `e95a0fe4` — test del orden FIFO (RELIABILITY-001).
  2. `2b97eeda` — el `queryFn` pasa el `signal` de TanStack al semáforo; un encolado abortado sale de
     la cola sin ocupar lugar ni emitir la request (RELIABILITY-002).
  3. `b418e7f5` — comentario de `SOURCES_FETCH_CONCURRENCY` y spec delta: el tope **reduce** la
     ráfaga, no garantiza cero overflow; MUSTs y escenarios de FIFO y cancelación (RELIABILITY-003,
     y la parte de spec de 001 y 002).
- Validador acotado del fix-delta: **approve** — una pasada, Opus, effort `high`, sobre
  `318ce410..4c4f16a7` (excluidos los commits que solo agregan filas de métricas). **0 filas
  SCOPED**. Observación no bloqueante: ningún test cubre el re-chequeo del `signal` tras el traspaso
  del lugar (`useSources.ts`, `if (signal?.aborted) throw signal.reason;` dentro del `try`); es
  correcto por inspección. La mutación lo confirmó como hueco (M7), y un test nuevo lo cierra (ver abajo).

## Mutación (tarea 3.2) — contra el código final `4c4f16a7`

Vitest dirigido desde cwd `C:/…` (2 archivos reportaron en cada corrida; base 38/38 verde). Backup
re-tomado antes de cada mutante, una sola coincidencia verificada, revertido con `cp` y sha256
idéntico al de antes (`useSources.ts` `be99c41f304f…`, `SourcesPanel.tsx` `6e9404ff0168…`).

| id | mutante | resultado | test que lo mata (por su propia aserción, rc=1) |
|---|---|---|---|
| M1 | `SOURCES_FETCH_CONCURRENCY` 4 → 5 | killed | `…_never_exceed_four_in_flight_and_all_resolve` ("called 4 times, but got 5"). Los demás del archivo caen en cascada por el limitador de módulo |
| M2 | liberar el lugar solo en éxito | killed | `…_a_failed_sources_fetch_releases_its_slot`, **aislado con `-t`** (en el archivo entero su fallo era la cascada "got 0 times") |
| M3 | reintroducir el aviso "Cargando las fuentes…" | killed | `…_shows_arrived_rows_without_any_loading_notice` y `…_names_the_failed_collection_while_another_is_still_pending` |
| M4 | estado vacío aunque haya pendientes | killed | `…_never_shows_the_empty_state_while_a_collection_is_pending` |
| M5 | FIFO → LIFO (`pop`) | killed | `…_queued_sources_fetches_start_in_arrival_order` (`useSources.test.ts:402`) y `…_cancelled_while_queued_never_sends_its_request` |
| M6 | `onAbort` no saca de la cola ni rechaza | **equivalente** (comportamiento observable) | ninguno, por diseño: sin `onAbort` el abortado sigue encolado, recibe el lugar, el re-chequeo tras el traspaso tira antes de enviar y el `finally` pasa el lugar al siguiente en el mismo tick. No sale ninguna request y nadie espera de forma observable |
| M6b | M6 **y** sin re-chequeo (el abortado envía de verdad) | killed | `…_cancelled_while_queued_never_sends_its_request`, `…_fresh_sources_fetch_does_not_wait_behind_abandoned_ones` y, aislado con `-t`, `…_aborted_during_the_slot_hand_over_never_sends_its_request` |
| M7 | quitar el re-chequeo tras el traspaso | killed | `…_aborted_during_the_slot_hand_over_never_sends_its_request`, aislado con `-t`: `useSources.test.ts:557`, la lista de requests incluye `c4` (6 en lugar de 5) |

Lectura: las dos defensas contra el abortado se enmascaraban entre sí. El hueco de M7 lo cierra el test
nuevo, que cancela `c4` dentro del traspaso: en el momento en que `grant` desengancha su listener de
`abort`, después de salir de la cola y antes de reanudarse. Abortar sincrónicamente justo después de
liberar el lugar **no** alcanza esa ventana: `c4` sigue encolado hasta el primer microtask, y lo
atrapa `onAbort`. El test verifica que la señal cedida es la de `c4` (`handedOverSignalAborted`), así
que no puede pasar en vacío. M6b muerto prueba que las dos defensas juntas están cubiertas.

## Hallazgos

| id | severidad | claim | estado |
|---|---|---|---|
| RELIABILITY-001 | WARNING (`info`) | El orden de llegada (FIFO) es un MUST del delta pero ningún test lo verificaba: un `pop` en lugar de `shift` pasaba la suite | fixed (`e95a0fe4`: `test_queued_sources_fetches_start_in_arrival_order` compara el orden de las llamadas a `apiClient` con el de encolado, liberando de a un lugar. **Sin RED observado**: el comportamiento ya existía, así que el test pasó al escribirse; su RED queda a cargo del mutante M5 (`pop`), tarea 3.2) |
| RELIABILITY-002 | WARNING (`info`) | El `queryFn` ignoraba el `signal` de TanStack: un fetch encolado salía igual después de que su query perdiera los observadores. Pasar de "Todas las colecciones" (~40 encolados) a una sola dejaba la request visible esperando detrás de ~36 abandonadas, y una invalidación (borrar/subir) cancelaba un encolado y lo re-encolaba al final mientras el cancelado seguía ocupando un lugar | fixed (`2b97eeda`: `withSourcesFetchSlot(fetchFn, signal)`; un encolado cuyo `signal` se aborta se saca de la cola y rechaza con `signal.reason`, sin lugar ni request; re-chequeo del `signal` dentro del `try` tras el traspaso. `apiClient` **no** acepta `signal` (`init: Omit<RequestInit, "signal">`, maneja su propio `AbortController`), así que las requests en vuelo no se abortan y liberan su lugar en `finally` como antes. RED observado por aserción, 2 failed / 11 passed: `expected [ '/collections/c0/sources', …(13) ] to not include '/collections/c4/sources'` y `expected '/collections/c4/sources' to be '/collections/fresh/sources'`) |
| RELIABILITY-003 | WARNING (`info`) | El comentario (`useSources.ts`) y el delta afirmaban que el tope de 4, por debajo del `pool_size` 5, evita las conexiones de overflow; el backend tiene 2 engines, una request mostró ~3 spans `connect`, y el tope es por pestaña y compartido con otros usuarios | fixed (`b418e7f5`, solo documentación: el tope **reduce** la ráfaga contra el pool; el efecto real se mide después del deploy, tarea 4.1) |

Mutantes agregados a la tarea 3.2: **M5** (FIFO → LIFO, `pop`) y **M6** (un encolado abortado sale
igual). Evidencia por unidad de trabajo: Engram `sdd/fuentes-carga-acotada/apply-progress`.
