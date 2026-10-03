# Delta for custom-spans-llm-rag

Base: `openspec/specs/custom-spans-llm-rag/spec.md`. Cambio: `consulta-multi-area-coleccion`
(carril Grande). `scope.area_id` del span `rag.pipeline` se reemplaza por la **lista**
`scope.area_ids` más contadores (propuesta §Scope 6, `design.md` D11). Los spans salen del servidor
hacia SigNoz (`openspec/config.yaml`, Observability), así que la regla de D7 —los ids de colección no
salen del servidor— vale también acá.

- **MODIFIED** `span-raiz-rag-pipeline-en-query-router`.

## MODIFIED Requirements

### Requirement: span-raiz-rag-pipeline-en-query-router

`apps/backend/src/mobeats_kb/api/routers/query.py` MUST importar `from opentelemetry import trace` y
declarar `_tracer = trace.get_tracer("mobeats_kb.rag.pipeline")` a nivel módulo. El handler
`query_knowledge_base` MUST abrir un span `rag.pipeline` alrededor del bloque completo que incluye
`await uc.execute(...)`. El span MUST setear:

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
- `rag.retrieval_latency_ms` — float, duración de `uc.execute()` en milisegundos medida con `time.perf_counter()`
- `rag.faithfulness_score` — **DIFERIDO: NO se setea en runtime** (RAGAS es offline-only en `eval/ragas_eval.py`; el atributo no se emite — `set_attribute(key, None)` es inválido en OTel — hasta que exista scoring en runtime; documentado en ADR-036 + "Known limitations" del CHANGELOG)

**Ningún atributo del span MUST llevar un identificador de colección** —ni de la selección ni de
`source_collection_ids`— **ni `owner_user_id`**: los spans salen del servidor, y D7 prohíbe que esos
ids salgan. Las entradas se describen por `area_id` y por contadores.

**`project.id` MUST NOT emitirse en el span de `/query`.** Un área completa abarca N colecciones, así
que no existe un identificador de colección único que el atributo pueda nombrar sin elegir
arbitrariamente uno de N. El atributo se **retira**, no se rellena con un valor elegido: emitirlo con
una colección cualquiera produciría telemetría falsa que ninguna suite puede detectar. El precedente
de emisión-ausente ya está fijado en este mismo requirement por `rag.faithfulness_score`.

**El invariante de procedencia se conserva, con su fuente actualizada.** Los atributos `scope.*` MUST
salir del alcance **autorizado** —resuelto contra la base— y
**NEVER de un claim del token** ni del alcance que el cliente envía en una repregunta (que se ignora,
`query-scope-selection §la-seleccion-persistida-manda-en-cada-repregunta`). El atributo debe reflejar
lo que se usó para recuperar, y ya pasó por la autorización.
(Previously: `scope.kind` era `'area'` o `'general'` y `scope.area_id` era un **string** con el único
área, ambos del `AuthorizedScope` del body; no existían los contadores. Antes: `project.id` — string,
de `body.project_id`.)

**El handler `validate_knowledge_base` de `api/routers/validate.py` NO cambia**: su body conserva
`project_id`, así que su span `rag.pipeline` MUST seguir seteando `project.id` desde `body.project_id`
y `org.id` desde `claims.org_id`. La cláusula del atributo de identidad es **por handler**, no global.

**Esta capacidad MUST NOT cambiar el contrato del endpoint `/query` por su cuenta: agregar,
renombrar o quitar spans y atributos es aditivo y no autoriza a tocar el schema de request/response.**
El contrato de `/query` lo fijan `api-endpoints §post-query` y `query-answering
§contrato-completo-post-query-json-schema`, y cuando **esos** requirements lo cambian —como en este
mismo cambio—, esta capacidad **MUST seguirlos**, no bloquearlos. (Previously: *"MUST NOT cambiar el
contrato del endpoint `/query` (schema de request/response congelado — B7 es aditivo)"*, redactado sin
sujeto explícito y por lo tanto legible como un freeze permanente del endpoint que nunca fue su
intención: el contrato ya cambió después de B7 —`conversation_id`, `message_id`,
`retrieval_agreement`— sin que esta cláusula lo objetara.)

El span `rag.pipeline` MUST quedar como hijo del span HTTP de FastAPI (padre automático por
propagación de contexto).

#### Scenario: query_knowledge_base emite span rag.pipeline con la selección y org.id

- **GIVEN** el fixture `span_exporter` activo
- **AND** el router con `uc.execute` mockeado para retornar `{ "sources": [s1, s2, s3], "answer": "resp", "confidence": 0.9, "is_valid": True }`
- **AND** una consulta nueva con el alcance autorizado `[area-def:{C}, area-abc:toda]` y
  `claims.org_id = 'org-xyz'`
