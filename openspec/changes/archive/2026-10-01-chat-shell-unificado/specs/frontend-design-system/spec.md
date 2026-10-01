# Delta for frontend-design-system

Base: `openspec/specs/frontend-design-system/spec.md`. Cambio: `chat-shell-unificado` (carril
Chico). Origen: QA del deploy de dev, 2026-10-01 — la barra de scroll de la transcripción del chat
se pintaba blanca sobre la superficie oscura: la app es solo-oscura pero nunca se lo declaró al
navegador, que dibujaba los controles nativos en esquema claro.

- **ADDED** `los-controles-nativos-se-pintan-en-esquema-oscuro`.

## ADDED Requirements

### Requirement: los-controles-nativos-se-pintan-en-esquema-oscuro

La app es solo-oscura, y los controles que pinta el navegador (barras de scroll, controles de
formulario nativos) MUST pintarse en esquema oscuro. `app/globals.css` MUST declarar
`color-scheme: dark` en `:root`, sin condición y una sola vez —sin `@media (prefers-color-scheme)`
(`T1-02` lo prohíbe) y sin `light` al lado—. `app/layout.tsx` MUST exportar `viewport` con
`colorScheme: "dark"` (Next 14 emite `<meta name="color-scheme" content="dark">` desde ahí, de modo
que el esquema rige antes de que cargue la hoja), y MUST NOT declararlo en `metadata`, donde Next 14
lo da por obsoleto.

#### Scenario: :root declara un esquema de color solo-oscuro

- **GIVEN** `app/globals.css`
- **WHEN** se lee el bloque `:root`
- **THEN** contiene `color-scheme: dark;` y es la única declaración `color-scheme` del archivo
- _Verificación vitest:_ `test_root_declares_a_dark_only_color_scheme_for_native_controls`
  (`tests/unit/tokens.test.ts`)

#### Scenario: el layout raíz declara el esquema en el export viewport

- **GIVEN** `app/layout.tsx`
- **WHEN** se lee el archivo
- **THEN** exporta `viewport: Viewport` con `colorScheme: "dark"` y su `metadata` no nombra `colorScheme`
- _Verificación vitest:_ `test_root_layout_declares_a_dark_color_scheme_in_the_viewport_export`
  (`tests/unit/root-layout.test.tsx`)
