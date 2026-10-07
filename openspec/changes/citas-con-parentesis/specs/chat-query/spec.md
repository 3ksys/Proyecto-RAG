# Delta for chat-query

Base: `openspec/specs/chat-query/spec.md`. Fuente: brief del orquestador del 2026-10-07 (carril
Chico). Ningún requirement vigente normaba qué marcadores reconoce `renderAnswerWithCitations`
(`lib/citations.ts`): solo lo decía su docstring y `render-answer-citations.test.ts`. Se agrega
como requirement porque ahora es la mitad frontend de un contrato con el generator
(`rag-graph §generator-grounding-estricto-cita-fuentes`).

**Por qué hay red de paréntesis aunque el backend se arregle:** las respuestas ya persistidas en
conversaciones contienen `(source: X)`. Sin la red, reabrir una conversación vieja sigue mostrando
texto crudo. Con ella, el usuario no pierde nada: un paréntesis que NO resuelve queda como hoy
(texto), y uno que resuelve nombra un documento de esa misma respuesta.

## ADDED Requirements

### Requirement: las-citas-inline-aceptan-corchetes-y-parentesis-resueltos

`renderAnswerWithCitations(answer, sources)` MUST reconocer como cita inline:

| Forma | Palabra clave (sin distinguir mayúsculas, espacios tolerados) | Si X resuelve | Si X no resuelve |
|---|---|---|---|
| Corchetes `[kw: X]` | `source`, `source_url` | chip `cite` con el índice del grupo | se **descarta** (como hoy) |
| Paréntesis `(kw: X)` | `source`, `source_url`, `fuente` | chip `cite` con el índice del grupo | queda **como texto**, intacto |

"Resuelve" significa que `X` identifica un grupo de `groupSources(sources)` con las reglas de
resolución vigentes. Un `X` vacío o compuesto solo por espacios MUST NOT resolver nunca, en ninguna
de las dos formas. En la forma con paréntesis, `X` MAY contener un nivel de paréntesis balanceados
(p. ej. `informe (1).pdf`), y el marcador termina en el paréntesis que cierra al de apertura. El
comportamiento de los corchetes MUST NOT cambiar salvo por la regla de `X` vacío.

#### Scenario: el marcador exacto que emite el generator se vuelve chip (contrato, lado frontend)

- **GIVEN** `sources=[{source_url:'Copia_de_PRIMERO_PASOS_TEKIIO.pdf', chunk_index:0}]`
- **WHEN** se parsea `"Paso uno [source: Copia_de_PRIMERO_PASOS_TEKIIO.pdf]."`
- **THEN** los segmentos son `text "Paso uno "`, `cite 1`, `text "."`
- _Verificación vitest:_ `test_parses_the_exact_marker_the_generator_is_told_to_emit` (`render-answer-citations.test.ts`) — **a crear**. Contraparte backend: `test_system_prompt_states_the_exact_citation_marker_the_frontend_parses`

#### Scenario: un paréntesis que resuelve se vuelve chip

- **GIVEN** una fuente `Copia_de_PRIMERO_PASOS_TEKIIO.pdf`
- **WHEN** se parsea `"Paso uno (KW: Copia_de_PRIMERO_PASOS_TEKIIO.pdf)."` para KW en `source`, `source_url`, `fuente`
- **THEN** los segmentos son `text "Paso uno "`, `cite 1`, `text "."`
- _Verificación vitest:_ `test_parenthesized_marker_that_resolves_becomes_a_cite` (`it.each`) — **a crear**

#### Scenario: un paréntesis que no resuelve queda como texto

- **GIVEN** una fuente `a.pdf`
- **WHEN** se parsea `"Ver el manual (fuente: el manual del proveedor) y [source: ghost.pdf]."`
- **THEN** el texto `(fuente: el manual del proveedor)` aparece intacto en un segmento `text`
- **AND** el corchete `[source: ghost.pdf]` se descarta, como hoy, y no hay ningún `cite`
- _Verificación vitest:_ `test_unresolved_parenthesized_marker_stays_as_plain_text` — **a crear**

#### Scenario: un X vacío nunca resuelve

- **GIVEN** una fuente `a.pdf`
- **WHEN** se parsea cada uno de `"x [source: ] y"`, `"x [source:    ] y"`, `"x (source: ) y"`
- **THEN** ningún resultado contiene un segmento `cite`
- _Verificación vitest:_ `test_empty_marker_value_never_resolves` (`it.each`) — **a crear**

#### Scenario: un nombre con paréntesis se consume entero

- **GIVEN** una fuente `informe (1).pdf`
- **WHEN** se parsea `"Dato (source: informe (1).pdf)."`
- **THEN** los segmentos son `text "Dato "`, `cite 1`, `text "."`, sin `.pdf)` residual
- _Verificación vitest:_ `test_parenthesized_marker_with_balanced_parentheses_in_the_name` — **a crear**

#### Scenario: reabrir una respuesta persistida con paréntesis muestra el chip

- **GIVEN** un `MessageBubble` con `answer="Primero, instalá la app (source: a.pdf)."`, una fuente `a.pdf` y `onOpenSources`
- **WHEN** se renderiza
- **THEN** existe `cite-chip-1` y el texto del DOM no contiene `(source:`
- _Verificación vitest:_ `test_persisted_answer_with_parenthesized_source_renders_a_chip` (`MessageBubble-citations.test.tsx`) — **a crear**

#### Scenario: los corchetes siguen como hoy

- **GIVEN** los casos existentes de `render-answer-citations.test.ts`
- **WHEN** se corren sin modificar
- **THEN** todos pasan (incluido el descarte de un corchete no resuelto)
- _Verificación vitest:_ `test_unmatched_marker_dropped`, `test_source_url_variant_matched`, `test_spaces_tolerant_marker` — EXISTENTES, sin cambios
