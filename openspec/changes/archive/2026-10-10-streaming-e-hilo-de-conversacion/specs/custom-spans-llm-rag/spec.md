# Delta for custom-spans-llm-rag

Base: `openspec/specs/custom-spans-llm-rag/spec.md`. Fuente: `proposal.md` §Scope "Spans" y §Success
Criteria (TTFT P50/P95 por endpoint, costo del historial, latencia del rewrite, tasa de error y de
desconexión), `design.md` D2 y "Contradicciones con la propuesta" 3 (no hay span propio del rewrite:
es la misma llamada del analyzer; se mide por atributo y por la duración de `rag.query_analyzer`).

**Notas no normativas que este cambio deja rancias, para el archivado:** la fila "Tokens en
`stream()` de `ClaudeAdapter`" de *Comportamiento DIFERIDO* de este archivo y el ítem equivalente de
`auto-instrumentation` §"Comportamientos diferidos" quedan resueltos: `stream()` se retira y
`stream_with_usage` emite tokens. También queda vieja la frase "(los use cases siguen con `ainvoke`)"
de `span-rag-query-analyzer-emite-atributos-de-intent`: el use case de consulta pasa a `astream`; la
cláusula normativa de ese requirement (no cambiar firma ni retorno del nodo) no cambia.

**Privacidad, sin cambio:** ningún atributo nuevo MUST llevar la pregunta, la pregunta reescrita, el
texto del historial, una respuesta ni un id de colección
(`test_no_pipeline_span_carries_the_question_or_a_collection_id` MUST seguir verde y cubrir los
atributos nuevos).

## MODIFIED Requirements

### Requirement: span-llm-en-claude-adapter-captura-tokens-model-latency

`apps/backend/src/mobeats_kb/infrastructure/adapters/llm/claude_adapter.py` MUST abrir un span `llm.generate` (y equivalentes para `generate_tool`/`generate_with_usage`/`stream_with_usage`) usando `trace.get_tracer("mobeats_kb.llm.claude")` declarado a nivel módulo. Para los métodos que retornan un valor, el span MUST abrirse COMO CONTEXT MANAGER que envuelve el bloque try/except existente. La estructura correcta es:

```python
with _tracer.start_as_current_span("llm.generate") as span:
    span.set_attribute("llm.model", self._model)
    t0 = time.perf_counter()
    try:
        resp = await self._client.messages.create(...)
        # setear tokens aquí
    except SomeError as exc:
        span.record_exception(exc)
        span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
        raise MappedError(...) from exc
    span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
```

El span MUST setear los siguientes atributos **antes o al momento de cerrarse**, todos del PRD §7.2:

- `llm.model` — string, de `self._model` (seteado al inicio del span, antes del await)
- `llm.input_tokens` — int, de `resp.usage.input_tokens`
- `llm.output_tokens` — int, de `resp.usage.output_tokens`
- `llm.cache_read_input_tokens` — int, de `resp.usage.cache_read_input_tokens` (MUST setearse solo si el campo está presente en `resp.usage`; usar `getattr` defensivo)
- `llm.latency_ms` — float, duración del span en milisegundos (calculada con `time.perf_counter()`, seteada tanto en el path de éxito como en el path de error dentro del except — antes del re-raise — para garantizar emisión en ambos casos)

MUST NOT cambiar la firma de `LLMPort` ni del valor de retorno de `generate()` — el span consume `resp.usage` in-situ antes de descartar el objeto (R4). MUST registrar la excepción en el span (`span.record_exception(exc)`) si `self._client.messages.create` lanza, y luego re-raise con la excepción mapeada (`LLMUnavailableError`/`LLMResponseError`).

