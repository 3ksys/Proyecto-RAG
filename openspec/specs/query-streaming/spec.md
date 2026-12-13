# Spec: query-streaming

> **Capacidad nueva.** No existe `openspec/specs/query-streaming/spec.md`: este archivo es la spec
> completa, no un delta. Origen: `openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/proposal.md`
> (§Scope, §Las tres preguntas) y `design.md` D1, D4, D7, D8. Decisiones del usuario: Engram #3137
> (producto) y #3141 (diseño confirmado).
> **Alcance:** contrato HTTP/SSE de `POST /query/stream`. La secuencia interna del turno (T0/T1/T2,
> historial) es de `query-answering`; esta capacidad fija lo **observable** por el cliente.
> **Modo testing:** Strict TDD. Unit backend con pytest y fakes; integración con testcontainers
> (Postgres real + RLS, JWT RS256 de fixture, LLM falso con compuerta), `KB_REQUIRE_INTEGRATION=1`.
> Las pruebas de desconexión y heartbeat MUST correr contra un servidor que **no bufferee** el cuerpo
> (uvicorn en proceso + `httpx.stream`); si `ASGITransport` bufferea, un test de desconexión sobre él
> es vacuo (`design.md` §Testing).
>
> **Producido al archivar `streaming-e-hilo-de-conversacion`** (carril Grande, archivado el 2026-10-10): copia del delta
> `openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/specs/query-streaming/spec.md`, que ya era una spec completa (`## Requirements`). Evidencia,
> espejo del ledger de review (`openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/reviews/ledger.md`, no es un receipt) y trabajo abierto en
> `sdd/streaming-e-hilo-de-conversacion/archive-report` (Engram). Se quitó la marca "a crear" de los verificadores: los tests existen.

## Purpose

Mostrar texto de la respuesta antes de que termine la generación (TTFT como métrica percibida) sin
cambiar qué se persiste ni quién puede consultar: el turno que queda en la base y el cuerpo final que
recibe el cliente son los mismos que produce `POST /query`.

## Requirements

### Requirement: post-query-stream-acepta-el-mismo-request-y-la-misma-autorizacion-que-post-query

`POST /query/stream` MUST aceptar exactamente el `QueryRequest` de `POST /query`
(`query-answering §contrato-completo-post-query-json-schema`), MUST autorizar con `require_scope()`
**sin permiso nombrado** y MUST aplicar la guarda de `sub` vacío antes de abrir cualquier transacción
(`conversation-endpoints §guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion`). Una
respuesta exitosa MUST ser HTTP 200 con `Content-Type: text/event-stream` y los headers
`Cache-Control: no-cache, no-transform` y `X-Accel-Buffering: no`. La ruta MUST NOT quedar detrás de
compresión ni de un `BaseHTTPMiddleware`: los dos bufferean el cuerpo y anulan el streaming.

`POST /query` MUST seguir existiendo con su contrato JSON sin cambios.

#### Scenario: un sujeto de sólo lectura abre el stream con 200 y event-stream

- **GIVEN** un JWT de un sujeto sin permisos de escritura y un body General válido
- **WHEN** `POST /query/stream`
- **THEN** HTTP 200, `Content-Type` empieza con `text/event-stream` y los dos headers anti-buffering están presentes
- _Verificación pytest (integración):_ `test_query_stream_opens_with_200_event_stream_and_no_buffering_headers`

#### Scenario: la ruta no tiene middleware que bufferee

- **GIVEN** la app de producción
- **WHEN** se enumeran los middlewares registrados
- **THEN** no hay `GZipMiddleware` ni subclases de `BaseHTTPMiddleware`
- _Verificación pytest (unit):_ `test_query_stream_route_has_no_buffering_middleware`

#### Scenario: /query JSON sigue respondiendo con su contrato

- **GIVEN** el mismo body
- **WHEN** `POST /query`
- **THEN** HTTP 200 `application/json` con el `QueryResponse` vigente
- _Verificación pytest:_ `test_post_query_with_analyst_jwt_returns_200_with_answer_sources_confidence` — test EXISTENTE, sin cambios

