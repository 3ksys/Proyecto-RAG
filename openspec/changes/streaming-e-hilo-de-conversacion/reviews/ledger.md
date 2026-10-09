# Ledger congelado — streaming-e-hilo-de-conversacion

> **Espejo, NO es un receipt.** Este archivo es un registro no autoritativo, escrito por el actor de
> corrección. No existe cadena nativa de review para este cambio: no hay lineage en
> `<git-common-dir>/gentle-ai/review-transactions/v1/`, ni topics
> `sdd/streaming-e-hilo-de-conversacion/review/*` en Engram. Los lineages de este repo nunca pasan de
> la génesis, y un receipt escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar
> contra este archivo.
> Fuente: el brief del orquestador para la transacción de corrección, contrastado con los commits de
> corrección listados abajo.

- Operación: review posterior al apply y a los gates, carril Grande. Target `dev..ce810a1e`.
- Lentes iniciales: **4R completo** — `risk`, `resilience`, `reliability`, `readability`; una pasada
  cada uno, Opus, effort `high`.
- Hallazgos severos: **dos CRITICAL**, RISK-001 y RESILIENCE-001. **Corroborados por lectura de código
  del orquestador** (RISK-001: `generator.py:133` arma el prompt con el historial y `:167` registra
  sólo la procedencia de los chunks), así que no hubo refuter. El resto son WARNING (`info`); el
  orquestador decidió corregirlos igual.
- Refuter: ninguno.
- Transacción de corrección: **una**, en dos partes por frontera de stack. **Parte 1 (backend)**, siete
  unidades de trabajo, cada una con su límite de rollback:
  1. `d9a82f5f` + `88b4e394` — procedencia de una repregunta = unión de sus citas y la del historial
     del prompt; `list_history` devuelve la procedencia; el historial omite respuestas vacías
     (RISK-001, RELIABILITY-004). `88b4e394`: la guarda de proyecciones declara la excepción de
     `ConversationHistoryTurn` (la suite de unit la encontró roja después de `d9a82f5f`).
  2. `30eb7c1d` — `stream_max_duration_s` → `turn_max_duration_s` en puerto, settings y chart; test del
     techo en `/query` JSON (RELIABILITY-003).
  3. `7f6cf1ba` + `b4107b1b` (formato) — presupuesto de apagado: `--timeout-graceful-shutdown 315`,
     `terminationGracePeriodSeconds: 640`, drain = techo + 10 s; turno abandonado logueado y con
     `rag.stream.outcome = shutdown` (RESILIENCE-002).
  4. `0b5f8d90` — el analizador aplica el límite de 1000 caracteres de la reescritura (remanente de B2).
  5. `eda31c7a` — la guarda del 410 escanea `query_turn.py` (READABILITY-001).
  6. `7e3ab2ea` — comentarios rancios que nombraban a `routers/query.py` como dueño del turno
     (READABILITY-002).
  7. (commit de docs de esta parte) — deltas de `conversation-persistence`, `query-answering`,
     `query-streaming`, `rag-graph` y `custom-spans-llm-rag`; `tasks.md` §2b; este ledger.
- **Parte 2 (frontend): pendiente.** RESILIENCE-001, RELIABILITY-001/002 y READABILITY-003/004.
- Validador acotado del fix-delta: **PENDIENTE** (corre una vez, después de la parte 2).
- Estado de la transacción: **abierta** (espejo no autoritativo; ver la advertencia de arriba).

## Hallazgos

