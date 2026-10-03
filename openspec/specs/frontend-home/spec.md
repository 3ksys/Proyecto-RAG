# Especificación frontend-home

> **Producido al archivar.** Esta spec proviene enteramente del delta de `figma-shell-home-migration`.
>
> **Convención de encabezados:** una spec principal no es un delta, así que la distinción
> `ADDED` / `MODIFIED` deja de tener sentido una vez integrada — todo requirement que sobrevive es
> simplemente un requirement. El encabezado `## ADDED Requirements` del delta se colapsa
> en un único **`## Requirements`**.
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Renombro 2**: `home-greeting-and-module-grid` -> `home-greeting-and-scope-cards`; `module-card-navigates-to-chat` -> `area-card-navigates-to-chat-with-scope-preselected`. **Modifico 2**: `home-greeting-and-scope-cards`, `area-card-navigates-to-chat-with-scope-preselected`. **Agrego 1**: `home-cards-son-general-y-una-por-area`. **Removio 1** (con Reason y Migration en el delta): `module-visibility-role-scoped`.
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/frontend-home/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad | Aporte |
|---|---|---|---|
| `figma-shell-home-migration` | base | design.md — Decisiones 4-5; tareas Fase 7-8 | 5 `ADDED` |
| | | **Total** | **5 requirements** |

### Mapa requirement → origen

| # | Requirement | Origen final | Resolución |
|---|---|---|---|
| 1 | `root-route-renders-inicio` | `openspec/changes/figma-shell-home-migration/specs/frontend-home/spec.md:11` | intacto |
| 2 | `home-greeting-and-scope-cards` | ídem:43 | intacto |
| 3 | `module-visibility-role-scoped` | ídem:78 | intacto |
| 4 | `area-card-navigates-to-chat-with-scope-preselected` | ídem:128 | intacto |
| 5 | `avatar-reuses-module-card-chip-pair` | ídem:163 | intacto |

### Metadatos heredados de `figma-shell-home-migration`

| Campo | Valor |
|-------|-------|
| Capability | `frontend-home` |
| Change | `figma-shell-home-migration` |
| Fuente de diseño | Figma `1868:2726` (layout general), `1885:21495` (cards de módulo) |
| Decisiones resueltas | Decisión 4 (pantalla de inicio como lanzador de módulos, no redirect a `/chat`); Decisión 5 (reutilización de par Secondary Container para avatar y chip de módulo — consistencia visual) |
| Archivos afectados | `app/(app)/page.tsx` (nuevo, renderiza inicio); `app/page.tsx` (eliminado — evita colisión de rutas, habilita AuthGuard); `components/organisms/HomeClient.tsx` (nuevo, integración store → visibleModules → contenido); `components/molecules/GreetingHeader.tsx` (nuevo, saludo con nombre interpolado); `components/molecules/ModuleCardList.tsx` (nuevo, lista de cards); `components/atoms/ModuleCard.tsx` (nuevo, card de módulo con chip + flecha); `lib/navigation/modules.ts` (nuevo, registro + `visibleModules`); `lib/auth/displayName.ts` (nuevo, derivación de nombre); `lib/auth/roleLabel.ts` (nuevo, mapeo de 5 roles a etiquetas); `lib/auth/useCan.ts` (actualización: `canDoAnywhere` + `useCanAnywhere`); `lib/auth/oidc.ts` (actualización: redirect a `/` en lugar de `/chat`) |
| Depende de | `frontend-design-system` (tokens M3, escala tipográfica); `frontend-app-shell` (shell = navbar + sidebar) |
| Habilita | lotes #2-#5 (usarán esta pantalla como punto de entrada para flujos de módulos específicos) |
| Decisiones de producto | El nombre de display usa el LOCAL PART del email (antes del `@`) cuando no hay `name`, nunca la dirección completa — corrige duplicidad de identidad en menú. Aterrizaje post-login a `/` en lugar de `/chat` — los dos módulos de este lote salen de aquí. |
| Modo testing | **Strict TDD — Vitest + React Testing Library** — mocks de stores (authStore, projectStore), router (next/navigation), selector puro de módulos (`visibleModules`), RBAC sin dependencias de backend |

---

## Nota de testing

Esta capability define la pantalla de aterrizaje autenticada. Los tests DEBEN:

- Verificar que `/` sin autenticación redirige a `/login` (frontera AuthGuard).
- Renderizar con un sujeto que tenga los permisos nombrados de ambos módulos y verificar que los
  dos se muestran. **El eje ya no es el rol**: `visibleModules(registry, claims)`
  (`lib/navigation/modules.ts:106`) delega en `canDo` por `permission_key`, y el enum de 5 roles
  del PRD §3.1 se retiró con `role_grants` (PR2b).