### Requirement: la-gramatica-del-stream-tiene-exactamente-un-evento-terminal

El cuerpo MUST seguir la gramática `meta (sources)? delta* (final | error)`, con comentarios SSE
`: ping` admitidos en cualquier punto. MUST haber **exactamente un** evento terminal (`final` o
`error`) y el servidor MUST cerrar el stream inmediatamente después. Cada evento MUST llevar
`id:` con una secuencia creciente por stream y `data` JSON en una línea.

| Evento | `data` | Cuándo |
|---|---|---|
| `meta` | `{protocol: 1, conversation_id, conversation_created, scope_notice, heartbeat_interval_s}` | primero, tras el 200 |
| `sources` | `{sources: [{source_url, chunk_index, text}]}` | sólo en el camino del generador, antes del primer `delta` |
| `delta` | `{text}` | texto crudo del modelo, en orden |
| `final` | cuerpo idéntico a `QueryResponse` | ver `§el-evento-final-es-el-query-response-autoritativo` |
| `error` | cuerpo idéntico al `ProblemDetail` | ver `§los-errores-antes-del-200-son-status-http-y-despues-del-200-viajan-en-banda` |

Los caminos que no generan texto incremental (rechazo por agregación, inventario de clientes,
validator) MUST emitir `meta` y luego directamente el terminal, sin `sources` ni `delta`. Las citas de
`sources` MUST cumplir `rag-graph §generator-grounding-estricto-cita-fuentes` (exactamente tres claves,
sin ids internos).

`meta.conversation_id` existe para que un cliente cuyo stream se corta pueda reencontrar el turno;
MUST NOT interpretarse como la identidad canónica del turno (eso lo fija `final`).

(Previously, `inventario-documentos-por-cliente`: la enumeración de caminos sin texto incremental
no incluía el inventario de clientes.)

#### Scenario: un turno exitoso emite meta, sources, deltas y un final

- **GIVEN** un LLM falso que emite tres deltas
- **WHEN** se consume el stream completo
- **THEN** la secuencia de tipos es `meta, sources, delta, delta, delta, final` y los `id` son crecientes
- _Verificación pytest (integración):_ `test_query_stream_emits_meta_sources_deltas_and_one_final`

#### Scenario: un rechazo por agregación emite meta y final sin deltas

- **GIVEN** un grafo que resuelve por `aggregate_decline`
- **WHEN** se consume el stream
- **THEN** la secuencia es exactamente `meta, final` y `final.sources == []`
- _Verificación pytest (integración):_ `test_query_stream_aggregate_decline_emits_meta_then_final`

#### Scenario: un inventario emite meta y final sin deltas

- **GIVEN** un turno clasificado `inventory` con el inventario habilitado
- **WHEN** se consume el stream
- **THEN** la secuencia es exactamente `meta, final`, `final.sources == []`, `final.confidence` es `null` y `final.answer` es el inventario persistido
- _Verificación pytest (integración):_ `test_query_stream_inventory_emits_meta_then_final`

#### Scenario: el codificador nunca emite dos terminales

- **GIVEN** el codificador SSE con un terminal ya emitido
- **WHEN** se le pide emitir otro evento cualquiera
- **THEN** lo rechaza (falla ruidosa), y el stream observado termina en el primer terminal
- _Verificación pytest (unit, mutación obligatoria):_ `test_sse_encoder_refuses_any_event_after_a_terminal`

#### Scenario: un fragmento de UTF-8 multibyte no se parte dentro de un evento

- **GIVEN** un delta con texto acentuado y emoji
- **WHEN** se codifica el evento
- **THEN** `data` es JSON válido en una sola línea y decodifica al texto original
- _Verificación pytest (unit):_ `test_sse_encoder_emits_single_line_json_for_multibyte_text`

### Requirement: el-evento-final-es-el-query-response-autoritativo