**Para `stream_with_usage`** (iterador asíncrono), el span `llm.generate` MUST abrirse con
`start_span` —**no** como span actual— y cerrarse en un `finally` del iterador: un span hecho actual a
través de un `yield` queda adjunto al contexto mientras corre el consumidor y falla al desadjuntarse
si el cierre llega desde otro contexto. El span MUST setear `llm.model`, `llm.input_tokens`,
`llm.output_tokens` y `llm.cache_read_input_tokens` (si presente) del `usage` final del stream,
`llm.latency_ms` hasta el cierre, y `llm.ttft_ms` (float, desde la apertura hasta el primer
fragmento de texto; ausente si no hubo ninguno). Un error a mitad MUST registrarse en el span y
dejarlo con estado de error; un consumidor que abandona la iteración MUST igual cerrar el span.
(Previously: `stream()` usaba `async with self._client.messages.stream(...)`, seteaba sólo
`llm.model` y `llm.latency_ms` y MUST NOT setear tokens — diferido explícito porque ningún hot path
lo usaba.)

#### Scenario: generate() emite span llm.generate con model y tokens correctos

- **GIVEN** el fixture `span_exporter` activo (TracerProvider de test registrado)
- **AND** `AsyncAnthropic` mockeado para resolver con `resp.usage = { input_tokens: 150, output_tokens: 42, cache_read_input_tokens: 30 }` y `resp.content = [Block(type='text', text='ok')]`
- **AND** `self._model = 'claude-sonnet-4-6'`
- **WHEN** `await adapter.generate(system='sys', messages=[...])`
- **THEN** `exporter.get_finished_spans()` contiene exactamente un span con `name == 'llm.generate'`
- **AND** `span.attributes['llm.model'] == 'claude-sonnet-4-6'`
- **AND** `span.attributes['llm.input_tokens'] == 150`
- **AND** `span.attributes['llm.output_tokens'] == 42`
- **AND** `span.attributes['llm.cache_read_input_tokens'] == 30`
- **AND** `span.attributes['llm.latency_ms']` es un float mayor que 0
- _Verificacion pytest:_ `test_generate_emits_llm_span_with_tokens_and_model`

#### Scenario: generate() setea llm.latency_ms incluso si messages.create lanza

- **GIVEN** el fixture `span_exporter` activo
- **AND** `AsyncAnthropic` mockeado para lanzar `anthropic.RateLimitError`
- **WHEN** `await adapter.generate(...)` (capturar la excepción en el test)
- **THEN** el span `llm.generate` está en `get_finished_spans()` (cerrado aunque haya excepción)
- **AND** `span.attributes['llm.latency_ms']` es un float mayor que 0
- **AND** `span.status.status_code` indica error (o `span.events` contiene un evento de excepción)
- _Verificacion pytest:_ `test_generate_emits_latency_even_on_error`

#### Scenario: generate() NO setea cache_read_input_tokens si el campo no viene en usage

- **GIVEN** el fixture `span_exporter` activo
- **AND** `resp.usage` sin el campo `cache_read_input_tokens` (solo `input_tokens`/`output_tokens`)
- **WHEN** `await adapter.generate(...)`
- **THEN** `'llm.cache_read_input_tokens'` NO está en `span.attributes`
- _Verificacion pytest:_ `test_generate_skips_cache_tokens_when_absent`

#### Scenario: generate_tool() emite span llm.generate con los mismos atributos de tokens

- **GIVEN** el fixture `span_exporter` activo
- **AND** `AsyncAnthropic` mockeado para `generate_tool` con `resp.usage = { input_tokens: 200, output_tokens: 10 }` y respuesta de tool call válida
- **WHEN** `await adapter.generate_tool(system='sys', messages=[...], tools=[...])`
- **THEN** el span `llm.generate` tiene `llm.input_tokens == 200`, `llm.output_tokens == 10`, `llm.model` presente
- _Verificacion pytest:_ `test_generate_tool_emits_llm_span_with_tokens`

