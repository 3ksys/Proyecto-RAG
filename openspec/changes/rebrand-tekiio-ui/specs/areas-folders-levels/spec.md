# Delta for areas-folders-levels

Base: `openspec/specs/areas-folders-levels/spec.md`. Cambio: `rebrand-tekiio-ui`. Frames Figma
`2411:33336` (lista), `2422:45947` y `2413:35248` (detalle); medidas en
`openspec/changes/rebrand-tekiio-ui/exploration.md` ("Áreas list", "Area detail").

Ningún requirement vigente de esta capability norma la presentación de la lista ni del detalle
(sus menciones a `AreasList`/`AreaDetail` son citas de test de orden, borrado y permisos), así que
este delta solo agrega. El orden por columna, el borrado y los gates de permiso no cambian.

- **ADDED** `lista-de-areas-contrato-visual-del-rebrand`, `detalle-de-area-contrato-visual-del-rebrand`.

## ADDED Requirements

### Requirement: lista-de-areas-contrato-visual-del-rebrand

La lista de áreas MUST renderizar el título en `headline-md` display y el subtítulo 16 Medium; una
barra de filtros con búsqueda outlined con ícono leading, el select "Estado de conexión" con label
flotante y el botón "Nueva área" con fondo Secondary y texto On Secondary; y la tabla dentro de un
contenedor Surface de radio 8 con sombra. El estado de conexión de cada fila MUST mostrarse como un
punto de 6px más el texto 14 Medium, **ambos del mismo color**: Success con 3/3 carpetas vinculadas,
Warning con 1 o 2, Error con 0.

**Fuera de este requirement (decisión del 2026-10-01):** la lista de áreas no tiene paginación hoy y
este cambio no la agrega. Figma la dibuja, pero es funcionalidad nueva, no presentación; queda como
seguimiento (`tasks.md` → "Out of scope").

#### Scenario: el estado de conexión se colorea por cantidad de carpetas vinculadas

- **GIVEN** tres áreas con 3, 2 y 0 carpetas vinculadas
- **WHEN** la lista renderiza
- **THEN** el punto y el texto de cada fila llevan Success, Warning y Error respectivamente
- **AND** en cada fila el punto y el texto comparten el mismo token de color
- _Verificación vitest:_ `test_areas_list_connection_status_colors_by_linked_folder_count` (`AreasList.test.tsx`) — **a crear**

#### Scenario: Nueva área usa el par Secondary

- **GIVEN** un usuario con permiso para crear áreas
- **WHEN** la lista renderiza
- **THEN** el botón "Nueva área" lleva `bg-accent`/`text-accent-foreground` (rol Secondary)
- _Verificación vitest:_ `test_new_area_button_uses_secondary_pair` — **a crear**

### Requirement: detalle-de-area-contrato-visual-del-rebrand

El detalle de área MUST renderizar un botón de texto "Volver a áreas" (ícono `arrow_back`, color
Secondary), el título en `headline-md` display y dos contenedores Surface de radio 8: Carpetas y
Subáreas. Cada una de las 3 cards de carpeta MUST llevar la state layer Outline al 8% como fondo, radio
8 y sombra; su badge MUST decir `Vinculada` (Success Container / On Success Container) o
`Pendiente` (Warning Container / On Warning Container). Cada card MUST mostrar una línea de
descripción en 14 Regular On Surface con copy **fijo por nivel de sensibilidad** (no es un dato del
área; vive en `messages/{es,en}.json`, decisión del 2026-10-01):

| Nivel | Copy (es) |
|---|---|
| Público interno | Documentación que puede consultar cualquier persona de Tekiio, sin restricciones dentro de la empresa. |
| Restringido | Información sensible del área, visible solo para roles con acceso habilitado, por ej. datos de clientes, propuestas o configuraciones internas. |
| Confidencial | Información crítica o de alto riesgo si se filtra, por ej. contratos, datos financieros o información legal. Acceso limitado al nivel más alto del área. |

Una carpeta vinculada MUST ofrecer
`Cambiar` como botón outlined de ancho completo en On Primary Container; una no vinculada MUST
ofrecer `Vincular carpeta` con fondo Primary y texto On Primary. Subáreas MUST ofrecer "Agregar
subárea" como botón de texto Primary y filas de 52px. Los modales de vincular/editar y sus mensajes
de rechazo (`api-endpoints`) no cambian.

**Fuera de este requirement (decisión del 2026-10-01):** el control de borrado de subárea que dibuja
Figma no existe hoy en el frontend y este cambio no lo agrega: es una acción destructiva gateada por
permiso, no presentación. El backend ya expone `DELETE /subareas/{subarea_id}`
(`apps/backend/src/mobeats_kb/api/routers/areas.py:945`); falta solo el lado del frontend. Queda como
seguimiento (`tasks.md` → "Out of scope").

#### Scenario: el badge y la acción dependen de si la carpeta está vinculada

- **GIVEN** un área con una carpeta vinculada y dos sin vincular
- **WHEN** el detalle renderiza
- **THEN** la vinculada muestra `Vinculada` y `Cambiar`, y las otras dos `Pendiente` y `Vincular carpeta`
- _Verificación vitest:_ `test_area_detail_folder_card_badge_and_action_follow_link_state` (`AreaDetail.test.tsx`) — **a crear**

#### Scenario: cada card muestra el copy fijo de su nivel de sensibilidad

- **GIVEN** un área con sus tres carpetas (Público interno, Restringido, Confidencial)
- **WHEN** el detalle renderiza
- **THEN** cada card muestra el copy de su nivel, en 14 Regular On Surface
- **AND** el copy sale de `messages/{es,en}.json`, con las mismas claves en los dos idiomas
- _Verificación vitest:_ `test_area_detail_folder_cards_show_the_fixed_description_per_sensitivity_level` (`AreaDetail.test.tsx`) — **a crear**

#### Scenario: los badges usan los pares de contenedor

- **GIVEN** el mismo detalle
- **WHEN** se inspeccionan los badges
- **THEN** `Vinculada` lleva el par Success Container y `Pendiente` el par Warning Container
- _Verificación vitest:_ `test_area_detail_badges_use_container_token_pairs` — **a crear**. Los
  contenedores son los valores ajustados por WCAG (`#0e6b52`, `#7a5600`), no los de Figma
  (`frontend-design-system §rebrand-pares-on-color-cumplen-contraste`).
