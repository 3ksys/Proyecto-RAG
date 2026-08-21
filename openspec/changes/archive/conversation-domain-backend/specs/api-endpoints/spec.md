# Delta for api-endpoints

> **Origen:** `openspec/changes/conversation-domain-backend/proposal.md` (D2, D3, §HTTP contract).
> **Requirement tocado:** `post-query`, hoy en `openspec/specs/api-endpoints/spec.md:177`.
> **Bloque completo copiado y editado**, no un parche: al archivar, este `MODIFIED` REEMPLAZA el
> requirement entero en la spec principal, así que un bloque parcial perdería escenarios.
> **Modo testing:** Strict TDD — `cd apps/backend && uv run pytest -v`.

## MODIFIED Requirements

### Requirement: post-query

`POST /query` MUST validar el payload (`question`, `project_id`, `top_k`, y ahora
`conversation_id` **opcional**), autorizar con `Action.READ`, y retornar HTTP 200 con
`QueryResponse`.

**Entrada.** `conversation_id` MUST ser opcional y, cuando viene, MUST ser un UUID válido; un valor
mal formado MUST responder 422 en `application/problem+json`. Ausente ⇒ la conversación **nace con
esta pregunta** y el endpoint devuelve su id (D2: **no hay `POST /conversations`**, para no elegir
entre un endpoint `Action.WRITE` que dejaría al `viewer` sin conversaciones y un segundo
endpoint READ-que-escribe, y para no producir conversaciones fantasma sin turnos). Presente ⇒ el
turno se agrega a esa conversación. Un `conversation_id` invisible bajo RLS —de otro dueño o
inexistente— MUST responder **404, no 403** (ver `conversacion-invisible-por-rls-responde-404-no-403`
en `conversation-endpoints`); un `project_id` fuera de `claims.project_ids` sigue respondiendo **403**
por `proyecto-invisible-retorna-403`, sin cambio.

**Salida.** `QueryResponse` MUST agregar `conversation_id` y `message_id`, los dos UUID en formato
string generados por el servidor. MUST seguir emitiendo `answer`, `sources`, `status`, `usage` y
**los dos** campos de confianza: `confidence` **y** `retrieval_agreement`. `confidence` está
deprecado pero **no se puede dejar de emitir** — `api/schemas/query.py:84-103` documenta la cadena
de fallo exacta (el campo ausente llega como `undefined` a una pestaña ya abierta, la guarda
`confidence !== null` es verdadera y `confidence.toFixed(2)` revienta) y
`apps/frontend/tests/unit/ChatPanel.test.tsx` la fija.

**El endpoint conserva `Action.READ` aunque ahora escriba (D3), y eso es una decisión declarada, no
una omisión.** La fila que se escribe es el turno propio de quien pregunta: un efecto colateral de
una acción que ya está autorizado a ejecutar. Promoverlo a `Action.WRITE` le negaría al `viewer` la
posibilidad de consultar, una regresión real de producto fijada por escenario en
`query-answering` (`POST /query con rol viewer retorna 200`). La frontera real de la escritura la
impone RLS por `owner_sub`, no el código de aplicación. MUST evaluarse como decisión por la lente de
review.

(Previamente: `POST /query` declaraba el payload `(question, project_id, top_k)` sin
`conversation_id`, no devolvía identificadores de conversación ni de turno, y el requirement fijaba
como contrato de 200 la forma stub de B3 `{"answer": null, "sources": [], "status":
"not_implemented_until_b5"}`.)

> **Reconciliado con design §2.1 (B3.2) — nota histórica, se conserva:** campo `question` (no
> `query_text`); respuesta con `status: "not_implemented_until_b5"` (no `job_id: null`). El status
> explícito le dio a B6 una forma estable contra la cual desarrollar.
>
> **Reconciliación con el árbol vigente (este cambio):** la forma stub de B3 ya **no** es lo que el
> endpoint responde — `query-answering` la reemplazó por completo
> (`stub-not-implemented-reemplazado`, `contrato-completo-post-query-json-schema`) y el handler real
> devuelve `status: "ok"`. `not_implemented_until_b5` sobrevive únicamente como **default del modelo
> Pydantic** (`test_endpoint_schemas.py:113-119`, `test_query_schema.py:41-44`), nunca como
> respuesta del endpoint. Este delta no podía agregar campos a una forma que el requirement
> describía mal sin arrastrar la contradicción, así que la corrige explícitamente en vez de
> heredarla en silencio.

