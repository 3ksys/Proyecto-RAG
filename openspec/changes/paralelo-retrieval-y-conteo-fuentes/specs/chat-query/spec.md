# Delta for chat-query

Base: `openspec/specs/chat-query/spec.md`. Fuente: brief del orquestador del 2026-10-07 (carril
Chico). Hoy el pill "Fundamentado en N fuentes" cuenta **fragmentos** (`sources.length`,
`pilLabel` en `MessageBubble.tsx`) mientras el panel numera **documentos** (`groupSources`,
`lib/citations.ts:178`, vía `SourceGroupList.tsx:183`): una respuesta con 10 fragmentos de 4
documentos dice "10 fuentes" y el panel muestra 4.

**Barrido de specs normativas** (grep sin truncar de `Fundamentado en` y `sources.length` en
`openspec/specs/`): `chat-query` :120, :703, :723, :1410 y :2239 solo nombran la etiqueta y no fijan
qué cuenta N; :2258-2259 ("una respuesta con 3 fuentes" → "Fundamentado en 3 fuentes") usa un
fixture de un fragmento por documento y sigue siendo cierto. Ninguno se modifica. El único
requirement cuya semántica de N cambia es
`support-agent-answer-experience §answer-sources-drawer-opens-without-new-fetch` (delta propio).

**¿Qué pierde el usuario?** El conteo de fragmentos deja de verse en el pill. Sigue visible, por
documento, en cada tarjeta del panel ("N fragmentos" / "1 fragmento", `SourceGroupList.tsx:107`).

**Fuera de alcance:** `ProjectAssistantAnsweredState` ("Fundamentado en 1 fuente" fijo, mock).

## ADDED Requirements

### Requirement: el-pill-de-fuentes-cuenta-documentos

El N de "Fundamentado en N fuentes" en `MessageBubble` MUST ser la cantidad de **grupos por
documento** de `sources`, calculada con la MISMA función de agrupación que usa el panel de fuentes
(`groupSources`, `lib/citations.ts`). MUST NOT reimplementar la agrupación ni contar
`sources.length`: dos implementaciones son las que permitieron que los dos conteos divergieran.
Con un solo grupo, el texto MUST ser exactamente "Fundamentado en 1 fuente" (singular); con más,
"Fundamentado en N fuentes". Sin fuentes el pill no se renderiza (sin cambios). El nombre accesible
del pill-botón (con `onOpenSources`) MUST llevar el mismo N.

#### Scenario: varios fragmentos por documento cuentan como un documento cada uno

- **GIVEN** `sources` con 10 fragmentos de 4 `source_url` distintos (3+3+3+1)
- **WHEN** se renderiza `MessageBubble`
- **THEN** el pill dice "Fundamentado en 4 fuentes" y no contiene "10"
- _Verificación vitest:_ `test_pill_counts_documents_not_fragments` (`MessageBubble-citations.test.tsx`) — **a crear**

#### Scenario: un solo documento con varios fragmentos usa singular

- **GIVEN** `sources` con 3 fragmentos del mismo `source_url`
- **WHEN** se renderiza `MessageBubble`
- **THEN** el texto del pill es exactamente "Fundamentado en 1 fuente" (no "1 fuentes", no "3 fuentes")
- _Verificación vitest:_ `test_pill_singular_when_all_fragments_come_from_one_document` — **a crear** (aserción exacta: el regex `/Fundamentado en 1 fuente/` de `test_pill_singular_one_fuente` también matchea "1 fuentes")

#### Scenario: el N del pill coincide con las tarjetas que se muestran

- **GIVEN** `sources` con varios fragmentos por documento y sin `onOpenSources` (tarjetas inline)
- **WHEN** se renderiza `MessageBubble`
- **THEN** la cantidad de `data-testid="source-group"` es igual al N del pill
- _Verificación vitest:_ `test_pill_count_matches_the_rendered_source_groups` — **a crear**

#### Scenario: los tests existentes con un fragmento por documento siguen verdes

- **GIVEN** los fixtures actuales (un fragmento por `source_url`)
- **WHEN** se corren contra el pill nuevo
- **THEN** pasan sin cambios — y por eso no verifican este contrato: con fragmentos = documentos, contar uno u otro da lo mismo
- _Verificación vitest:_ `test_pill_shown_when_sources_present`, `test_pill_singular_one_fuente` (`MessageBubble-citations.test.tsx`), `test_pill_becomes_a_button_and_calls_onOpenSources_when_provided`, `test_fundamentado_affordance_uses_secondary_color` (`MessageBubble.test.tsx`) — EXISTENTES, sin cambios
