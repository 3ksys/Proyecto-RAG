# Delta for frontend-app-shell

## MODIFIED Requirements

### Requirement: sidebar-agente-de-soporte-variant-renders-conversation-list

Cuando la ruta activa está bajo `/chat`, `AppSidebarClient` MUST renderizar la variante
`tipo=Agente de Soporte` del sidebar: icon rail, separador vertical, panel con etiqueta "AGENTE DE
SOPORTE", control `+ Nueva consulta`, seguido por el historial por persona de `useConversations()`
llamado **sin argumentos**.

La lista MUST ser el historial general del usuario y MUST NOT estar filtrada por la colección
activa (`activeCollectionId`, antes `activeProjectId` del `projectStore`/`collectionStore`). Es el
lugar al que UC-P3/UC-P4 dicen que una conversación **vuelve** cuando sale de un proyecto personal —
esa referencia a UC-P3/UC-P4 es al agrupador personal y NO cambia con este rename.
(Previously: la lista se originaba de `useConversations(activeProjectId)` particionada por el
proyecto activo — cita histórica del defecto que este requirement ya arregló. El escenario de abajo
sí cambia: la aserción de "ningún segmento" comparaba contra `/projects/`, que deja de ser la ruta
de colección real.)

#### Scenario: la lista es el historial por persona, no la de la colección activa

- **GIVEN** un historial con conversaciones de dos áreas distintas y una de modo General
- **WHEN** el sidebar renderiza con una colección activa cualquiera
- **THEN** las tres filas están presentes, y ninguna request del sidebar lleva un segmento
  `/collections/`
- _Verificación vitest:_ `test_sidebar_renders_the_person_scoped_history_not_the_active_project_list`
  — aserción de segmento **a actualizar** en tasks (comparaba contra `/projects/`)

#### Scenario: cambiar de colección activa no cambia el historial

- **GIVEN** el sidebar montado y el historial resuelto
- **WHEN** la colección activa cambia
- **THEN** la lista mostrada es la misma, sin refetch keyeado por la colección nueva
- _Verificación vitest:_ `test_sidebar_history_is_unaffected_by_an_active_project_change` — **a
  renombrar** en tasks a `..._active_collection_change` (mismo cuerpo, mismo comportamiento)
