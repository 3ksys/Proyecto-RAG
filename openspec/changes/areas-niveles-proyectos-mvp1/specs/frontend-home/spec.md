
# Delta: frontend-home

> **Cambio:** `areas-niveles-proyectos-mvp1`, Bloque C (regresiones de Home/sidebar).
>
> El Home (Figma `1868:2726`) fue **rediseñado**: saludo + tarjeta `General` + una tarjeta por
> Área con badge "Tu área", en vez de la grilla de cards de módulo (Agente de Soporte / Asistente
> de Proyecto) que `figma-shell-home-migration` migró. Ese rediseño obsoleta tres de los cinco
> requirements de la spec base.
>
> **Hallazgo adicional, encontrado al re-grepear esta capability mientras se escribía este
> bloque:** `module-visibility-role-scoped` (base) exige derivar visibilidad de
> `org_admin`/`project_manager`/`analyst`/`qa`/`viewer` — el enum `Role` que `rbac-authorization`
> retira en este mismo cambio. Ningún delta anterior había tocado `frontend-home`, así que esta
> capability quedaba con un MUST que ya no puede satisfacerse: la octava instancia de la clase
> MUST-colgado que `CLAUDE.md` cuenta. El rediseño de Home la reemplaza de raíz, así que se resuelve
> acá, no con un delta aparte.
>
> **Secciones NO normativas:** ninguna.

## REMOVED Requirements

### Requirement: module-visibility-role-scoped

(Reason: deriva visibilidad del enum `Role` de 5 valores, retirado por `rbac-authorization` en
este mismo cambio. Y el concepto que gateaba —qué **módulo** ve cada rol— deja de aplicar: el Home
nuevo no lista módulos, lista `General` más una tarjeta por Área del conjunto de accesos resuelto
del sujeto, que es un eje distinto (`level-access-grants`), sin ninguna noción de rol.)

(Migration: lo reemplaza `home-cards-son-general-y-una-por-area`, en este mismo delta. Los tests
citados no tienen destino individual — ver `Destino de cada test citado`.)

---

## MODIFIED Requirements

### Requirement: home-greeting-and-module-grid → home-greeting-and-scope-cards

> **Renombrado.** El requirement ya no describe una "grilla de módulos": describe una fila de
> tarjetas de scope de consulta (`General` + Áreas). El saludo, el subtítulo y el centrado del
> bloque se conservan intactos — lo que cambia es qué hay debajo del saludo.

La pantalla de inicio MUST seguir renderizando el titular de saludo de dos líneas que interpola el
nombre de display del usuario autenticado (`¡Hola, [user]!` / `¿Qué necesitás hacer hoy?`) y el
subtítulo, sin cambios respecto de la base. Debajo, MUST renderizar una fila de tarjetas de scope
— ver `home-cards-son-general-y-una-por-area` — en vez de la grilla de cards de módulo.
(Previously: el subtítulo era "Elegí un módulo para empezar" y la fila de abajo era una grilla de
cards de módulo, `1885:21495`.)

#### Scenario: el saludo interpola el nombre del usuario autenticado

- **GIVEN** un usuario autenticado con nombre de display "Mara"
- **WHEN** la pantalla de inicio renderiza
- **THEN** el titular dice "¡Hola, Mara!" seguido de "¿Qué necesitás hacer hoy?"
- _Verificación vitest:_ `test_home_greeting_interpolates_authenticated_user_name` — test EXISTENTE,
  sin cambios

#### Scenario: sin nombre, el saludo usa el local part del email, nunca la dirección completa

- **GIVEN** una sesión sin `name`, con `email: "sbenitez@mobeats.io"`
- **WHEN** se deriva el nombre de display
- **THEN** resuelve a `"sbenitez"`, no a `"sbenitez@mobeats.io"`
- _Verificación vitest:_ `test_display_name_email_fallback_strips_domain (D2): local part only, never the full address` (`displayName.test.ts`) — test EXISTENTE, sin cambios

#### Scenario: el centrado del bloque se verifica por inspección de diff, no por test automatizado

- **GIVEN** que `jsdom` no calcula layout real
- **WHEN** se revisa el diff de `HomeClient.tsx`
- **THEN** se confirma el centrado horizontal y vertical — sin aserción de vitest posible
- _Verificación:_ documentado explícitamente, sin cambios respecto de la base

