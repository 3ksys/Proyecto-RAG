# Delta: custom-spans-llm-rag

> **Cambio:** `areas-niveles-proyectos-mvp1`, **PR3 unidad 3.5** (modo General persistido).
>
> **Por qué esta capacidad también cambia.** `span-raiz-rag-pipeline-en-query-router` describe
> `POST /query` **normativamente**: dicta de qué campo del request sale un atributo de traza, con la
> palabra `NEVER` y el rótulo "invariante del contrato". La unidad 3.5 retira `body.project_id`, así
> que la cláusula queda nombrando un campo inexistente. Su escenario tiene test **vivo y verde**
> (`test_query_router_emits_rag_pipeline_span_with_project_and_org`,
> `tests/unit/observability/test_pipeline_span.py:132`), que asevera literalmente
> `span.attributes['project.id'] == 'proj-abc'`.
>
> Es la **tercera** capacidad que describe `/query` y la que ningún delta anterior grepeó. Sin este
> delta quedaría un MUST colgado más — van diez en este repo.
>
> **Secciones NO normativas de este delta:** `La decisión de observabilidad` y `Alcance`.

## La decisión de observabilidad: qué reemplaza a `project.id` (NO normativo)

**`project.id` no se renombra: se deja de emitir en `/query`, y entran dos atributos nuevos.**

Renombrarlo a un identificador de colección sería falso. Después de 3.5 un scope de Área abarca **N
carpetas**, y elegir una para llenar el atributo sería la **fila mentirosa** que ADR-040 rechaza y que
el delta de `query-answering` ya prohíbe para la conversación persistida. Un atributo de traza que
elige arbitrariamente uno de N no es telemetría: es una consulta de observabilidad que miente sin
avisar.

**Emitir el atributo ausente, y no `None`, ya es el idioma de este requirement.** La cláusula de
`rag.faithfulness_score` lo estableció: *"NO se setea en runtime … el atributo no se emite —
`set_attribute(key, None)` es inválido en OTel"*. `project.id` en `/query` sigue ese mismo precedente
interno.

Los dos atributos nuevos son `scope.kind` y `scope.area_id`, en la familia de `project.id`/`org.id`
—dimensiones de identidad del request— y no en la de `rag.*`, que son mediciones del pipeline.

**Por qué el invariante `NEVER del token/claims` sobrevive, y en qué cambia la fuente.** La razón del
invariante era que el atributo refleje **lo que el request pidió**, no lo que el token afirma. Esa
razón sobrevive intacta, y hay que decir con precisión de dónde sale el valor ahora: del
`AuthorizedScope` que devuelve `require_scope()`, que **no es el token ni es el body crudo**. Es el
scope **declarado en el body** después de haber sido resuelto y autorizado contra la base. O sea que
sigue siendo lo que el request pidió —nunca un claim del token— y además ahora está validado, que es
estrictamente más fuerte que antes, cuando `project.id` salía del body sin haber pasado por ninguna
verificación en el momento de setear el span.

`org.id` **no cambia**: sigue viniendo de `claims.org_id`, y su `NEVER del body` sigue siendo un
invariante de seguridad.

Escribirlo explícitamente es el punto: un atributo de traza que cambia de fuente sin que nadie lo
registre es exactamente cómo un dashboard empieza a mentir con todos los tests en verde.

## Sobre la cláusula del "schema congelado" (NO normativo)

El brief pregunta si coincido con la lectura del agente anterior —que *"MUST NOT cambiar el contrato
del endpoint `/query` (schema de request/response congelado — B7 es aditivo)"* restringe a B7 y no
congela `/query` para siempre—. **Coincido, y hay evidencia que va más allá de la lectura en
contexto:**

1. El paréntesis dice *"B7 es aditivo"*: la oración se está describiendo **a sí misma**, es decir, al
   alcance del cambio que la introdujo, no al futuro del endpoint.
2. El contrato de `/query` **ya cambió después de B7** y esta cláusula no lo bloqueó:
   `conversation-domain-backend` le agregó `conversation_id`, `message_id` y `retrieval_agreement`.
   Si la cláusula congelara el endpoint, ese cambio la habría violado y nadie lo notó. Una cláusula
   que ya fue atravesada sin objeción no es un freeze.