#### Scenario: generate() sin TracerProvider registrado no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado (sin fixture `span_exporter`)
- **WHEN** `await adapter.generate(system='sys', messages=[...])` (con AsyncAnthropic mockeado)
- **THEN** la función retorna el resultado correctamente sin lanzar excepción
- **AND** `exporter.get_finished_spans()` no aplica (no hay exporter); el test verifica solo que no lanza
- _Verificacion pytest:_ `test_generate_works_without_tracer_provider`

#### Scenario: stream_with_usage() emite tokens, latencia y TTFT

- **GIVEN** el fixture `span_exporter` activo y un stream falso del SDK que tarda 20 ms antes del primer fragmento y termina con `usage = {input_tokens: 300, output_tokens: 50}`
- **WHEN** se consume `adapter.stream_with_usage(...)` completo (Claude y Bedrock, parametrizado)
- **THEN** hay un span `llm.generate` cerrado con `llm.input_tokens == 300`, `llm.output_tokens == 50`, `llm.ttft_ms >= 20` y `llm.latency_ms >= llm.ttft_ms`
- _Verificacion pytest:_ `test_stream_with_usage_emits_llm_span_with_tokens_and_ttft` — **a crear**

#### Scenario: un consumidor que abandona el stream igual cierra el span sin error de contexto

- **GIVEN** el fixture `span_exporter` activo
- **WHEN** el consumidor toma un fragmento y cierra el iterador desde otra tarea
- **THEN** el span `llm.generate` está en `get_finished_spans()` y no se registró ningún error de desadjuntar contexto
- _Verificacion pytest:_ `test_stream_with_usage_span_closes_when_the_consumer_abandons_it` — **a crear**

### Requirement: span-rag-generator-anida-span-llm

`apps/backend/src/mobeats_kb/rag/nodes/generator.py` MUST importar `from opentelemetry import trace` y abrir un span `rag.generator` DENTRO del cuerpo del nodo. El span MUST setear:

- `rag.node` — string literal `"generator"`

El span `llm.generate` del adaptador (requirement anterior) MUST anidar como hijo bajo el span `rag.generator`, dado que el nodo invoca `llm.stream_with_usage(...)` y lo consume dentro del `with _tracer.start_as_current_span("rag.generator")` — el span del adaptador toma como padre el span actual al abrirse, aunque él mismo no se haga actual. Esta anidación se verifica en el test de integración E2E (gate F3), no en el unit test de esta capability; el unit test solo verifica que el span `rag.generator` se emite.

MUST NOT cambiar la firma ni el retorno del nodo.
(Previously: la anidación se justificaba con "el nodo llama `await llm.generate(...)`".)

#### Scenario: generator emite span rag.generator con rag.node

- **GIVEN** el fixture `span_exporter` activo
- **AND** el nodo `generator` instanciado con LLM mockeado (entrega texto fake)
- **AND** un `RAGState` con `reranked_chunks` y `question`
- **WHEN** `await node(state)`
- **THEN** el span `rag.generator` está en `get_finished_spans()`
- **AND** `span.attributes['rag.node'] == 'generator'`
- _Verificacion pytest:_ `test_generator_emits_rag_generator_span`

#### Scenario: el span del LLM es hijo de rag.generator

- **GIVEN** el fixture `span_exporter` activo y un adaptador falso que abre su span con `start_span`
- **WHEN** `await node(state)`
- **THEN** el `parent` del span `llm.generate` es el span `rag.generator`
- _Verificacion pytest:_ `test_llm_span_opened_with_start_span_nests_under_rag_generator` — **a crear**

#### Scenario: generator sin TracerProvider no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **AND** LLM mockeado
- **WHEN** `await node(state)`
- **THEN** retorna su delta sin lanzar excepción
- _Verificacion pytest:_ `test_generator_works_without_tracer_provider`

### Requirement: span-raiz-rag-pipeline-en-query-router

