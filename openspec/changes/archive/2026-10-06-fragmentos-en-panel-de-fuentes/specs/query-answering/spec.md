# Delta for query-answering

Base: `openspec/specs/query-answering/spec.md`. Fuente: decisiones del usuario del 2026-10-06 (brief
del carril Medio) y `exploration.md`.

- **ADDED** `las-citas-transportan-el-texto-que-vio-el-modelo-y-se-persisten-tal-cual`.

**Sin MODIFIED, a propósito.** `execute-retorna-answer-sources-confidence` (`:117-118`) y
`contrato-completo-post-query-json-schema` (`:698`) exigen que cada cita contenga **al menos**
`source_url` y `chunk_index`; agregar `text` no contradice ningún MUST de esos bloques, y el MUST NOT
de identificadores de colección (`:700-702`) es justamente el que este delta refuerza. Copiarlos para
no cambiarlos sólo agrandaría la superficie de archivado.

## ADDED Requirements

### Requirement: las-citas-transportan-el-texto-que-vio-el-modelo-y-se-persisten-tal-cual

Cada elemento de `sources` de `QueryResponse` MUST llevar, además de `source_url` y `chunk_index`,
`text: str`: el texto exacto del fragmento que el modelo recibió para generar esa respuesta
(`rag-graph §generator-grounding-estricto-cita-fuentes`). El turno MUST persistir `sources` tal cual
en `conversation_messages.sources` (jsonb existente: sin DDL), y la lectura del turno (detalle de la
conversación, copia compartida) MUST devolverlo idéntico.

MUST NOT agregarse a `sources` ningún identificador interno (`chunk_id`, `source_id`,
`collection_id`) ni metadata de ruta o sensibilidad: `sources` viaja al cliente tal cual
(`conversation-persistence §cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`; documento de
requerimientos §7.1).

**Sin backfill.** Los turnos persistidos antes de este cambio MUST quedar sin `text` y leerse sin
modificación: reconstruir el texto por `(source_url, chunk_index)` es ambiguo entre colecciones y la
reingesta cambia el texto, así que mostraría algo que el modelo no vio.

**El acceso no cambia.** El texto vive dentro de `sources` y por lo tanto hereda, sin regla nueva, el
gate retroactivo vigente: un turno oculto para el lector anula `sources` entero en SQL
(`conversation-persistence` D8;
`conversation-sharing-area-level §una-conversacion-compartida-se-revoca-retroactivamente-en-cada-lectura`).
Este requirement no redefine ese gate.

#### Scenario: /query devuelve el texto de cada fragmento citado

- **GIVEN** un grafo que resuelve con `sources=[{"source_url": "a.pdf", "chunk_index": 2, "text": "Do, Mi, Sol"}]`
- **WHEN** se hace `POST /query`
- **THEN** el JSON de la respuesta trae `sources[0].text == "Do, Mi, Sol"` junto a `source_url` y `chunk_index`
- _Verificación pytest:_ `test_post_query_returns_fragment_text_in_sources` — **a crear**

#### Scenario: el turno persistido devuelve el texto tal cual al releer la conversación

- **GIVEN** un `POST /query` cuya respuesta cita un fragmento con texto multilínea y acentuado
- **WHEN** el mismo usuario lee el detalle de la conversación
- **THEN** el turno trae `sources` idéntico al de la respuesta original, `text` incluido
- _Verificación pytest (integración):_ `test_turn_sources_persist_fragment_text_verbatim` — **a crear**

#### Scenario: ni la respuesta ni el turno exponen ids internos en las citas

- **GIVEN** una respuesta cuyas citas provienen de chunks con `chunk_id` y `collection_id` conocidos
- **WHEN** se inspeccionan `QueryResponse.sources` y el `sources` del turno leído
- **THEN** cada cita tiene exactamente las claves `source_url`, `chunk_index` y `text`, y ningún valor es uno de esos ids
- _Verificación pytest (integración):_ `test_persisted_sources_carry_no_internal_ids` — **a crear**

#### Scenario: un turno anterior al cambio se lee sin texto y sin error

- **GIVEN** un turno persistido con `sources=[{"source_url": "a.pdf", "chunk_index": 1}]`
- **WHEN** se lee el detalle de la conversación
- **THEN** el turno trae ese `sources` sin modificar (sin clave `text`) y la lectura responde 200
- _Verificación pytest (integración):_ `test_a_legacy_turn_without_fragment_text_reads_back_unchanged` — **a crear**

#### Scenario: un turno oculto por el gate vigente no expone el texto

- **GIVEN** un turno cuyas citas vienen de una carpeta que el lector ya no puede leer (propio o compartido)
- **WHEN** el lector abre la conversación
- **THEN** el turno es un marcador oculto con `sources` nulo, así que ningún `text` sale de la base
- _Verificación pytest:_ `test_list_turns_sql_nulls_every_content_column_of_a_hidden_turn_in_sql`
  (`tests/unit/test_conversation_repository_port.py:879`) y
  `test_an_own_turn_citing_a_revoked_folder_is_hidden_on_read`,
  `test_shared_conversation_hides_turns_after_recipient_level_change` — tests EXISTENTES, sin cambios
  (la columna `sources` ya se anula entera)