3. Las capacidades **dueñas** del contrato de `/query` son `api-endpoints §post-query` y
   `query-answering §contrato-completo-post-query-json-schema`. Esta capacidad es de observabilidad.

**Pero no la dejo verbatim.** Una oración que puede leerse como un freeze, viviendo al lado de la
cláusula que sí cambia, es una trampa para el próximo lector. El peligro que fija —*la observabilidad
no debe alterar el contrato del endpoint*— es real y sobrevive, así que se **reencuadra, no se borra**
(ADR-040 Enmienda 1 pto. 2): abajo queda con su sujeto explícito.

## Alcance: lo que este delta NO toca (NO normativo)

- **`validate.py` no cambia.** `POST /validate/test-case` conserva `project_id` en su body, así que su
  span sigue emitiendo `project.id` desde `body.project_id`. El escenario que lo cubre
  (`test_validate_router_emits_rag_pipeline_span`) se conserva **verbatim**. La cláusula del atributo
  pasa a ser condicional por handler, no global — y ése es el único motivo por el que el bloque
  `MODIFIED` de abajo no puede ser un simple reemplazo de una línea.
- **Los otros ocho requirements de esta capacidad no se tocan**: ningún span de nodo del grafo
  (`analyzer`, `retriever`, `reranker`, `generator`, `validator`), ni la pureza hexagonal, ni el ruteo
  condicional dependen de `body.project_id`.

---

## MODIFIED Requirements

### Requirement: span-raiz-rag-pipeline-en-query-router

`apps/backend/src/mobeats_kb/api/routers/query.py` MUST importar `from opentelemetry import trace` y
declarar `_tracer = trace.get_tracer("mobeats_kb.rag.pipeline")` a nivel módulo. El handler
`query_knowledge_base` MUST abrir un span `rag.pipeline` alrededor del bloque completo que incluye
`await uc.execute(...)`. El span MUST setear:

- `scope.kind` — string, `'area'` o `'general'`, **del `AuthorizedScope` que devolvió `require_scope()`**
- `scope.area_id` — string, **sólo cuando `scope.kind == 'area'`**, del mismo `AuthorizedScope`. Con
  `scope.kind == 'general'` el atributo **MUST NOT emitirse** (no se setea en `None`)
- `org.id` — string, de `claims.org_id` (NEVER del body — invariante de seguridad existente)
- `rag.chunks_retrieved` — int, `len(result.get("sources", []))` tras la ejecución del use case
- `rag.retrieval_latency_ms` — float, duración de `uc.execute()` en milisegundos medida con `time.perf_counter()`
- `rag.faithfulness_score` — **DIFERIDO: NO se setea en runtime** (RAGAS es offline-only en `eval/ragas_eval.py`; el atributo no se emite — `set_attribute(key, None)` es inválido en OTel — hasta que exista scoring en runtime; documentado en ADR-036 + "Known limitations" del CHANGELOG)

**`project.id` MUST NOT emitirse en el span de `/query`.** Después de este cambio un scope de Área
abarca N colecciones, así que no existe un identificador de colección único que el atributo pueda
nombrar sin elegir arbitrariamente uno de N. El atributo se **retira**, no se rellena con un valor
elegido: emitirlo con una colección cualquiera produciría telemetría falsa que ninguna suite puede
detectar. El precedente de emisión-ausente ya está fijado en este mismo requirement por
`rag.faithfulness_score`.

**El invariante de procedencia se conserva, con su fuente actualizada.** `scope.kind` y
`scope.area_id` MUST salir del `AuthorizedScope` —el scope **declarado en el request** y resuelto
contra la base— y **NEVER de un claim del token**. La razón del invariante original no cambia: el
atributo debe reflejar lo que el request pidió, no lo que el token afirma. La fuente sí cambia, y es
estrictamente más fuerte: el valor emitido ya pasó por la autorización, mientras que `body.project_id`
se seteaba sin verificar. (Previously: `project.id` — string, de `body.project_id`, con el mismo
rótulo de invariante.)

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

#### Scenario: query_knowledge_base emite span rag.pipeline con el scope de área y org.id