El orquestador de turno compartido por `POST /query` y `POST /query/stream`
(`query-answering §router-composition-root-set-tenant-guc-antes-de-retrieval`) MUST importar
`from opentelemetry import trace` y declarar `_tracer = trace.get_tracer("mobeats_kb.rag.pipeline")`
a nivel módulo, y MUST abrir **un** span `rag.pipeline` por turno que cubra desde la autorización del
turno hasta el fin de la escritura (T2) o la falla terminal, incluida la ejecución del pipeline. El
span MUST cerrarse aunque el cliente se haya desconectado. El span MUST setear:

- `scope.kind` — string, `'general'` o `'selection'`, del **alcance que rige esta pregunta**: el que
  devolvió `require_scope()` para una consulta nueva, o el persistido para una repregunta
- `scope.area_ids` — **lista de strings**, ordenada y sin repetidos, con el `area_id` de las entradas
  **disponibles** del alcance que rige, **sólo cuando es una selección**. En modo General el atributo
  **MUST NOT emitirse** (no se setea en `None` ni como lista vacía). Reemplaza a `scope.area_id`, que
  MUST NOT emitirse más
- `scope.entry_count` — int, cantidad de entradas de la selección; sólo cuando es una selección
- `scope.reauthorized` — bool, `true` en una repregunta (el alcance se re-autorizó), `false` en una
  consulta nueva
- `scope.unavailable_count` — int, carpetas explícitas más áreas completas no disponibles, **sólo
  cuando es mayor que 0**
- `scope.revoked` — bool `true`, **sólo** cuando la repregunta se rechaza porque no queda ninguna
  parte disponible; en ese caso el span MUST quedar con estado de error
- `org.id` — string, de `claims.org_id` (NEVER del body — invariante de seguridad existente)
- `rag.chunks_retrieved` — int, `len(result.get("sources", []))` tras la ejecución del use case
- `rag.retrieval_latency_ms` — float, duración de la ejecución del pipeline (`execute` o el consumo
  de `stream` hasta `Completed`) en milisegundos, medida con `time.perf_counter()`
- `rag.faithfulness_score` — **DIFERIDO: NO se setea en runtime** (RAGAS es offline-only en `eval/ragas_eval.py`; el atributo no se emite — `set_attribute(key, None)` es inválido en OTel — hasta que exista scoring en runtime; documentado en ADR-036 + "Known limitations" del CHANGELOG)

**Ningún atributo del span MUST llevar un identificador de colección** —ni de la selección ni de
`source_collection_ids`— **ni `owner_user_id`**: los spans salen del servidor, y D7 prohíbe que esos
ids salgan. Las entradas se describen por `area_id` y por contadores.

**`project.id` MUST NOT emitirse en el span de `/query` ni de `/query/stream`.** Un área completa
abarca N colecciones, así que no existe un identificador de colección único que el atributo pueda
nombrar sin elegir arbitrariamente uno de N. El atributo se **retira**, no se rellena con un valor
elegido: emitirlo con una colección cualquiera produciría telemetría falsa que ninguna suite puede
detectar. El precedente de emisión-ausente ya está fijado en este mismo requirement por
`rag.faithfulness_score`.

**El invariante de procedencia se conserva, con su fuente actualizada.** Los atributos `scope.*` MUST
salir del alcance **autorizado** —resuelto contra la base— y
**NEVER de un claim del token** ni del alcance que el cliente envía en una repregunta (que se ignora,
`query-scope-selection §la-seleccion-persistida-manda-en-cada-repregunta`). El atributo debe reflejar
lo que se usó para recuperar, y ya pasó por la autorización.
(Previously, `streaming-e-hilo-de-conversacion`: el span lo abría el handler `query_knowledge_base`
alrededor del bloque que incluía `await uc.execute(...)`, y `rag.retrieval_latency_ms` era la
duración de `uc.execute()`.)
(Previously: `scope.kind` era `'area'` o `'general'` y `scope.area_id` era un **string** con el único
área, ambos del `AuthorizedScope` del body; no existían los contadores. Antes: `project.id` — string,
de `body.project_id`.)

