# Delta for frontend-app-shell

Base: `openspec/specs/frontend-app-shell/spec.md`. Cambio: `chat-markdown-y-desborde` (carril
Chico). Origen: QA del deploy de dev, 2026-10-01 — en una conversación cuya respuesta traía nombres
de archivo largos sin espacios, toda la página quedaba corrida ~95px a la derecha: el sidebar
recortado (del wordmark sólo se veía la "o") y el `<main>` empezando en x≈211 en vez de 309.

**Causa raíz.** La columna de contenido del shell (`app/(app)/layout.tsx`, `div.flex-1.flex-col`) es
un ítem de un flex en FILA, así que su ancho mínimo automático es su ancho min-content. Un solo token
irrompible de la página (un nombre de archivo, una línea de código, una tabla ancha) elevaba ese
min-content por encima del espacio que deja el sidebar de 309px; la columna no se encogía y el
**documento** desbordaba en horizontal. Que `<main>` sea `overflow-y-auto` no lo evita: un contenedor
de scroll informa igual el min-content de su contenido a su padre flex.

- **ADDED** `el-documento-nunca-desborda-en-horizontal`.

## ADDED Requirements

### Requirement: el-documento-nunca-desborda-en-horizontal

En toda ruta del shell `(app)` el **documento** MUST NOT ser más ancho que la ventana, sea cual sea el
contenido de la página. La columna de contenido del shell MUST llevar `min-w-0` (puede encogerse por
debajo del ancho de su contenido) y el `<main>` también; el contenido que no puede partirse MUST
scrollear dentro de su propio contenedor, no en el documento. MUST NOT usarse `overflow-x-hidden` en
`html`/`body` como solución: oculta el síntoma y recorta anillos de foco y tooltips. Ningún archivo
bajo `app/` ni `components/` MUST dimensionar contra el ancho de la ventana (`w-screen`, `100vw` y
variantes `dvw`/`svw`/`lvw`): `100vw` incluye el ancho de la barra de scroll vertical y es la causa
clásica de un desborde horizontal de página.

#### Scenario: la columna de contenido del shell puede encogerse

- **GIVEN** el shell autenticado con cualquier contenido
- **WHEN** se renderiza `app/(app)/layout.tsx`
- **THEN** la columna que contiene al `<main>` lleva `flex-1` y `min-w-0`, y el `<main>` lleva `min-w-0`
- _Verificación vitest:_ `test_the_content_column_may_shrink_below_its_content_width`
  (`tests/unit/app/app-layout.test.tsx`)

#### Scenario: nada bajo el shell se dimensiona contra el ancho de la ventana

- **GIVEN** todos los `.ts`/`.tsx` bajo `app/` y `components/`
- **WHEN** se buscan `w-screen`, `min-w-screen`, `max-w-screen`, `100vw` y sus variantes de viewport dinámico
- **THEN** no hay ninguna ocurrencia fuera de comentarios
- _Verificación vitest:_ `test_no_element_under_the_shell_sizes_against_the_viewport_width`
  (`tests/unit/no-viewport-width-in-app.test.ts`)

#### Scenario: una respuesta con tokens largos no ensancha el documento

- **GIVEN** `/chat/conv-mock-001` en una ventana de 1280×720 con una respuesta que trae un nombre de
  archivo largo sin espacios, un bloque de código con una línea larga y una tabla de cinco columnas
- **WHEN** se mide la geometría
- **THEN** `document.documentElement.scrollWidth <= clientWidth`, el `<main>` empieza en x ≥ 309 y
  termina dentro de la ventana, y la transcripción no desborda en horizontal
- **AND** el bloque de código scrollea dentro de sí mismo
- _Verificación Playwright:_ `test_chat_answer_with_long_tokens_never_widens_the_document`
  (`tests/e2e/chat-no-horizontal-overflow.spec.ts`)
