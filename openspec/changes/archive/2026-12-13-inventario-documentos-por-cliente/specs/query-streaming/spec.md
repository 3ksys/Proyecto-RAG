# Delta: query-streaming

> **Change:** `inventario-documentos-por-cliente`. El inventario es un camino sin texto incremental:
> emite `meta` y `final`, igual que el rechazo por agregación (diseño D13). La gramática no cambia;
> solo se suma el camino a la enumeración.

## MODIFIED Requirements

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
- _Verificación pytest (integración):_ `test_query_stream_inventory_emits_meta_then_final` — **a crear**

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