El evento `final` MUST emitirse **después** del COMMIT de la transacción que persiste el turno, y su
`data` MUST ser byte a byte el JSON que `POST /query` devolvería como cuerpo para ese mismo turno
(`message_id` y `conversation_id` canónicos, `answer`, `sources`, `usage`, `confidence`,
`retrieval_agreement`, `status`, `scope_notice`). El `answer` de `final` MUST ser el que se persistió,
y reemplaza al texto acumulado por los `delta`: los dos pueden diferir.

#### Scenario: final coincide con la respuesta JSON del mismo turno

- **GIVEN** el mismo grafo falso determinista
- **WHEN** se ejecuta una vez por `/query` y otra por `/query/stream`
- **THEN** el `data` de `final` y el cuerpo JSON son iguales salvo `conversation_id`/`message_id`, y las dos formas pasan el mismo validador de `QueryResponse`
- _Verificación pytest (integración):_ `test_stream_final_event_matches_the_json_query_response_shape`

#### Scenario: final llega sólo después de que el turno es legible

- **GIVEN** un registrador que anota el instante del COMMIT y el del envío de `final`
- **WHEN** se consume el stream
- **THEN** el COMMIT ocurre antes que `final`, y el turno de `final.message_id` es legible por `GET /conversations/{id}` al recibirlo
- _Verificación pytest (integración):_ `test_stream_final_is_sent_after_the_turn_commit`

### Requirement: los-errores-antes-del-200-son-status-http-y-despues-del-200-viajan-en-banda

Lo que se decide **antes** de abrir el stream MUST responder con status HTTP y
`application/problem+json`, sin abrir el stream: 401, 403 (alcance, `sub` vacío, `scope-revoked`),
404 (`conversation_id` invisible o inexistente), 422 (body inválido) y 503 con `type`
`…/problems/streaming-disabled`. Ninguno de esos casos MUST escribir nada ni invocar retrieval o LLM.

Lo que ocurre **después** del 200 MUST emitirse como evento `error` cuyo `data` es el mismo
`ProblemDetail` (`type`, `title`, `status`, `detail`) que `POST /query` devolvería por HTTP para la
misma condición: 409 (turno concurrente), 410 (conversación borrada durante la generación), 503
(LLM o embedding no disponible) y 500 (falla de base). Los dos caminos MUST construir el
`ProblemDetail` con la misma función, para que un cliente los mapee con el mismo código.

**Falla del LLM a mitad del stream:** el turno MUST persistirse como fallido (`answer = NULL`,
texto parcial descartado, como hoy en `/query`) **antes** de emitir `error`. Un `error` MUST NOT
emitirse si el turno exitoso ya se commiteó.

#### Scenario: un conversation_id ajeno es 404 HTTP y no abre el stream

- **GIVEN** una conversación del dueño B
- **WHEN** el dueño A hace `POST /query/stream` con ese id
- **THEN** HTTP 404 `application/problem+json`, ningún evento, ni retrieval ni LLM invocados, y nada escrito
- _Verificación pytest (integración):_ `test_query_stream_foreign_conversation_is_http_404_before_any_event`

#### Scenario: un 409 posterior al 200 llega como evento error en banda

- **GIVEN** dos turnos concurrentes sobre la misma conversación, el otro commitea primero
- **WHEN** se consume el stream del perdedor
- **THEN** HTTP 200 y el último evento es `error` con `data.status == 409` e igual `type`/`title` que el 409 de `/query`
- _Verificación pytest (integración):_ `test_query_stream_turn_conflict_after_200_is_an_in_band_error_event`

#### Scenario: una conversación borrada durante la generación es error 410 en banda

- **GIVEN** un LLM falso con compuerta y un `DELETE` de la conversación mientras genera
- **WHEN** se libera la compuerta
- **THEN** el terminal es `error` con `status == 410` y no queda ningún turno
- _Verificación pytest (integración):_ `test_query_stream_conversation_deleted_mid_generation_is_in_band_410`

#### Scenario: una falla del LLM a mitad persiste el turno fallido y luego emite error

- **GIVEN** un LLM falso que emite dos deltas y luego lanza `LLMUnavailableError`
- **WHEN** se consume el stream
- **THEN** el terminal es `error` con `status == 503`
- **AND** el detalle de la conversación muestra ese turno con `answer: null`, sin el texto parcial
- _Verificación pytest (integración):_ `test_llm_failure_mid_stream_persists_failed_turn_without_partial_text`