**El handler `validate_knowledge_base` de `api/routers/validate.py` NO cambia**: su body conserva
`project_id`, así que su span `rag.pipeline` MUST seguir seteando `project.id` desde `body.project_id`
y `org.id` desde `claims.org_id`. La cláusula del atributo de identidad es **por handler**, no global.

**Esta capacidad MUST NOT cambiar el contrato del endpoint `/query` por su cuenta: agregar,
renombrar o quitar spans y atributos es aditivo y no autoriza a tocar el schema de request/response.**
El contrato de `/query` lo fijan `api-endpoints §post-query` y `query-answering
§contrato-completo-post-query-json-schema`, y cuando **esos** requirements lo cambian, esta capacidad
**MUST seguirlos**, no bloquearlos. (Previously: *"MUST NOT cambiar el
contrato del endpoint `/query` (schema de request/response congelado — B7 es aditivo)"*, redactado sin
sujeto explícito y por lo tanto legible como un freeze permanente del endpoint que nunca fue su
intención: el contrato ya cambió después de B7 —`conversation_id`, `message_id`,
`retrieval_agreement`— sin que esta cláusula lo objetara.)

El span `rag.pipeline` MUST quedar como hijo del span HTTP de FastAPI del request que originó el turno
(padre automático por propagación de contexto), también cuando la generación sigue después de que esa
respuesta HTTP terminó.

#### Scenario: query_knowledge_base emite span rag.pipeline con la selección y org.id

- **GIVEN** el fixture `span_exporter` activo
- **AND** el orquestador con el use case mockeado para retornar `{ "sources": [s1, s2, s3], "answer": "resp", "confidence": 0.9, "is_valid": True }`
- **AND** una consulta nueva con el alcance autorizado `[area-def:{C}, area-abc:toda]` y
  `claims.org_id = 'org-xyz'`
- **WHEN** se ejecuta el turno por `/query`
- **THEN** el span `rag.pipeline` está en `get_finished_spans()`
- **AND** `span.attributes['scope.kind'] == 'selection'`
- **AND** `span.attributes['scope.area_ids'] == ('area-abc', 'area-def')` — ordenada, no en el orden
  de las entradas
- **AND** `span.attributes['scope.entry_count'] == 2` y `span.attributes['scope.reauthorized'] is False`
- **AND** `'scope.area_id'` y `'scope.unavailable_count'` NO están en `span.attributes`
- **AND** `span.attributes['org.id'] == 'org-xyz'`
- **AND** `span.attributes['rag.chunks_retrieved'] == 3`
- **AND** `span.attributes['rag.retrieval_latency_ms']` es un float mayor o igual que 0
- **AND** `'project.id'` NO está en `span.attributes`
- _Verificación pytest:_ `test_query_router_emits_rag_pipeline_span_with_scope_and_org` — test
  EXISTENTE (`tests/unit/observability/test_pipeline_span.py:132`), **cuerpo modificado** (se invoca
  el orquestador)

#### Scenario: ningún atributo del span lleva un id de colección

- **GIVEN** el fixture `span_exporter` activo y un alcance autorizado cuyas carpetas resuelven a
  colecciones de ids conocidos
- **WHEN** se ejecuta el turno
- **THEN** ningún valor de ningún atributo del span `rag.pipeline` contiene uno de esos ids
- _Verificación pytest:_ `test_query_router_span_never_carries_a_collection_id`
  (`tests/unit/observability/test_pipeline_span.py`)

#### Scenario: una repregunta degradada emite sólo las entradas disponibles

- **GIVEN** una repregunta cuyo alcance persistido es `[area-abc:toda, area-def:{C}]` y cuyo usuario
  perdió `area-abc` entera
- **WHEN** se ejecuta el turno
- **THEN** `span.attributes['scope.area_ids'] == ('area-def',)`, `scope.reauthorized` es `True` y
  `span.attributes['scope.unavailable_count'] == 1`