- **GIVEN** el fixture `span_exporter` activo
- **AND** el router con `uc.execute` mockeado para retornar `{ "sources": [s1, s2, s3], "answer": "resp", "confidence": 0.9, "is_valid": True }`
- **AND** un `AuthorizedScope` con `scope.kind = 'area'` y `area_id = 'area-abc'`, y `claims.org_id = 'org-xyz'`
- **WHEN** `await query_knowledge_base(body, authorized, ...)`
- **THEN** el span `rag.pipeline` está en `get_finished_spans()`
- **AND** `span.attributes['scope.kind'] == 'area'`
- **AND** `span.attributes['scope.area_id'] == 'area-abc'`
- **AND** `span.attributes['org.id'] == 'org-xyz'`
- **AND** `span.attributes['rag.chunks_retrieved'] == 3`
- **AND** `span.attributes['rag.retrieval_latency_ms']` es un float mayor o igual que 0
- **AND** `'project.id'` NO está en `span.attributes`
- _Verificación pytest:_ `test_query_router_emits_rag_pipeline_span_with_scope_and_org` —
  **reapuntado** desde `test_query_router_emits_rag_pipeline_span_with_project_and_org`
  (`tests/unit/observability/test_pipeline_span.py:132`). Se reapunta y no se borra: lo que fijaba
  —que el span raíz lleva la dimensión de identidad del request y la del tenant— sobrevive al cambio
  de eje

#### Scenario: en modo General el span no emite scope.area_id, y tampoco lo emite en None

Control del anterior. La justificación original decía que una implementación que seteara el atributo
en `None` "reventaría en runtime, porque OTel rechaza un valor `None`". **Es falso, y está medido**:
el SDK NO lanza — loguea `Invalid type NoneType for attribute 'scope.area_id' value` y **descarta**
el atributo.

La consecuencia cambia lo que este escenario tiene que exigir. Si el `None` se descarta solo,
entonces `'scope.area_id' NOT IN span.attributes` es verdadero **con la guarda y sin ella**, así que
una verificación escrita contra los atributos NO PUEDE FALLAR — la clase de test vacuo que este
ciclo ya midió tres veces. Por eso lo normativo acá es la **llamada**: `set_attribute` MUST NOT
invocarse con la clave `scope.area_id` en modo General. El defecto que eso atrapa es real aunque no
lance: un `None` seteado convierte cada consulta General en una línea de log de error y deja la
distinción entre las dos formas legales del scope a merced de que OTel la limpie por su cuenta.

- **GIVEN** el fixture `span_exporter` activo y `uc.execute` mockeado con resultado válido
- **AND** un `AuthorizedScope` con `scope.kind = 'general'`
- **WHEN** `await query_knowledge_base(...)`
- **THEN** `span.attributes['scope.kind'] == 'general'`
- **AND** `set_attribute` NO fue invocado con la clave `'scope.area_id'` (ésta es la aserción que discrimina; la de abajo no)
- **AND** `'scope.area_id'` NO está en `span.attributes` — se conserva como documentación de la forma observable, NO como guarda: es verdadera con la implementación correcta y con la incorrecta
- **AND** el handler retornó sin lanzar excepción
- _Verificación pytest:_ `test_query_router_omits_scope_area_id_in_general_mode` (`tests/unit/observability/test_pipeline_span.py:253`) — test EXISTENTE

#### Scenario: rag.faithfulness_score NO se setea en el span (diferido, RAGAS offline)

- **GIVEN** el fixture `span_exporter` activo
- **AND** `uc.execute` mockeado con resultado válido
- **WHEN** `await query_knowledge_base(...)`
- **THEN** `'rag.faithfulness_score'` NO está en `span.attributes`
- _Verificacion pytest:_ `test_query_router_does_not_emit_faithfulness_score` — test EXISTENTE, sin cambios

#### Scenario: span rag.pipeline también se emite en validate.py, y ahí project.id NO cambia

Este escenario se conserva **verbatim en su propiedad**: `POST /validate/test-case` no está en el
alcance de la unidad 3.5, su body sigue teniendo `project_id`, y su span sigue emitiendo `project.id`.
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