#### Scenario: los dos caminos producen el mismo ProblemDetail

- **GIVEN** cada excepción mapeada (`TurnConflictError`, `ConversationVanishedError`, `LLMError`, error de base)
- **WHEN** se construye su `ProblemDetail` para el handler HTTP y para el evento `error`
- **THEN** los dos cuerpos son idénticos
- _Verificación pytest (unit):_ `test_problem_for_is_shared_by_http_handlers_and_stream_error_events`

### Requirement: heartbeat-por-silencio-con-una-sola-fuente-del-intervalo

Mientras el stream esté abierto, el servidor MUST emitir el comentario SSE `: ping` cada vez que
transcurran `heartbeat_interval_s` segundos (default 15) sin ningún otro byte enviado, para que el
ALB (idle 60 s) no corte una generación lenta. `meta.heartbeat_interval_s` MUST ser el mismo valor
que usa el servidor: el cliente deriva su timeout de inactividad de ese campo y de ningún otro.
Un heartbeat MUST NOT emitirse después del terminal.

#### Scenario: un silencio de un intervalo produce exactamente un ping

- **GIVEN** `heartbeat_interval_s = 5` (mínimo del rango) y un LLM falso bloqueado 12 s antes del primer delta
- **WHEN** se consume el stream
- **THEN** entre `meta` y el primer `delta` llegan exactamente dos `: ping`, separados ≥ 5 s, y ninguno antes de 5 s de silencio
- _Verificación pytest (integración, reloj controlado):_ `test_heartbeat_ping_is_sent_once_per_silent_interval`

#### Scenario: meta anuncia el intervalo vigente

- **GIVEN** el tunable en 15
- **WHEN** se lee `meta`
- **THEN** `meta.heartbeat_interval_s == 15`
- _Verificación pytest (integración):_ `test_meta_announces_the_server_heartbeat_interval`

### Requirement: una-desconexion-del-cliente-no-pierde-el-turno

La generación y la persistencia del turno MUST correr desacopladas del ciclo de vida de la respuesta
HTTP: si el cliente se desconecta después del 200, el servidor MUST terminar la generación y MUST
persistir el turno **completo** (o fallido, si el LLM falla), igual que si el cliente hubiera leído
hasta el final. Tras la desconexión el servidor MUST dejar de encolar eventos para ese cliente.

La generación MUST estar acotada por `turn_max_duration_s` (default 120; el mismo techo acota
`/query`, `query-answering §los-tunables-del-turno-se-resuelven-una-vez-por-request-detras-de-un-puerto`);
al vencerse MUST tratarse como falla del LLM (turno fallido).

**Apagado ordenado: un presupuesto explícito y coherente.** Ante el SIGTERM, uvicorn MUST esperar las
conexiones abiertas a lo sumo `--timeout-graceful-shutdown` (Dockerfile); recién después el lifespan
MUST drenar los turnos en vuelo durante `turn_max_duration_s` + el margen de T2 (derivado del techo,
nunca un segundo número escrito a mano); y `terminationGracePeriodSeconds` del deployment del api
MUST superar la suma de las dos esperas. La espera de uvicorn MUST superar al drain (un stream cierra
su conexión recién después del terminal de su turno), y los tres MUST dimensionarse contra el **tope**
del rango aceptado de `turn_max_duration_s`, de modo que ningún valor válido rompa la relación. Sin
el límite de uvicorn, la espera de conexiones no tiene techo y el drain nunca corre antes del SIGKILL.
Lo que aun así no termina dentro del drain se cancela y se pierde, y esa pérdida es **declarada y
visible**: un log WARNING y el span `rag.pipeline` terminado con el error y, en el stream,
`rag.stream.outcome = "shutdown"`.

No hay reanudación: el servidor MUST NOT soportar `Last-Event-ID` ni reintentar por su cuenta. Un
reintento del cliente es un turno nuevo.

#### Scenario: desconectar a mitad persiste el turno completo

