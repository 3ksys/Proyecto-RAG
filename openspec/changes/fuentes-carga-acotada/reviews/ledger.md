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
- Validador acotado del fix-delta: **PENDIENTE** — lo corre el orquestador sobre `ead32eeb..b418e7f5`
  (excluidos los commits que solo agregan filas de métricas).

## Hallazgos

| id | severidad | claim | estado |
|---|---|---|---|
| RELIABILITY-001 | WARNING (`info`) | El orden de llegada (FIFO) es un MUST del delta pero ningún test lo verificaba: un `pop` en lugar de `shift` pasaba la suite | fixed (`e95a0fe4`: `test_queued_sources_fetches_start_in_arrival_order` compara el orden de las llamadas a `apiClient` con el de encolado, liberando de a un lugar. **Sin RED observado**: el comportamiento ya existía, así que el test pasó al escribirse; su RED queda a cargo del mutante M5 (`pop`), tarea 3.2) |
| RELIABILITY-002 | WARNING (`info`) | El `queryFn` ignoraba el `signal` de TanStack: un fetch encolado salía igual después de que su query perdiera los observadores. Pasar de "Todas las colecciones" (~40 encolados) a una sola dejaba la request visible esperando detrás de ~36 abandonadas, y una invalidación (borrar/subir) cancelaba un encolado y lo re-encolaba al final mientras el cancelado seguía ocupando un lugar | fixed (`2b97eeda`: `withSourcesFetchSlot(fetchFn, signal)`; un encolado cuyo `signal` se aborta se saca de la cola y rechaza con `signal.reason`, sin lugar ni request; re-chequeo del `signal` dentro del `try` tras el traspaso. `apiClient` **no** acepta `signal` (`init: Omit<RequestInit, "signal">`, maneja su propio `AbortController`), así que las requests en vuelo no se abortan y liberan su lugar en `finally` como antes. RED observado por aserción, 2 failed / 11 passed: `expected [ '/collections/c0/sources', …(13) ] to not include '/collections/c4/sources'` y `expected '/collections/c4/sources' to be '/collections/fresh/sources'`) |
| RELIABILITY-003 | WARNING (`info`) | El comentario (`useSources.ts`) y el delta afirmaban que el tope de 4, por debajo del `pool_size` 5, evita las conexiones de overflow; el backend tiene 2 engines, una request mostró ~3 spans `connect`, y el tope es por pestaña y compartido con otros usuarios | fixed (`b418e7f5`, solo documentación: el tope **reduce** la ráfaga contra el pool; el efecto real se mide después del deploy, tarea 4.1) |

Mutantes agregados a la tarea 3.2: **M5** (FIFO → LIFO, `pop`) y **M6** (un encolado abortado sale
igual). Evidencia por unidad de trabajo: Engram `sdd/fuentes-carga-acotada/apply-progress`.
