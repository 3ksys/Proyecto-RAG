# Delta for personal-projects

Base: `openspec/specs/personal-projects/spec.md`. Cambio: `rebrand-tekiio-ui`. Frame Figma
`2392:16824`; medidas en `openspec/changes/rebrand-tekiio-ui/exploration.md` ("Proyectos").

Ningún requirement vigente norma la grilla ni la card de proyecto, así que este delta solo agrega.
El orden ("Ordenar por"), el fijado, el gate de "Nuevo proyecto" y el menú de la card no cambian.

- **ADDED** `pantalla-de-proyectos-contrato-visual-del-rebrand`.

## ADDED Requirements

### Requirement: pantalla-de-proyectos-contrato-visual-del-rebrand

La pantalla de Proyectos MUST renderizar el título en `headline-md` display, el select "Ordenar por"
existente y el botón "Nuevo proyecto" con el par Secondary. Las cards MUST disponerse en una grilla
de **4 columnas** en el ancho de escritorio, con menos columnas en anchos menores. Cada card MUST
ser Surface con borde de 1px On Secondary y radio 12, título en `title-lg` display, el ícono
`push_pin` solo cuando el proyecto está fijado, el menú `more_vert` y la fecha en body-lg color
Outline.

#### Scenario: la grilla usa 4 columnas en escritorio

- **GIVEN** la pantalla con 5 proyectos
- **WHEN** renderiza
- **THEN** el contenedor de la grilla declara 4 columnas en su breakpoint de escritorio y menos en
  los menores
- _Verificación vitest:_ `test_projects_grid_uses_four_columns_on_desktop` — **a crear**

#### Scenario: el pin aparece solo en proyectos fijados

- **GIVEN** un proyecto fijado y otro no
- **WHEN** la grilla renderiza
- **THEN** solo la card del fijado contiene el ícono `push_pin`
- _Verificación vitest:_ `test_project_card_shows_pin_only_when_pinned` — **a crear**