- **GIVEN** un LLM falso con compuerta que emite la mitad del texto y espera
- **WHEN** el cliente cierra la conexión después del primer `delta` y luego se libera la compuerta
- **THEN** al terminar la generación, el detalle de la conversación muestra el turno con el `answer` **completo**
- _Verificación pytest (integración, mutación obligatoria — hacer la tarea hija de la respuesta MUST dejarlo rojo):_ `test_client_disconnect_mid_stream_still_persists_the_full_turn`

#### Scenario: la duración máxima convierte la generación en turno fallido

- **GIVEN** `turn_max_duration_s` en su mínimo y un LLM que nunca termina
- **WHEN** vence el plazo
- **THEN** el terminal es `error` 503 y el turno queda con `answer: null`
- _Verificación pytest (integración):_ `test_stream_max_duration_persists_a_failed_turn`

#### Scenario: el presupuesto de apagado está ordenado y cubre el turno más largo

- **GIVEN** el `CMD` del Dockerfile del api, el deployment del chart y el tope de `turn_max_duration_s`
- **WHEN** se leen como texto
- **THEN** uvicorn lleva `--timeout-graceful-shutdown` G; con D = drain del tope (≥ tope + margen de T2) y K = `terminationGracePeriodSeconds`, vale `K > G + D` y `G > D`, sin relleno (`G − D ≤ 5`, `K − (G + D) ≤ 15`) y con `K ≤ 300`: con el tope de 120 s, D = 130, G = 135 y K = 280
- **AND** el lifespan drena con la gracia derivada del techo configurado, mayor que el techo
- _Verificación pytest (unit, mutación de G, de K y del drain fijo):_ `test_the_api_shutdown_budget_is_ordered_and_covers_the_longest_turn`, `test_lifespan_drain_grace_covers_the_configured_turn_ceiling`

#### Scenario: un turno que el drain cancela queda logueado y su span termina

- **GIVEN** un turno por stream y otro por JSON cuyo LLM no termina, en `InFlightTurns`
- **WHEN** el drain vence y los cancela
- **THEN** cada uno deja un log WARNING de su módulo que nombra el apagado y el transporte, y su `rag.pipeline` termina con estado ERROR; el del stream con `rag.stream.outcome == "shutdown"`, el de JSON sin ningún atributo `rag.stream.*`
- _Verificación pytest (unit, mutación `.warning` → `.debug`):_ `test_a_stream_turn_cancelled_by_the_drain_ends_its_span_with_outcome_shutdown`, `test_a_json_turn_cancelled_by_the_drain_is_logged_and_ends_its_span`

#### Scenario: el servidor ignora Last-Event-ID

- **GIVEN** un `POST /query/stream` con header `Last-Event-ID: 3`
- **WHEN** se consume
- **THEN** el stream empieza en `meta` con `id` inicial y crea un turno nuevo
- _Verificación pytest (integración):_ `test_last_event_id_does_not_resume_a_stream`

### Requirement: el-interruptor-de-streaming-vive-en-el-servidor

El streaming MUST poder apagarse sin rebuild del frontend mediante el tunable `streaming_enabled`
(`query-answering §los-tunables-del-turno-se-resuelven-una-vez-por-request-detras-de-un-puerto`).
Apagado, `POST /query/stream` MUST responder 503 `application/problem+json` con `type`
`…/problems/streaming-disabled` **antes** de leer o escribir nada; `POST /query` MUST seguir
funcionando con historial y persistencia. El cliente cae a JSON (`chat-query
§el-cliente-consume-el-stream-con-timeout-de-inactividad-y-cae-a-json`).

#### Scenario: con el interruptor apagado el stream es 503 y /query responde JSON

- **GIVEN** `streaming_enabled = false`
- **WHEN** `POST /query/stream` y luego `POST /query` con el mismo body
- **THEN** el primero es 503 con `type` terminado en `streaming-disabled`, sin turno escrito, y el segundo es 200 JSON con su turno persistido
- _Verificación pytest (integración):_ `test_streaming_disabled_returns_503_and_json_query_still_serves`
