# Delta para query-answering

| Campo | Valor |
|---|---|
| Capability | `query-answering` |
| Change | `followup-cited-sources` |
| Origen | OpenProject #55742 |

## MODIFIED Requirements

### Requirement: el-historial-del-hilo-respeta-d8-y-saltea-turnos-fallidos

En una repregunta, el orquestador MUST leer en T0 los últimos `history_turns` turnos **visibles**
para el lector (default 3), ordenados por `turn_index` ascendente, aplicando en la **misma** consulta
SQL: pertenencia a la conversación, `answer IS NOT NULL` y el predicado único de visibilidad de D8
contra `readable = authorized.profile.collection_ids` (el conjunto legible del perfil, **no** el
conjunto de retrieval de la conversación) —
`conversation-endpoints §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`. El
filtro MUST aplicarse **antes** del límite: son los últimos N **visibles**, no los últimos N filtrados.
Un turno oculto para el lector o fallido MUST NOT llegar a la reescritura ni al prompt del generador.

Cada respuesta del historial MUST truncarse a `history_answer_max_chars` caracteres (default 2000) y
MUST llevar los marcadores de cita `[source: …]` eliminados antes de entrar a cualquier prompt. Un
turno cuya respuesta queda **vacía o sólo con espacios** después de eso MUST omitirse: entraría como un
mensaje `assistant` vacío, que Anthropic y Bedrock rechazan, y como el turno sigue en el hilo, cada
repregunta posterior fallaría igual. Cada turno del historial MUST llevar su procedencia persistida
(`source_collection_ids`), que el generador suma a la del turno nuevo
(`conversation-persistence §cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`); un turno
omitido no llegó al prompt y su procedencia MUST NOT sumarse. Ningún prompt MUST llevar esa
procedencia.
Cada turno del historial MUST llevar también `cited_sources`: los nombres que su respuesta citaba,
extraídos de la respuesta persistida **antes** de quitar los marcadores y de truncar, con todas las
formas que se eliminan (`[source: X]`, `[source_url: X]` y las legadas `(source: X)` /
`(fuente: X)`, con un nivel de paréntesis balanceados en X). Cada nombre MUST ir sin espacios
alrededor y cortado a 200 caracteres; los vacíos MUST descartarse; los repetidos MUST aparecer una
sola vez, en el orden de su primera aparición; y MUST conservarse a lo sumo los primeros 10 por
turno. Un turno omitido por respuesta vacía sigue omitido. Esos nombres MUST entrar sólo al bloque
de historial del analyzer y MUST NOT entrar a los mensajes del generador: el generador no debe ver
una cita ausente de las fuentes del turno actual.
`history_turns = 0` MUST significar sin historial, sin reescritura y topología paralela. Una consulta
nueva (sin `conversation_id`) MUST NOT leer historial.

#### Scenario: un turno oculto por D8 nunca llega al prompt de reescritura ni al del generador

- **GIVEN** una conversación propia con tres turnos; el del medio cita `Marketing/C` y el lector perdió `(Marketing, C)`; su respuesta contiene el literal `SECRETO-MKT`
- **AND** un LLM falso que captura todo `system` y `messages` que recibe
- **WHEN** el dueño hace una repregunta
- **THEN** `SECRETO-MKT` no aparece en ninguna llamada al LLM (analyzer ni generador), y los dos turnos visibles sí
- _Verificación pytest (integración, frontera de seguridad, mutación obligatoria del predicado D8 en `list_history`):_ `test_a_d8_hidden_turn_never_reaches_the_rewrite_or_generator_prompt`

#### Scenario: los últimos N son los últimos visibles, no los últimos filtrados

- **GIVEN** cinco turnos con `turn_index` 0..4, donde 3 y 4 están ocultos, y `history_turns = 2`
- **WHEN** se lee el historial
- **THEN** vienen los turnos 1 y 2, en ese orden
- _Verificación pytest (integración):_ `test_history_limit_applies_after_the_visibility_filter`

#### Scenario: un turno fallido y una procedencia NULL no entran al historial

- **GIVEN** un turno con `answer = NULL` y otro con `source_collection_ids IS NULL`
- **WHEN** se lee el historial
- **THEN** ninguno de los dos está
- _Verificación pytest (integración, mutación obligatoria de `answer IS NOT NULL`):_ `test_history_skips_failed_and_null_provenance_turns`

#### Scenario: el historial de otra conversación nunca se lee

- **GIVEN** dos conversaciones propias y una del dueño B
- **WHEN** se lee el historial de la conversación propia C1
- **THEN** sólo vienen turnos de C1; los de C2 y los de B no aparecen
- _Verificación pytest (integración, como rol `mobeats_app`):_ `test_history_is_scoped_to_the_conversation_and_owner`