- **WHEN** `await query_knowledge_base(body, authorized, ...)`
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
  EXISTENTE (`tests/unit/observability/test_pipeline_span.py:132`), **cuerpo modificado** (lista de
  áreas en vez de un string)

#### Scenario: ningún atributo del span lleva un id de colección

- **GIVEN** el fixture `span_exporter` activo y un alcance autorizado cuyas carpetas resuelven a
  colecciones de ids conocidos
- **WHEN** `await query_knowledge_base(...)`
- **THEN** ningún valor de ningún atributo del span `rag.pipeline` contiene uno de esos ids
- _Verificación pytest:_ `test_query_router_span_never_carries_a_collection_id` — **a crear**
  (`tests/unit/observability/test_pipeline_span.py`)

#### Scenario: una repregunta degradada emite sólo las entradas disponibles

- **GIVEN** una repregunta cuyo alcance persistido es `[area-abc:toda, area-def:{C}]` y cuyo usuario
  perdió `area-abc` entera
- **WHEN** `await query_knowledge_base(...)`
- **THEN** `span.attributes['scope.area_ids'] == ('area-def',)`, `scope.reauthorized` es `True` y
  `span.attributes['scope.unavailable_count'] == 1`
- _Verificación pytest:_ `test_query_router_span_emits_only_the_available_entries_on_a_degraded_follow_up` — **a crear**

#### Scenario: un rechazo por revocación marca el span

- **GIVEN** una repregunta cuyo alcance persistido no conserva ninguna parte disponible
- **WHEN** `await query_knowledge_base(...)` y el handler responde el 403 de revocación
- **THEN** el span `rag.pipeline` lleva `scope.revoked == True` y estado de error
- _Verificación pytest:_ `test_query_router_span_marks_a_scope_revocation` — **a crear**

#### Scenario: en modo General el span no emite scope.area_ids, y tampoco lo emite en None

Control del anterior. El SDK de OTel NO lanza ante un `None`: loguea `Invalid type NoneType for
attribute` y **descarta** el atributo, así que `'scope.area_ids' NOT IN span.attributes` es verdadero
**con la guarda y sin ella** y una verificación escrita contra los atributos NO PUEDE FALLAR. Por eso
lo normativo acá es la **llamada**: `set_attribute` MUST NOT invocarse con las claves
`scope.area_ids`, `scope.entry_count` ni `scope.area_id` en modo General.

- **GIVEN** el fixture `span_exporter` activo y `uc.execute` mockeado con resultado válido
- **AND** un alcance autorizado General
- **WHEN** `await query_knowledge_base(...)`
- **THEN** `span.attributes['scope.kind'] == 'general'`
- **AND** `set_attribute` NO fue invocado con las claves `'scope.area_ids'`, `'scope.entry_count'` ni `'scope.area_id'` (ésta es la aserción que discrimina; la de abajo no)
- **AND** `'scope.area_ids'` NO está en `span.attributes` — se conserva como documentación de la forma observable, NO como guarda: es verdadera con la implementación correcta y con la incorrecta
- **AND** el handler retornó sin lanzar excepción
- _Verificación pytest:_ `test_query_router_omits_scope_area_ids_in_general_mode` — **reapuntado**
  desde `test_query_router_omits_scope_area_id_in_general_mode` (`tests/unit/observability/test_pipeline_span.py:253`)

#### Scenario: rag.faithfulness_score NO se setea en el span (diferido, RAGAS offline)

- **GIVEN** el fixture `span_exporter` activo
- **AND** `uc.execute` mockeado con resultado válido
- **WHEN** `await query_knowledge_base(...)`
- **THEN** `'rag.faithfulness_score'` NO está en `span.attributes`
- _Verificacion pytest:_ `test_query_router_does_not_emit_faithfulness_score` — test EXISTENTE, sin cambios

#### Scenario: span rag.pipeline también se emite en validate.py, y ahí project.id NO cambia

Este escenario se conserva **verbatim en su propiedad**: `POST /validate/test-case` no está en el
alcance de este cambio, su body sigue teniendo `project_id`, y su span sigue emitiendo `project.id`.
Se explicita el `AND` final para que el retiro de `project.id` en `/query` no se lea como un retiro
global del atributo.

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
- **AND** `uc.execute` mockeado
- **WHEN** `await query_knowledge_base(...)`
- **THEN** retorna `QueryResponse` válido sin lanzar excepción
- _Verificacion pytest:_ `test_query_router_works_without_tracer_provider` — test EXISTENTE, sin cambios