- _Verificación pytest:_ `test_query_router_span_emits_only_the_available_entries_on_a_degraded_follow_up`

#### Scenario: un rechazo por revocación marca el span

- **GIVEN** una repregunta cuyo alcance persistido no conserva ninguna parte disponible
- **WHEN** se ejecuta el turno y el handler responde el 403 de revocación
- **THEN** el span `rag.pipeline` lleva `scope.revoked == True` y estado de error
- _Verificación pytest:_ `test_query_router_span_marks_a_scope_revocation`

#### Scenario: en modo General el span no emite scope.area_ids, y tampoco lo emite en None

Control del anterior. El SDK de OTel NO lanza ante un `None`: loguea `Invalid type NoneType for
attribute` y **descarta** el atributo, así que `'scope.area_ids' NOT IN span.attributes` es verdadero
**con la guarda y sin ella** y una verificación escrita contra los atributos NO PUEDE FALLAR. Por eso
lo normativo acá es la **llamada**: `set_attribute` MUST NOT invocarse con las claves
`scope.area_ids`, `scope.entry_count` ni `scope.area_id` en modo General.

- **GIVEN** el fixture `span_exporter` activo y el use case mockeado con resultado válido
- **AND** un alcance autorizado General
- **WHEN** se ejecuta el turno
- **THEN** `span.attributes['scope.kind'] == 'general'`
- **AND** `set_attribute` NO fue invocado con las claves `'scope.area_ids'`, `'scope.entry_count'` ni `'scope.area_id'` (ésta es la aserción que discrimina; la de abajo no)
- **AND** `'scope.area_ids'` NO está en `span.attributes` — se conserva como documentación de la forma observable, NO como guarda: es verdadera con la implementación correcta y con la incorrecta
- **AND** el turno terminó sin lanzar excepción
- _Verificación pytest:_ `test_query_router_omits_scope_area_ids_in_general_mode` (`tests/unit/observability/test_pipeline_span.py:253`)

#### Scenario: rag.faithfulness_score NO se setea en el span (diferido, RAGAS offline)

- **GIVEN** el fixture `span_exporter` activo
- **AND** el use case mockeado con resultado válido
- **WHEN** se ejecuta el turno
- **THEN** `'rag.faithfulness_score'` NO está en `span.attributes`
- _Verificacion pytest:_ `test_query_router_does_not_emit_faithfulness_score` — test EXISTENTE, sin cambios

#### Scenario: span rag.pipeline también se emite en validate.py, y ahí project.id NO cambia

`POST /validate/test-case` no está en el alcance de este cambio, su body sigue teniendo `project_id`,
y su span sigue emitiendo `project.id`.

- **GIVEN** el fixture `span_exporter` activo
- **AND** `apps/backend/src/mobeats_kb/api/routers/validate.py` con el mismo patrón de span `rag.pipeline`
- **AND** el handler de validate con `uc.execute` mockeado
- **WHEN** `await validate_knowledge_base(body, claims, ...)`
- **THEN** el span `rag.pipeline` está en `get_finished_spans()`
- **AND** `span.attributes['project.id']` y `span.attributes['org.id']` presentes
- **AND** `span.attributes['project.id']` es el `body.project_id` enviado
- _Verificacion pytest:_ `test_validate_router_emits_rag_pipeline_span` — test EXISTENTE, sin cambios

#### Scenario: rag.pipeline sin TracerProvider registrado no falla (no-op)

- **GIVEN** ningún `TracerProvider` registrado
- **AND** el use case mockeado
- **WHEN** se ejecuta el turno por `/query`
- **THEN** retorna `QueryResponse` válido sin lanzar excepción
- _Verificacion pytest:_ `test_query_router_works_without_tracer_provider` — test EXISTENTE, sin cambios

#### Scenario: el span se cierra aunque el cliente del stream se desconecte

