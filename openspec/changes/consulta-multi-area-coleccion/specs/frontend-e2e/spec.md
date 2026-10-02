# Delta for frontend-e2e

Base: `openspec/specs/frontend-e2e/spec.md`. Cambio: `consulta-multi-area-coleccion` (carril
Grande). La propuesta (riesgo "Reset de selección invisible con `<Link>` a la misma URL") pide un e2e:
el defecto de "Nueva consulta" ya se reportó dos veces y sólo un navegador real lo reproduce, porque
depende de que un `<Link>` a la URL vigente no produzca navegación.

- **ADDED** `e2e-seleccion-multiple-y-reinicio-de-nueva-consulta`.

## ADDED Requirements

### Requirement: e2e-seleccion-multiple-y-reinicio-de-nueva-consulta

El suite E2E MUST cubrir, contra `tests/e2e/fixtures/mock-backend.ts`, el flujo de selección
múltiple de punta a punta: armar una selección mixta en una consulta nueva, verificar que el
`POST /query` la transporta como entradas por área y sensibilidad sin ningún id de colección, ver el
selector en solo lectura después de la primera respuesta, y reiniciar la selección con
`+ Nueva consulta` estando en la misma URL. El mock MUST devolver, para el listado y el detalle,
`scope_kind`, `scope_entries` / `scope.entries[].available` y `access_state` con la forma de
`conversation-endpoints`.

#### Scenario: una selección mixta viaja en el body y queda de solo lectura

- GIVEN `auth.loginAs('analyst', 'proj-1')` con `area_access` de dos áreas, y `/chat?new=1&scope=area&area_id=a-1`
- WHEN el usuario suma la carpeta `Confidencial` de `a-2`, pregunta y recibe la respuesta
- THEN el body interceptado de `POST /query` lleva `scope_kind: "selection"` y
  `entries: [{area_id: "a-1", sensitivities: null}, {area_id: "a-2", sensitivities: ["confidencial"]}]`,
  y ningún id de colección
- AND después de la respuesta el selector muestra `Tecnología + 1` y sus opciones no se pueden marcar
- _Verificacion playwright:_ `mixed_selection_travels_in_the_body_and_becomes_read_only`

#### Scenario: Nueva consulta sobre la misma URL reinicia la selección

- GIVEN `/chat?new=1` con dos áreas marcadas y ninguna pregunta enviada
- WHEN el usuario activa `+ Nueva consulta` en el sidebar
- THEN el selector muestra `Todas` y la siguiente pregunta viaja con `scope_kind: "general"`
- _Verificacion playwright:_ `new_query_link_on_the_same_url_resets_the_selection`

#### Scenario: un turno oculto se ve como aviso

- GIVEN el mock devuelve el detalle de `c-1` con un turno `hidden: true` entre dos visibles
- WHEN el usuario abre `/chat/c-1`
- THEN el turno del medio muestra "Contenido no disponible con tu acceso actual" y no muestra pregunta ni respuesta
- _Verificacion playwright:_ `hidden_turn_renders_the_access_notice`

#### Scenario: una conversación bloqueada se lista con su título y la marca

- GIVEN el mock devuelve en `GET /conversations` una fila con `access_state: "blocked"`
- WHEN el sidebar renderiza
- THEN la fila muestra su título original seguido de `(Conversación no disponible)`
- _Verificacion playwright:_ `blocked_conversation_is_listed_with_the_unavailable_marker`