---

### Requirement: module-card-navigates-to-chat → area-card-navigates-to-chat-with-scope-preselected

> **Reescrito.** Las cards dejan de navegar todas al mismo `/chat` genérico: cada una preselecciona
> el scope de la consulta que abre.

La tarjeta `General` MUST navegar a `/chat?new=1&scope=general`. Cada tarjeta de Área MUST navegar
a `/chat?new=1&scope=area&area_id={id}`. La primera pregunta que el usuario haga en esa pestaña
MUST usar el scope preseleccionado sin que el usuario tenga que volver a elegirlo — mismo
`scope_kind`/`area_id` que `QueryRequest` ya transporta (`api-endpoints §post-query`,
`chat-query`). El contenido de cada card MUST centrarse y llevar la misma afordancia de flecha al
pie que la base ya fijaba; el chip de icono sigue siendo el cuadrado redondeado oscuro
(`rounded-xl bg-secondary text-secondary-foreground`) — ningún token nuevo.
(Previously: ambas cards de módulo navegaban a `/chat` sin ningún parámetro de scope, en un lote
donde el destino todavía no distinguía módulos.)

#### Scenario: activar la tarjeta General navega con el scope general preseleccionado

- **GIVEN** la pantalla de inicio con la tarjeta `General` renderizada
- **WHEN** se hace clic o se la activa por teclado
- **THEN** la aplicación navega a `/chat?new=1&scope=general`
- _Verificación vitest:_ `test_general_card_navigates_to_chat_with_scope_general` — **a crear**

#### Scenario: activar una tarjeta de Área navega con esa área preseleccionada

- **GIVEN** una tarjeta de Área `Tecnología` (id `a-1`)
- **WHEN** se la activa
- **THEN** la aplicación navega a `/chat?new=1&scope=area&area_id=a-1`
- _Verificación vitest:_ `test_area_card_navigates_to_chat_with_its_area_preselected` — **a crear**

#### Scenario: la primera pregunta de la pestaña usa el scope preseleccionado sin reelegirlo

- **GIVEN** una pestaña abierta desde una tarjeta de Área
- **WHEN** el usuario hace su primera pregunta sin tocar ningún selector de scope
- **THEN** el `POST /query` resultante lleva `scope_kind: "area"` y el `area_id` de esa tarjeta
- _Verificación vitest:_ `test_first_query_from_a_scoped_card_carries_the_preselected_scope` —
  **a crear**

#### Scenario: cada card conserva la afordancia de flecha y el chip cuadrado

- **GIVEN** la fila de tarjetas de scope renderizada
- **WHEN** se inspecciona cada una
- **THEN** cada una lleva `data-testid="module-card-arrow"` y el chip
  `rounded-xl bg-secondary text-secondary-foreground`
- _Verificación vitest:_ hereda `renders a right-arrow affordance` y el par de contraste
  `secondary-foreground / secondary is >= 4.5:1`, sin cambios

---

## ADDED Requirements

### Requirement: home-cards-son-general-y-una-por-area

Debajo del saludo, la pantalla de inicio MUST renderizar exactamente **una** tarjeta `General` más
**una** tarjeta por cada área del conjunto de accesos resuelto del sujeto (`AreaAccess[]`,
`level-access-grants §la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad`) — nunca una
tarjeta por área que el sujeto no pueda consultar, y nunca menos de una por área concedida. La
tarjeta cuyo elemento trae `is_own_area: true` MUST llevar el badge "Tu área"; ninguna otra
tarjeta lo lleva. Con el conjunto vacío (un Miembro recién asignado, sin ningún acceso todavía),
MUST renderizar únicamente la tarjeta `General` — nunca cero tarjetas ni un estado de error: modo
General siempre está disponible (UC-A5) y responde 0 chunks sin error cuando no hay nada que leer.

#### Scenario: la fila trae exactamente una tarjeta por área concedida, más General