#### Scenario: respuestas truncadas y sin marcadores de cita

- **GIVEN** un turno previo con una respuesta de 5000 caracteres que contiene `[source: a.pdf]`
- **WHEN** se arma el historial con el default
- **THEN** la respuesta entra al prompt con a lo sumo 2000 caracteres y sin el literal `[source: `
- _Verificación pytest (unit):_ `test_history_answers_are_truncated_and_stripped_of_citation_markers`

#### Scenario: una respuesta vacía tras quitar las citas no entra al historial

- **GIVEN** tres turnos previos: uno cuya respuesta es sólo `[source: a.pdf] [source: b.pdf]`, otro sólo espacios, y un tercero `Tres pasos [source: c.pdf]` con procedencia `{Y}`
- **WHEN** se arma el historial
- **THEN** contiene sólo el tercero, con respuesta `Tres pasos` y procedencia `{Y}`
- _Verificación pytest (unit):_ `test_history_skips_a_turn_whose_answer_is_empty_after_stripping_citations`

#### Scenario: cada turno del historial lleva su procedencia y ningún prompt la contiene

- **GIVEN** turnos previos con procedencias `{X}`, `{X, Y}` y `'{}'`
- **WHEN** se arma el historial y se renderiza para el analyzer y para el generador
- **THEN** cada turno lleva su procedencia, y ni el bloque del analyzer ni los mensajes del generador contienen un id de colección
- _Verificación pytest (unit):_ `test_history_carries_the_provenance_of_each_turn`, `test_no_prompt_builder_carries_the_history_provenance`

#### Scenario: history_turns en cero desactiva hilo y reescritura

- **GIVEN** `history_turns = 0` y una repregunta
- **WHEN** corre el turno
- **THEN** no se ejecuta la lectura de historial, el analyzer no recibe historial y el grafo usa la topología paralela
- _Verificación pytest (integración):_ `test_zero_history_turns_disables_history_and_rewrite`

#### Scenario: los nombres citados se extraen de todas las formas de marcador

- **GIVEN** una respuesta previa con `[source: a.pdf]`, `[SOURCE_URL : b.md]`, `(source: c.xlsx)` y `(fuente: informe (1).pdf)`
- **WHEN** se arma el historial
- **THEN** `cited_sources` es `("a.pdf", "b.md", "c.xlsx", "informe (1).pdf")` y la respuesta queda igual que antes, sin marcadores
- _Verificación pytest (unit):_ `test_history_extracts_cited_sources_from_every_marker_form`, `test_history_strips_every_marker_form_the_frontend_parses`

#### Scenario: los nombres citados se deduplican en orden de aparición

- **GIVEN** una respuesta que cita `b.pdf`, `a.pdf`, otra vez `b.pdf` con espacios, `a.pdf` en forma legada y un marcador vacío
- **WHEN** se arma el historial
- **THEN** `cited_sources` es `("b.pdf", "a.pdf")`
- _Verificación pytest (unit, mutación de la deduplicación):_ `test_history_cited_sources_are_deduplicated_in_first_appearance_order`

#### Scenario: los nombres citados tienen tope de cantidad y de largo

- **GIVEN** una respuesta que cita un nombre de 300 caracteres y 12 nombres distintos más
- **WHEN** se arma el historial
- **THEN** `cited_sources` tiene 10 nombres: el primero cortado a 200 caracteres y los 9 siguientes en orden
- _Verificación pytest (unit):_ `test_history_cited_sources_are_capped_in_count_and_length`

#### Scenario: los nombres citados salen de la respuesta sin truncar

- **GIVEN** una respuesta cuya única cita queda más allá de `history_answer_max_chars`
- **WHEN** se arma el historial
- **THEN** la respuesta entra truncada y `cited_sources` igual nombra ese documento
- _Verificación pytest (unit):_ `test_history_cited_sources_come_from_the_untruncated_answer`

#### Scenario: los nombres citados llegan al analyzer y nunca al generador

- **GIVEN** dos turnos previos que citan `lopez-hermanos.pdf` y `condiciones (2).pdf`
- **WHEN** se renderiza el historial para el analyzer y para el generador
- **THEN** el bloque del analyzer lista los nombres de cada turno en `cited_sources`, y ningún mensaje del generador contiene esos nombres
- _Verificación pytest (unit, mutación obligatoria: agregar los nombres a `history_messages`):_ `test_history_block_carries_cited_sources_but_history_messages_never_do`