- Fallar cerrado: un sujeto **sin ninguno de esos permisos** muestra cero cards de módulo, no
  "renderizar todo de todas formas". **La propiedad de fail-closed sobrevive intacta al cambio de
  eje** — lo único que cambió es qué se mira para decidir.
- Mostrar un estado vacío explícito cuando no hay módulos visibles (con `role="status"`), no solo una pantalla en blanco.
- Verificar que el saludo interpola el nombre y el footer invita a elegir un módulo (o trata el caso vacío si no hay módulos).
- No verificar centrado/geometría mediante assertion — esos detalles son de diff, no comportamiento testeable en jsdom.
- Verificar que la navegación desde una card de módulo va a `/chat` (por ahora; los lotes #2/#3 cambiarán esto por cada módulo).

Runner:
```
npm run test -- root-layout home-page GreetingHeader ModuleCardList ModuleCard modules displayName roleLabel
npm run test:e2e -- shell-and-home unauthenticated
```

---

## Requirements

### Requirement: root-route-renders-inicio

La pantalla `inicio` (Figma `1868:2726`) MUST servirse desde `app/(app)/page.tsx` —
DENTRO del grupo de rutas `(app)` — y `app/page.tsx` MUST eliminarse en el mismo commit.
El borrado no es estético: dos páginas resolviendo a `/` es error de build en Next.

**La ubicación es la frontera de seguridad, no un detalle de organización.** `app/page.tsx`
vivía FUERA del grupo `(app)`, así que nunca pasaba por el `AuthGuard` montado en
`app/(app)/layout.tsx`, pese a que su propio comentario afirmaba lo contrario. Era
inofensivo mientras solo hacía `redirect("/chat")` — la ruta destino sí está protegida —
pero habría expuesto `/` en el momento en que renderizara contenido real. Mover el archivo
dentro del grupo es lo que pone `/` detrás del guard por primera vez, y por eso el
requisito nombra la ubicación y no solo el contenido.

En consecuencia, las visitas no autenticadas a `/` MUST redirigir a `/login`. Esa garantía
es NUEVA en este cambio; antes no existía para `/`.

#### Scenario: la visita autenticada a / renderiza la pantalla de inicio

- GIVEN un usuario autenticado
- WHEN navega a `/`
- THEN el titular de inicio y las cards de módulo renderizan desde `app/(app)/page.tsx`,
  y `app/page.tsx` ya no existe
- _Verificacion vitest:_ `test_root_route_renders_inicio_not_redirect`

#### Scenario: la visita no autenticada a / sigue redirigiendo a /login

- GIVEN un usuario no autenticado (`authStore.status !== 'authed'`)
- WHEN navega a `/`
- THEN `AuthGuard` redirige a `/login`, sin cambios respecto del comportamiento actual
- _Verificacion vitest:_ `test_unauthenticated_root_visit_redirects_to_login`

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

### Requirement: module-card-navigates-to-chat → area-card-navigates-to-chat-with-scope-preselected

> **Reescrito.** Las cards dejan de navegar todas al mismo `/chat` genérico: cada una preselecciona
> el scope de la consulta que abre.

La tarjeta `General` MUST navegar a `/chat?new=1&scope=general`. Cada tarjeta de Área MUST navegar
a `/chat?new=1&scope=area&area_id={id}`. Esas URLs MUST NOT cambiar con la selección múltiple: la URL
lleva sólo el área de entrada (P9). La primera pregunta que el usuario haga en esa pestaña MUST usar
el alcance preseleccionado sin que el usuario tenga que volver a elegirlo —General para la tarjeta
`General`, o **una** entrada de área completa sobre el área de la tarjeta (`api-endpoints
§post-query`, `chat-query`)—, salvo que antes de preguntar el usuario sume o quite áreas o carpetas
en el selector, en cuyo caso viaja la selección vigente (`chat-query
§selector-area-de-consulta-en-una-consulta-nueva`). El selector "Área de consulta" del chat MUST
mostrar el alcance de la tarjeta como elegido al llegar. Activar una tarjeta MUST dejar la selección
en el alcance de esa tarjeta aunque la URL de destino coincida con la actual (`chat-query
§la-seleccion-de-una-consulta-nueva-se-reinicia-por-intencion-de-navegacion`). Cada card MUST llevar
la afordancia de flecha **al final de la fila** (trailing). Solo la tarjeta `General` MUST llevar el
chip de ícono: un cuadrado redondeado (radio 12) pintado con la state layer del rol Secondary al
16% (`bg-accent/16` o equivalente de token), con el ícono de búsqueda. Las tarjetas de Área MUST
NOT llevar chip.
(Previously: la primera pregunta MUST usar el mismo `scope_kind`/`area_id` que `QueryRequest`
transportaba —un único área— y no se podía sumar nada antes de preguntar; no se normaba el reinicio
sobre la misma URL. Antes, el contenido de cada card se centraba con la flecha al pie, y toda card
llevaba el chip `rounded-xl bg-secondary text-secondary-foreground`.)

#### Scenario: activar la tarjeta General navega con el scope general preseleccionado

- **GIVEN** la pantalla de inicio con la tarjeta `General` renderizada
- **WHEN** se hace clic o se la activa por teclado
- **THEN** la aplicación navega a `/chat?new=1&scope=general`
- _Verificación vitest:_ `test_general_card_navigates_to_chat_with_scope_general`

#### Scenario: activar una tarjeta de Área navega con esa área preseleccionada

- **GIVEN** una tarjeta de Área `Tecnología` (id `a-1`)
- **WHEN** se la activa
- **THEN** la aplicación navega a `/chat?new=1&scope=area&area_id=a-1`
- _Verificación vitest:_ `test_area_card_navigates_to_chat_with_its_area_preselected`

#### Scenario: la primera pregunta de la pestaña usa el scope preseleccionado sin reelegirlo

- **GIVEN** una pestaña abierta desde una tarjeta de Área `a-1`
- **WHEN** el usuario hace su primera pregunta sin tocar ningún selector
- **THEN** el `POST /query` resultante lleva una selección de exactamente una entrada: `a-1` como
  área completa
- _Verificación vitest:_ `test_first_query_from_a_scoped_card_carries_the_preselected_scope` —
  **a crear**

#### Scenario: la URL de una tarjeta no cambia al sumar áreas

- **GIVEN** una pestaña abierta desde la tarjeta `a-1`
- **WHEN** el usuario suma el área `a-2` en el selector
- **THEN** la URL sigue siendo `/chat?new=1&scope=area&area_id=a-1`
- _Verificación vitest:_ `test_home_card_url_stays_on_the_entry_area_after_adding_areas` — **a crear**

#### Scenario: toda card lleva la flecha trailing y solo General lleva el chip

- **GIVEN** la fila de tarjetas de scope con `General` y dos áreas
- **WHEN** se inspecciona cada una
- **THEN** las tres llevan `data-testid="module-card-arrow"` como último hijo de la fila
- **AND** solo `General` contiene el chip de ícono, y su fondo es la state layer de Secondary al 16%
- _Verificación vitest:_ `test_scope_cards_have_trailing_arrow_and_only_general_has_icon_tile` —
  **a crear**; reemplaza la herencia de `renders a right-arrow affordance` y del chip
  `bg-secondary`

### Requirement: avatar-reuses-module-card-chip-pair

El avatar del menú de usuario MUST ser un círculo de 36px con fondo del rol Secondary Container
(`bg-secondary`) e iniciales en el color Secondary (`text-secondary-foreground`), 14 Semibold. El
par de clases no cambia respecto de la base; cambian sus valores (`#1f3331` / `#a8bebb`). El avatar
MUST NOT volver al círculo claro relleno (`bg-accent`/`text-accent-foreground`). Se especifica el
PAR de tokens, no el hex: contraste medido en `token-contrast.test.ts`
(`secondary-foreground / secondary is >= 4.5:1`, ≈6.8:1 con los valores nuevos).
(Previously: el avatar reutilizaba el MISMO par que el chip de icono de la card de módulo; con el
rebrand la card ya no tiene ese chip, así que el acople se retira y el par queda fijado por sí mismo.)

#### Scenario: el avatar usa el par Secondary Container, no el círculo claro

- **GIVEN** el menú de usuario cerrado (avatar visible)
- **WHEN** se inspecciona su clase
- **THEN** contiene `bg-secondary`/`text-secondary-foreground` y NO `bg-accent`/`text-accent-foreground`
- _Verificación vitest:_ `test_avatar_uses_secondary_container_pair: bg-secondary/text-secondary-foreground, not the previous light bg-accent fill` (`UserMenuClient.test.tsx`) — EXISTENTE

#### Scenario: el par del avatar cumple contraste con los valores nuevos

- **GIVEN** `globals.css` después del rebrand
- **WHEN** se computa `secondary-foreground / secondary`
- **THEN** es ≥4.5:1
- _Verificación vitest:_ `secondary-foreground / secondary is >= 4.5:1` (`token-contrast.test.ts`) — EXISTENTE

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
- _Verificación vitest:_ `test_home_cards_exact_one_per_granted_area_plus_general`
  (`HomeClient.test.tsx`) — comparte propiedad con
  `test_home_renders_one_card_per_resolved_area_plus_general`

#### Scenario: un área sin acceso NO tiene tarjeta, aunque exista en la organización

Control negativo del anterior: sin él, una implementación que liste TODAS las áreas de la
organización (`GET /areas`, gateado a un permiso distinto) pasaría el escenario de arriba con datos
de prueba que coinciden por casualidad.

- **GIVEN** una organización con 5 áreas, y un sujeto con acceso resuelto solo a 2 de ellas
- **WHEN** la pantalla de inicio renderiza
- **THEN** existen exactamente 3 tarjetas (`General` + 2), y las otras 3 áreas de la organización
  NO tienen tarjeta
- _Verificación vitest:_ `test_home_area_without_access_has_no_card` (`HomeClient.test.tsx`) —
  comparte propiedad con `test_home_does_not_render_a_card_for_an_area_without_access`

#### Scenario: la tarjeta del área propia lleva el badge "Tu área", y ninguna otra lo lleva

- **GIVEN** un sujeto cuyo elemento de `Tecnología` trae `is_own_area: true` y el de `Marketing`
  trae `is_own_area: false`
- **WHEN** la pantalla de inicio renderiza
- **THEN** la tarjeta `Tecnología` lleva el badge "Tu área"
- **AND** ninguna otra tarjeta —ni `Marketing` ni `General`— lo lleva
- _Verificación vitest:_ `test_home_own_area_card_has_tu_area_badge_and_only_that_one`
  (`HomeClient.test.tsx`) — comparte propiedad con `test_home_badges_only_the_subjects_own_area_card`

#### Scenario: un sujeto sin ningún acceso todavía ve solo la tarjeta General

- **GIVEN** un sujeto recién asignado, con `area_access: []`
- **WHEN** la pantalla de inicio renderiza
- **THEN** existe exactamente 1 tarjeta, `General`, sin badge
- **AND** NO se renderiza ningún estado de error
- _Verificación vitest:_ `test_home_with_empty_access_renders_only_the_general_card`

#### Scenario: un Admin ve una tarjeta por cada área de la organización, sin ninguna badgeada

- **GIVEN** un Admin con acceso por default a las 5 áreas de la organización
- **WHEN** la pantalla de inicio renderiza
- **THEN** existen 6 tarjetas (`General` + 5), y ninguna lleva el badge "Tu área"
- _Verificación vitest:_ `test_home_admin_sees_org_wide_with_no_badge` (`HomeClient.test.tsx`) —
  comparte propiedad con `test_home_admin_sees_every_area_card_none_badged` y con
  `test_me_response_admin_has_no_own_area` (`level-access-grants`)

### Requirement: home-contrato-visual-del-rebrand

La pantalla de inicio MUST renderizar, debajo del saludo (headline-lg display de dos líneas, con el
subtítulo en `title-lg` display regular), una grilla de 3 columnas en la que la tarjeta `General`
**ocupa las 3 columnas**. La tarjeta `General` MUST llevar fondo On Secondary Fixed, borde de 1,5px
en On Primary, título en `title-lg` display y la descripción en `title-md`/body. Cada tarjeta de Área
MUST ser horizontal (título + flecha), con fondo Surface y borde de 1px en On Secondary. La tarjeta
del área propia (`is_own_area: true`) MUST llevar borde de 1px en On Primary Container y el chip
"Tu área" con la state layer de On Primary Container al 16% y texto On Primary Container. El texto
del chip MUST ser exactamente `Tu área` (el `Tú area` de Figma es un error de copy).

#### Scenario: General ocupa la fila completa

- **GIVEN** un sujeto con dos áreas concedidas
- **WHEN** la pantalla renderiza
- **THEN** la tarjeta `General` lleva la clase de span de 3 columnas y las de Área no
- _Verificación vitest:_ `test_general_card_spans_the_full_grid_row` — **a crear**

#### Scenario: la tarjeta del área propia lleva borde y chip On Primary Container

- **GIVEN** una tarjeta con `is_own_area: true` y otra con `false`
- **WHEN** se inspeccionan
- **THEN** solo la primera lleva el borde On Primary Container y el chip con texto exacto `Tu área`
- **AND** ningún nodo contiene `Tú area`
- _Verificación vitest:_ `test_own_area_card_has_on_primary_container_border_and_tu_area_chip` — **a crear**

#### Scenario: la geometría se verifica por inspección visual

- **GIVEN** que `jsdom` no calcula layout
- **WHEN** se compara la pantalla con el frame `1868:2726`
- **THEN** columnas de 400px, gap 32 y el centrado vertical coinciden
- _Verificación:_ QA visual documentada en la fase de verify; sin aserción de vitest posible