- **GIVEN** un sujeto con acceso resuelto a `Tecnología` y a `Marketing`
- **WHEN** la pantalla de inicio renderiza
- **THEN** existen exactamente 3 tarjetas: `General`, `Tecnología` y `Marketing` — ni más ni menos
- _Verificación vitest:_ `test_home_renders_one_card_per_resolved_area_plus_general` — comparte
  propiedad con `test_home_cards_exact_one_per_granted_area_plus_general`
  (`HomeClient.test.tsx`)

#### Scenario: un área sin acceso NO tiene tarjeta, aunque exista en la organización

Control negativo del anterior: sin él, una implementación que liste TODAS las áreas de la
organización (`GET /areas`, gateado a un permiso distinto) pasaría el escenario de arriba con datos
de prueba que coinciden por casualidad.

- **GIVEN** una organización con 5 áreas, y un sujeto con acceso resuelto solo a 2 de ellas
- **WHEN** la pantalla de inicio renderiza
- **THEN** existen exactamente 3 tarjetas (`General` + 2), y las otras 3 áreas de la organización
  NO tienen tarjeta
- _Verificación vitest:_ `test_home_does_not_render_a_card_for_an_area_without_access` — comparte
  propiedad con `test_home_area_without_access_has_no_card` (`HomeClient.test.tsx`)

#### Scenario: la tarjeta del área propia lleva el badge "Tu área", y ninguna otra lo lleva

- **GIVEN** un sujeto cuyo elemento de `Tecnología` trae `is_own_area: true` y el de `Marketing`
  trae `is_own_area: false`
- **WHEN** la pantalla de inicio renderiza
- **THEN** la tarjeta `Tecnología` lleva el badge "Tu área"
- **AND** ninguna otra tarjeta —ni `Marketing` ni `General`— lo lleva
- _Verificación vitest:_ `test_home_badges_only_the_subjects_own_area_card` — comparte propiedad
  con `test_home_own_area_card_has_tu_area_badge_and_only_that_one` (`HomeClient.test.tsx`)

#### Scenario: un sujeto sin ningún acceso todavía ve solo la tarjeta General

- **GIVEN** un sujeto recién asignado, con `area_access: []`
- **WHEN** la pantalla de inicio renderiza
- **THEN** existe exactamente 1 tarjeta, `General`, sin badge
- **AND** NO se renderiza ningún estado de error
- _Verificación vitest:_ `test_home_with_empty_access_renders_only_the_general_card` — **a crear**

#### Scenario: un Admin ve una tarjeta por cada área de la organización, sin ninguna badgeada

- **GIVEN** un Admin con acceso por default a las 5 áreas de la organización
- **WHEN** la pantalla de inicio renderiza
- **THEN** existen 6 tarjetas (`General` + 5), y ninguna lleva el badge "Tu área"
- _Verificación vitest:_ `test_home_admin_sees_every_area_card_none_badged` — comparte propiedad
  con `test_home_admin_sees_org_wide_with_no_badge` (`HomeClient.test.tsx`) y con
  `test_me_response_admin_has_no_own_area` (`level-access-grants`)

---

## Destino de cada test citado (NO normativo)

| Test citado | Destino |
|---|---|
| `test_visible_modules_filters_by_can_do_anywhere_for_zero_one_and_many_memberships` | **Retirado.** Verificaba visibilidad por rol PRD; el eje que reemplaza es el acceso resuelto por Área, sin ningún rol involucrado |
| `test_empty_module_list_renders_explicit_empty_state` | **Retirado.** El estado vacío de módulos no existe más: siempre hay al menos la tarjeta `General` |
| `test_greeting_subtitle_reflects_empty_module_set` | **Retirado.** El subtítulo del saludo no cambia según el conteo de tarjetas en este rediseño |
| `test_module_card_navigates_to_chat` | **Reemplazado** por `test_general_card_navigates_to_chat_with_scope_general` y `test_area_card_navigates_to_chat_with_its_area_preselected` |
| `renders a right-arrow affordance` / el par de contraste secondary | **Heredados sin cambios** — mismo chip, misma afordancia, ninguna tarjeta nueva introduce token |
| `test_avatar_uses_secondary_container_pair` | **Sin cambios** — el avatar sigue reutilizando el mismo par que el chip de tarjeta, ahora tarjeta de scope en vez de tarjeta de módulo; el par de tokens no cambia |
