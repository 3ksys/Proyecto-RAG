# Delta for sources-management

Base: `openspec/specs/sources-management/spec.md`. Este delta **sólo agrega** un requirement de copy.
Ningún requirement existente cambia: el barrido sobre ese spec no encontró **ninguna** cláusula que
norme los textos de estado vacío de `SourcesPanel` —hoy viven sólo en el código—, así que no hay
bloque que copiar. La conducta de `/sources` no se toca.

## ADDED Requirements

### Requirement: la-copy-de-estados-vacios-de-fuentes-dice-coleccion

Los textos de estado vacío de la pantalla de fuentes MUST decir **colección**, no **proyecto**. Son
dos, los dos en `SourcesPanel`:

| Estado | Hoy | Debe decir |
|---|---|---|
| sin colección seleccionada | "Seleccioná un proyecto para ver sus fuentes." | colección |
| colección sin fuentes | "No hay fuentes ingresadas aún para este proyecto." | colección |

Es la misma deriva de nomenclatura del renombre ADR-040 que el delta de `chat-query` corrige en el
selector: el componente, el hook, el store, el endpoint y el modelo de respuesta ya dicen colección,
y sólo la copy visible quedó atrás.

**La conducta MUST NOT cambiar.** `/sources` sigue pidiendo una colección antes de llamar a la API
—el endpoint está anidado bajo `/collections/{collection_id}/sources` y exige membresía, así que ahí
la colección seleccionada sí decide qué se pide—, y `/sources` **MUST** seguir ofreciendo el conjunto
resuelto **completo**, sin el filtro por carpeta vinculada que norma la bitácora: una colección sin
carpeta de Drive es una colección legítima a la que se le van a cargar fuentes.

El control positivo de alcance que ya vive en `chat-query`
—`§las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`, scenario *"`/sources` sigue
pidiendo un proyecto"*— MUST seguir verde con la copy nueva: su propiedad es que el prompt **existe**,
no cuál es su cadena.

#### Scenario: sin colección seleccionada, fuentes pide elegir una colección

- **GIVEN** la pantalla de fuentes sin colección activa
- **WHEN** se renderiza
- **THEN** el prompt nombra colección y no contiene "proyecto"
- **AND** no se emite ninguna petición de fuentes
- _Verificación vitest:_ `test_sources_page_prompt_says_collection_and_still_skips_the_request` — **a crear**
  (reemplaza la aserción literal de `sources-page.test.tsx:213`, que busca la cadena vieja exacta y
  quedaría roja. La segunda mitad es el control anti-vacuidad: sin ella, borrar el prompt entero
  haría pasar el test)

#### Scenario: una colección sin fuentes lo dice nombrando colección

- **GIVEN** una colección activa cuyo listado devuelve cero fuentes
- **WHEN** se renderiza el panel
- **THEN** el mensaje nombra colección y no contiene "proyecto"
- _Verificación vitest:_ `test_sources_panel_empty_message_says_collection` — **a crear**
  (hoy `SourcesPanel.test.tsx:152` afirma `/no hay fuentes ingresadas/i`, que matchea con la copy
  vieja y con la nueva: ese test **no puede fallar** por este cambio, así que hace falta uno que sí)