| id | severidad | claim | estado |
|---|---|---|---|
| RISK-001 | CRITICAL | La `source_collection_ids` de una repregunta sale sólo de los chunks del turno (`turn_provenance(chunks, ...)`), pero el prompt lleva respuestas previas de otras colecciones: una repregunta puede reexponer contenido de X guardado como `{Y}` o `()`, y saltea D8 al revocar X y en `share_as_copy` | corroborated (lectura del orquestador) → fixed (`d9a82f5f`, `88b4e394`: unión con la procedencia de cada turno del historial que llegó al prompt; `list_history` la proyecta; sin citas y con historial se guarda la del historial. RED por aserción: unit `() == (P,)` y `(C,) == (C, P)`; integración `[Y] == [X, Y]`. GREEN: 4 unit nuevos + e2e `test_a_follow_up_inherits_the_provenance_of_its_history_end_to_end` — revocación oculta la repregunta, `list_history` con `{Y}` no la devuelve, la copia del receptor sin X la muestra oculta) |
| RESILIENCE-001 | CRITICAL | (frontend) | corroborated (lectura del orquestador) — **pendiente parte 2** |
| RESILIENCE-002 | WARNING (`info`) | uvicorn espera sin límite las conexiones abiertas antes del `drain(25.0)` del lifespan; la gracia por defecto de k8s es 30 s: un stream largo recibe SIGKILL y el turno se pierde sin log ni span | fixed (`7f6cf1ba`, `b4107b1b`: G = 315 s, K = 640 s, D = techo + 10 s, dimensionados contra el tope 300 del techo; `abandon()` loguea WARNING y cierra `rag.pipeline` con `outcome=shutdown`. RED por aserción en los 4 tests nuevos; 6 mutantes muertos, rc=1: G 315→300, K 640→620, drain fijo 25, `.warning`→`.debug`, `finish` en vez de `abandon` en stream y en JSON) |
| RELIABILITY-001 | WARNING (`info`) | (frontend) | **pendiente parte 2** |
| RELIABILITY-002 | WARNING (`info`) | (frontend) | **pendiente parte 2** |
| RELIABILITY-003 | WARNING (`info`) | `/query` JSON heredó el techo de 120 s vía `stream_max_duration_s`, sin declararlo | fixed (`30eb7c1d`: decisión del orquestador — el techo se conserva en los dos transportes, renombrado `turn_max_duration_s` en `QueryTuning`, `Settings`, ConfigMap y perfiles; declarado en `query-answering`. RED: `test_the_turn_ceiling_has_a_transport_neutral_name` por aserción y `test_json_query_past_the_turn_ceiling_is_503_and_persists_a_failed_turn` por `pytest.fail` — `/query` no quedaba acotado por el techo nombrado) |
| RELIABILITY-004 | WARNING (`info`) | Un turno del historial cuya respuesta queda vacía tras quitar las citas se vuelve un mensaje `assistant` vacío que Anthropic/Bedrock rechazan: toda repregunta posterior falla, pegajoso | fixed (`d9a82f5f`: `build_history` omite respuestas vacías o de sólo espacios, y su procedencia no entra a la unión. RED por aserción; GREEN `test_history_skips_a_turn_whose_answer_is_empty_after_stripping_citations`) |
| READABILITY-001 | WARNING (`info`) | `test_query_router_does_not_catch_conversation_vanished_inline` escanea `routers/query.py`, que ya no persiste | fixed (`eda31c7a`: escanea `query_turn.py` y el router, y exige que `query_turn.py` siga persistiendo. Mutante `except ConversationVanishedError` en `query_turn.py`: test viejo rc=0 (ciego), test nuevo rc=1; revertido con `cp`, sha256 `3a4e8f0ba955…` antes y después) |
| READABILITY-002 | WARNING (`info`) | Comentarios rancios que nombran a `api/routers/query.py` como dueño del turno / transacción única: `retrieval_port.py:6`, `source_format_reader_port.py:10`, `schemas/query.py:258-263`, docstring de `_run_query_turn` | fixed (`7e3ab2ea`, sólo documentación: apuntan a `query_turn.py` y T0/T1/T2; el docstring de `_run_query_turn` declara que producción separa `find_own` (T0) de `insert_message` (T2)) |
| READABILITY-003 | WARNING (`info`) | (frontend) | **pendiente parte 2** |
| READABILITY-004 | WARNING (`info`) | (frontend) | **pendiente parte 2** |

## Remanente de apply (no es fila del ledger congelado)

| id | claim | estado |
|---|---|---|
| B2-maxLength | El límite de 1000 caracteres de la reescritura sólo estaba en el esquema de la herramienta | fixed (`0b5f8d90`: el nodo ignora una reescritura de más de 1000 y el span marca `rag.rewrite.too_long`. RED por aserción; mutantes `>`→`>=`, sin el `not too_long` y flag constante: los tres muertos, rc=1) |

## Contradicciones con el brief, resueltas

- **`ConversationHistoryTurn` lleva `source_collection_ids`**, y el requirement canónico
  `conversation-persistence §proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion` decía
  que **ninguna** proyección del puerto la declara. Se modifica el requirement (MODIFIED en el delta):
  excepción única y declarada para esa proyección, que es de sólo servidor, y la guarda
  `test_conversation_projections_never_expose_owner_user_id_or_org_id` la fija además exigiendo que
  ningún archivo de `api/` la nombre.
- **`test_ragstate_history_is_a_list_of_question_answer_turns`** fijaba la forma `{question, answer}`
  "y nada más", con el argumento de que una procedencia podría filtrarse a un prompt. Se cambia a tres
  claves requeridas y el riesgo se cubre con `test_no_prompt_builder_carries_the_history_provenance`.
- **El presupuesto de apagado se dimensiona contra el TOPE del techo (300 s), no contra el default
  (120 s)**: así ningún valor válido de `turn_max_duration_s` rompe la relación sin que nada lo diga.
  Costo declarado: `terminationGracePeriodSeconds` de 640 s es la espera máxima de un pod con turnos
  colgados; un pod sin turnos en vuelo sale enseguida.