- **GIVEN** el fixture `span_exporter` activo y un LLM falso con compuerta
- **WHEN** el cliente de `/query/stream` se desconecta tras el primer `delta` y luego se libera la compuerta
- **THEN** al terminar T2 hay exactamente un span `rag.pipeline` cerrado para ese turno
- _Verificación pytest (integración):_ `test_rag_pipeline_span_closes_after_a_client_disconnect` — **a crear**

## ADDED Requirements

### Requirement: el-span-del-turno-mide-hilo-streaming-y-desenlace

El span `rag.pipeline` de un turno de `/query` o `/query/stream` MUST setear además:

- `query.transport` — `"json"` o `"stream"`, para separar TTFT y tiempo total por endpoint
- `rag.history.turns` — int, turnos de historial que entraron al prompt (0 en una consulta nueva)
- `rag.history.chars` — int, suma de caracteres de pregunta y respuesta de esos turnos, después del
  truncado (el costo en tokens se deriva contra `llm.input_tokens`; no hay tokenizador en proceso y
  MUST NOT inventarse una cifra de tokens)
- `rag.stream.ttft_ms` — float, sólo en `"stream"`: desde la apertura del span hasta el envío del
  primer `delta`; ausente si no hubo ninguno
- `rag.stream.outcome` — sólo en `"stream"`: `"completed"` (se envió `final`), `"error"` (se envió
  `error`), `"disconnected"` (el cliente se fue antes del terminal; el turno igual se persiste) o
  `"shutdown"` (el drain del apagado canceló el turno antes de T2: se pierde, y además se loguea —
  `query-streaming §una-desconexion-del-cliente-no-pierde-el-turno`)

El span `rag.query_analyzer` MUST setear `rag.rewrite.applied` (bool): `true` sólo si el analyzer
escribió una `retrieval_question` distinta de la original; y `rag.rewrite.too_long` (bool): `true`
sólo si el modelo devolvió una reescritura de más de 1000 caracteres, que el nodo ignoró
(`rag-graph §query-analyzer-clasifica-intent-y-extrae-filtros`). Ningún atributo MUST llevar el texto
de la pregunta reescrita.

#### Scenario: una repregunta por stream reporta historial, TTFT y desenlace

- **GIVEN** el fixture `span_exporter`, una conversación con dos turnos visibles y un LLM falso con tres deltas
- **WHEN** se consume `/query/stream` completo
- **THEN** `rag.pipeline` tiene `query.transport == "stream"`, `rag.history.turns == 2`, `rag.history.chars > 0`, `rag.stream.ttft_ms >= 0` y `rag.stream.outcome == "completed"`
- _Verificación pytest (integración):_ `test_stream_turn_span_reports_history_ttft_and_outcome` — **a crear**

#### Scenario: una desconexión se reporta como disconnected

- **GIVEN** un cliente que se desconecta tras el primer `delta`
- **WHEN** el turno termina
- **THEN** `rag.stream.outcome == "disconnected"`
- _Verificación pytest (integración):_ `test_stream_turn_span_reports_a_disconnect` — **a crear**

#### Scenario: la reescritura se marca sin exponer su texto

- **GIVEN** un analyzer falso que reescribe `"¿y el segundo?"` a `"segundo paso del alta"`
- **WHEN** corre el nodo con el fixture `span_exporter`
- **THEN** `rag.query_analyzer` tiene `rag.rewrite.applied is True` y ningún atributo contiene `"segundo paso del alta"`
- _Verificación pytest (unit):_ `test_query_analyzer_span_marks_the_rewrite_without_its_text` — **a crear**

#### Scenario: una primera pregunta por JSON no emite atributos de stream

- **GIVEN** una consulta nueva por `/query`
- **WHEN** termina el turno
- **THEN** `query.transport == "json"`, `rag.history.turns == 0`, y `rag.stream.ttft_ms` y `rag.stream.outcome` no se invocaron con `set_attribute`
- _Verificación pytest (unit):_ `test_json_turn_span_sets_no_stream_attributes` — **a crear**
