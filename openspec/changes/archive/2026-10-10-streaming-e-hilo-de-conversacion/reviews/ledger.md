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
  3. `7f6cf1ba` + `b4107b1b` (formato) + el commit del techo a 120 s — presupuesto de apagado:
     primero `--timeout-graceful-shutdown 315` y `terminationGracePeriodSeconds: 640` contra un techo
     máximo de 300 s; por decisión del usuario el máximo pasó a 120 s (el default) y quedó G = 135,
     K = 280, drain = techo + 10 s ≤ 130; turno abandonado logueado y con
     `rag.stream.outcome = shutdown` (RESILIENCE-002).
  4. `0b5f8d90` — el analizador aplica el límite de 1000 caracteres de la reescritura (remanente de B2).
  5. `eda31c7a` — la guarda del 410 escanea `query_turn.py` (READABILITY-001).
  6. `7e3ab2ea` — comentarios rancios que nombraban a `routers/query.py` como dueño del turno
     (READABILITY-002).
  7. (commit de docs de esta parte) — deltas de `conversation-persistence`, `query-answering`,
     `query-streaming`, `rag-graph` y `custom-spans-llm-rag`; `tasks.md` §2b; este ledger.
- **Parte 2 (frontend)**, tres unidades de trabajo, cada una con su límite de rollback:
  1. `49a0761a` — el corte de red a mitad del cuerpo es un corte; el timeout JSON también; una
     primera pregunta cortada después de `meta` adopta su conversación (RESILIENCE-001,
     RELIABILITY-002, READABILITY-004 en su parte de comportamiento).
  2. `9ea8b0a6` — el aviso de alcance sobrevive al refetch tras un voto (RELIABILITY-001).
  3. `8c6152db` — comentarios rancios de `ChatPanel` y `client.ts` (READABILITY-003, READABILITY-004).
  4. (commit de docs de esta parte) — delta `chat-query`, `tasks.md` §2b.8, este ledger.
- Validador acotado del fix-delta: **corrió — `approve`**. Una pasada sobre `ce810a1e..b5fc345d`
  (reanudada una vez tras un corte del watchdog, mismo validador), Opus, effort `high`. Agregó una
  fila, SCOPED-001 (WARNING, `info`): limitación conocida aceptada, no se corrige en este cambio.
- Estado de la transacción: **cerrada con `approve`** (espejo no autoritativo; ver la advertencia de
  arriba).

## Hallazgos