#### Scenario: POST /query con rol READ retorna 200 con el contrato ampliado

- **GIVEN** un JWT con rol `viewer` en `proj-1` (viewer puede leer)
- **AND** body `{"question": "¿qué es X?", "project_id": "proj-1"}` sin `conversation_id`
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 200 con `status: "ok"`
- **AND** el body contiene `answer`, `sources`, `confidence`, `retrieval_agreement`,
  `conversation_id` y `message_id`
- **AND** `conversation_id` y `message_id` son UUID en formato string
- _Verificación pytest:_ `test_post_query_returns_200_with_conversation_and_message_ids`

#### Scenario: POST /query sin auth retorna 401

- **GIVEN** una request sin token
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 401 problem+json
- _Verificación pytest (existente, sin renombrar):_ `test_post_query_no_auth_returns_401`

#### Scenario: POST /query sin conversation_id crea la conversación y devuelve su id

- **GIVEN** un JWT válido y ninguna conversación previa del solicitante en `proj-1`
- **WHEN** se hace `POST /query` sin `conversation_id`
- **THEN** HTTP 200 con `conversation_id` y `message_id`
- **AND** `GET /projects/proj-1/conversations` devuelve exactamente una conversación, con ese `id`,
  `message_count == 1` y el título derivado de la pregunta
- _Verificación pytest:_ `test_post_query_without_conversation_id_creates_one_and_returns_ids`

#### Scenario: POST /query con conversation_id agrega el turno a la misma conversación

- **GIVEN** una conversación propia creada por un `POST /query` anterior
- **WHEN** se hace un segundo `POST /query` con ese `conversation_id`
- **THEN** HTTP 200 y el `conversation_id` devuelto es el mismo
- **AND** el `message_id` devuelto es distinto del anterior
- **AND** el detalle de la conversación devuelve dos turnos con `turn_index` 0 y 1
- _Verificación pytest:_ `test_post_query_with_conversation_id_appends_turn_to_same_conversation`

#### Scenario: POST /query con conversation_id de otro dueño retorna 404 y no escribe nada

- **GIVEN** dos personas de la misma organización y una conversación del dueño B
- **WHEN** el dueño A hace `POST /query` con el `conversation_id` de B
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** no se creó ninguna conversación nueva para A
- **AND** la conversación de B no ganó ningún turno
- _Verificación pytest:_ `test_post_query_with_foreign_conversation_id_returns_404_and_writes_nothing`

#### Scenario: POST /query con conversation_id mal formado retorna 422

- **GIVEN** un JWT válido
- **WHEN** se hace `POST /query` con `conversation_id` que no es un UUID
- **THEN** HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_query_with_malformed_conversation_id_returns_422`

#### Scenario: un viewer conserva la consulta y por lo tanto puede tener conversaciones

- **GIVEN** un JWT con rol `viewer` en `proj-1`
- **WHEN** se hace `POST /query` sin `conversation_id`
- **THEN** HTTP 200 (D3: el endpoint escribe pero sigue autorizando con `Action.READ`)
- **AND** la conversación creada le pertenece y aparece en su listado
- _Verificación pytest:_ `test_post_query_with_viewer_role_persists_its_own_turn`

#### Scenario: la respuesta conserva los dos campos de confianza junto a los ids nuevos

- **GIVEN** un pipeline RAG que produce `confidence = 0.78`
- **WHEN** se hace `POST /query`
- **THEN** el body trae `confidence == 0.78` y `retrieval_agreement == 0.78`
- **AND** además `conversation_id` y `message_id`
- _Verificación pytest:_ `test_post_query_keeps_confidence_and_retrieval_agreement_with_conversation_ids`