| id | severidad | claim | estado |
|---|---|---|---|
| RISK-001 | CRITICAL | La `source_collection_ids` de una repregunta sale sólo de los chunks del turno (`turn_provenance(chunks, ...)`), pero el prompt lleva respuestas previas de otras colecciones: una repregunta puede reexponer contenido de X guardado como `{Y}` o `()`, y saltea D8 al revocar X y en `share_as_copy` | corroborated (lectura del orquestador) → fixed (`d9a82f5f`, `88b4e394`: unión con la procedencia de cada turno del historial que llegó al prompt; `list_history` la proyecta; sin citas y con historial se guarda la del historial. RED por aserción: unit `() == (P,)` y `(C,) == (C, P)`; integración `[Y] == [X, Y]`. GREEN: 4 unit nuevos + e2e `test_a_follow_up_inherits_the_provenance_of_its_history_end_to_end` — revocación oculta la repregunta, `list_history` con `{Y}` no la devuelve, la copia del receptor sin X la muestra oculta) |
| RESILIENCE-001 | CRITICAL | (frontend) Una caída de red a mitad del cuerpo hace RECHAZAR `reader.read()` (TypeError), que no se convertía en `StreamInterruptedError`: `onError` salía temprano, no se recargaba nada, la UI decía "Error de conexión. Intentá de nuevo." y reintentar duplicaba el turno | corroborated (lectura del orquestador) → fixed (`49a0761a`: rechazo no-abort → `StreamInterruptedError("network")` con `cause`; contrato del corte en la UI. RED por aserción con un `ReadableStream` real cuyo `read()` rechaza: el lector rechazaba con `TypeError` y el panel mostraba "Error de conexión. Intentá de nuevo." contra el lector de HEAD. Mutante "sin chequeo de abort en el catch": muerto, rc=1) |
| RESILIENCE-002 | WARNING (`info`) | uvicorn espera sin límite las conexiones abiertas antes del `drain(25.0)` del lifespan; la gracia por defecto de k8s es 30 s: un stream largo recibe SIGKILL y el turno se pierde sin log ni span | fixed (`7f6cf1ba`, `b4107b1b`, más el commit del techo a 120 s: primero G = 315 s y K = 640 s contra el tope 300; por decisión del usuario el tope bajó a 120 s y quedó **G = 135 s, D = techo + 10 s ≤ 130 s, K = 280 s** (K = G + D + 15). RED de ese ajuste: `assert 640 <= 300` en el test de presupuesto y `DID NOT RAISE` con 121 s en `test_settings_cap_the_turn_ceiling_at_120_seconds`; `abandon()` loguea WARNING y cierra `rag.pipeline` con `outcome=shutdown`. RED por aserción en los 4 tests nuevos; 6 mutantes muertos, rc=1: G 315→300, K 640→620, drain fijo 25, `.warning`→`.debug`, `finish` en vez de `abandon` en stream y en JSON) |
| RELIABILITY-001 | WARNING (`info`) | (frontend) Tras un voto, el refetch reconstruye la transcripción desde el servidor y el `scopeNotice` (sólo cliente) del turno recién recibido desaparece | fixed (`9ea8b0a6`: un turno ya presente conserva sus campos sólo-cliente, por id. RED por aserción: sin `scope-notice` después del refetch. Mutante "aviso copiado a todos los turnos": muerto, rc=1) |
| RELIABILITY-002 | WARNING (`info`) | (frontend) Un corte en una PRIMERA pregunta descartaba `meta.conversation_id`: la siguiente pregunta abría otra conversación y partía el hilo | fixed (`49a0761a`: el corte lleva el `conversationId` de `meta`; el panel lo adopta y la página canonicaliza; antes de `meta` no navega. RED por aserción: `onConversationAdopted` 0 llamadas, `router.replace` sin llamar. Mutantes "panel no adopta" y "invalidación sin la conversación de meta": muertos, rc=1) |
| RELIABILITY-003 | WARNING (`info`) | `/query` JSON heredó el techo de 120 s vía `stream_max_duration_s`, sin declararlo | fixed (`30eb7c1d`: decisión del orquestador — el techo se conserva en los dos transportes, renombrado `turn_max_duration_s` en `QueryTuning`, `Settings`, ConfigMap y perfiles; declarado en `query-answering`. RED: `test_the_turn_ceiling_has_a_transport_neutral_name` por aserción y `test_json_query_past_the_turn_ceiling_is_503_and_persists_a_failed_turn` por `pytest.fail` — `/query` no quedaba acotado por el techo nombrado) |
| RELIABILITY-004 | WARNING (`info`) | Un turno del historial cuya respuesta queda vacía tras quitar las citas se vuelve un mensaje `assistant` vacío que Anthropic/Bedrock rechazan: toda repregunta posterior falla, pegajoso | fixed (`d9a82f5f`: `build_history` omite respuestas vacías o de sólo espacios, y su procedencia no entra a la unión. RED por aserción; GREEN `test_history_skips_a_turn_whose_answer_is_empty_after_stripping_citations`) |
| READABILITY-001 | WARNING (`info`) | `test_query_router_does_not_catch_conversation_vanished_inline` escanea `routers/query.py`, que ya no persiste | fixed (`eda31c7a`: escanea `query_turn.py` y el router, y exige que `query_turn.py` siga persistiendo. Mutante `except ConversationVanishedError` en `query_turn.py`: test viejo rc=0 (ciego), test nuevo rc=1; revertido con `cp`, sha256 `3a4e8f0ba955…` antes y después) |
| READABILITY-002 | WARNING (`info`) | Comentarios rancios que nombran a `api/routers/query.py` como dueño del turno / transacción única: `retrieval_port.py:6`, `source_format_reader_port.py:10`, `schemas/query.py:258-263`, docstring de `_run_query_turn` | fixed (`7e3ab2ea`, sólo documentación: apuntan a `query_turn.py` y T0/T1/T2; el docstring de `_run_query_turn` declara que producción separa `find_own` (T0) de `insert_message` (T2)) |
| READABILITY-003 | WARNING (`info`) | (frontend) `ChatPanel.tsx` describía el feedback como estado del componente (D6) | fixed (`8c6152db`, sólo comentarios) |
| READABILITY-004 | WARNING (`info`) | (frontend) `client.ts` justificaba `QUERY_TIMEOUT_MS` con los timeouts de Ollama/Gemini; y `ApiTimeoutError` del fallback JSON no se trataba como corte aunque el servidor persiste el turno | fixed (`8c6152db` comentario: techo `turn_max_duration_s`, el abort no detiene el turno; `49a0761a` comportamiento: el timeout JSON es un corte. RED por aserción; mutantes "hook ignora el timeout" y "panel ignora el marcador timeout": muertos, rc=1) |
| SCOPED-001 | WARNING (`info`) | (frontend, agregado por el validador acotado) Tras un corte a mitad del stream de una PRIMERA pregunta hecha desde un proyecto, adoptar la conversación dispara `assignConversationToProject` antes de que exista la fila de la conversación (T2 todavía sin commitear): aparece "No se pudo agregar la conversación al proyecto." y la conversación queda fuera del proyecto | aceptado como `info` / limitación conocida; no se corrige en este cambio. Seguimiento: cambio de carril Chico |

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
- **El presupuesto de apagado se dimensiona contra el TOPE del techo, no contra el default**: así
  ningún valor válido de `turn_max_duration_s` rompe la relación sin que nada lo diga. Con el tope en
  300 s eso daba 640 s de gracia; **decisión del usuario**: el tope baja a 120 s (igual al default) y
  la gracia a 280 s (G = 135, D ≤ 130). Costo declarado: `terminationGracePeriodSeconds` de 280 s es la espera máxima de un pod con turnos
  colgados; un pod sin turnos en vuelo sale enseguida.
- **Parte 2: `la-canonicalizacion-ocurre-solo-con-el-evento-final` prohibía adoptar `meta.conversation_id`
  sin acotar al stream vivo**, lo que contradecía la adopción tras un corte (RELIABILITY-002). El delta
  la acota: la prohibición rige mientras el stream está vivo, con la única excepción del corte de una
  primera pregunta después de `meta`.

## Riesgos abiertos de la parte 2 (no son filas del ledger)

- **El toast del corte no sobrevive a la canonicalización.** El aviso "se sigue generando" es un
  `role="alert"` del panel; al adoptar tras un corte en `/chat?new=1`, `router.replace` cruza a otro
  archivo de página y remonta el panel, así que el aviso desaparece. Y como el detalle se invalida una
  sola vez en el momento del corte, si el servidor todavía no persistió el turno la conversación puede
  verse sin él hasta el próximo refetch (foco de ventana o recarga). Mismo límite que ya tenía una
  repregunta cortada; no se agregó UI nueva.
