# Especificación frontend-design-system

> **Producido al archivar.** Esta spec proviene enteramente del delta de `figma-shell-home-migration`.
>
> **Convención de encabezados:** una spec principal no es un delta, así que la distinción
> `ADDED` / `MODIFIED` deja de tener sentido una vez integrada — todo requirement que sobrevive es
> simplemente un requirement. El encabezado `## ADDED Requirements` del delta se colapsa
> en un único **`## Requirements`**.

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad | Aporte |
|---|---|---|---|
| `figma-shell-home-migration` | base | design.md — Decisiones 1-6; tareas Fase 1, 2, 3, 5, 9 | 7 `ADDED` |
| | | **Total** | **7 requirements** |

### Mapa requirement → origen

| # | Requirement | Origen final | Resolución |
|---|---|---|---|
| 1 | `m3-dark-root-tokens` | `openspec/changes/figma-shell-home-migration/specs/frontend-design-system/spec.md:12` | intacto |
| 2 | `m3-error-warning-scheme-defined` | ídem:54 | intacto |
| 3 | `radius-typography-and-elevation-foundation` | ídem:77 | intacto |
| 4 | `transitional-token-aliasing` | ídem:123 | intacto |
| 5 | `no-hardcoded-color-literals` | ídem:139 | intacto |
| 6 | `no-dead-css-ledger` | ídem:164 | intacto |
| 7 | `textfield-primitive-lands-adoption-deferred` | ídem:199 | intacto |
| 8 | `native-control-themed-background` | ídem:220 | intacto |
| 9 | `aria-current-exclusivity` | ídem:249 | intacto |
| 10 | `brand-mark-tokenization-exception` | ídem:266 | intacto |

### Metadatos heredados de `figma-shell-home-migration`

| Campo | Valor |
|-------|-------|
| Capability | `frontend-design-system` |
| Change | `figma-shell-home-migration` |
| Fuente de diseño | Archivo Figma `7325bmdNoMfqj4s4vtkvyV` |
| Decisiones resueltas | Decisión 1 (M3 Dark set, sin scope `.dark`); Decisión 6 (escala tipográfica M3 completa como scaffolding anti-deriva) |
| Archivos afectados | `apps/frontend/app/globals.css` (tokens raíz M3); `tailwind.config.ts` (espejos de tokens, radios, tipografía, elevación); `app/layout.tsx` (fuente Wix Madefor Text); `components/ui/text-field.tsx` (primitivo nuevo); `components/ui/TekiioWordmark.tsx` (asset de marca); tests de token-ledger, token-contrast, no-hardcoded-colors, native-control-themed-background |
| Depende de | — (base de lote #1) |
| Habilita | `frontend-app-shell`, `frontend-home`, y todos los lotes #2-#5 (token set, escala tipográfica, primitivos de form) |
| Modo testing | **Strict TDD — Vitest** — parseo CSS estático (`token-contrast.test.ts` computa ratios WCAG de valores HSL extraídos de `globals.css`), grep pattern matching (`no-hardcoded-colors.test.ts`, `token-ledger.test.ts`), y tests de componentes aislados sin dependencias externas |

---

## Nota de testing

Esta capability proporciona la fundación de tokens y configuración de Tailwind para todo el frontend. Los tests DEBEN:

- Existir y fallar (RED) antes de que `globals.css` y `tailwind.config.ts` tengan los valores M3; la implementación los hace pasar (GREEN).
- Computar contrastes WCAG reales a partir del código fuente (HSL parseado de `globals.css`), no usar valores hardcodeados.
- Verificar la ausencia de literales hardcodeados de la paleta clara (grep).
- Mantener un registro de bajas (`token-ledger`) de tokens aún vivos que eventuallmente se eliminarán en lotes posteriores.
- Fallar cerrado cuando un control nativo no tenga un fondo explícito (el default del navegador no es garantía de tema correcto).

Runner:
```
npm run test -- tokens token-contrast token-ledger no-hardcoded-colors native-control-themed-background
npm run typecheck
npm run lint
```

---

## Requirements

### Requirement: m3-dark-root-tokens

`apps/frontend/app/globals.css` MUST reemplazar el bloque `:root` claro de Tekiio
completo por el set M3 dark, aplicado globalmente y sin scope `.dark` (el diseño
es dark-only). `tailwind.config.ts` MUST espejar cada clave reemplazada. Mapeo:
`--background` → `#0f0f0f`; `--foreground`/On Surface → `#dee3e6`;
`--card`/`--popover`/Surface → `#1e1f20`; `--primary` → `#afe9ef`;
`--primary-foreground` (On Primary) → `#11646c` (nunca blanco);
`--secondary` → `#9fcbf2` / foreground `#09293b`; `--success` → `#a2ecd8` /
foreground `#0e5844`; `--muted`/`--border`/`--input` → Outline `#8a9296` /
Outline Variant `#40484c`. Ningún valor de la paleta clara MUST quedar alcanzable. Cada
par on-color MUST cumplir un contraste ≥4.5:1 — incluidos los pares
ALPHA-COMPUESTOS que la UI efectivamente renderiza (p.ej. `bg-accent/20` pintado
sobre `bg-card`), no solo el par sólido subyacente: medir únicamente el par sólido
(`accent-foreground`/`accent` ~9:1) es exactamente cómo el ítem de nav activo
ilegible (1.48:1 real, hallazgo 4R C1) pasó el gate anterior sin detectarse. El gate
de contraste para estos pares MUST leer el código fuente real del componente (regex
sobre la clase `bg-<x>/<alpha>` y el token `text-<y>` que aplica), no hardcodear qué
par corresponde verificar — así una regresión (volver a `text-accent-foreground`)
rompe el test solo, sin que nadie deba actualizar manualmente qué comparar.

#### Scenario: los tokens raíz llevan el valor correcto de On Primary

- GIVEN `globals.css` después de este cambio
- WHEN se inspeccionan `--primary` y `--primary-foreground`
- THEN son `#afe9ef` y `#11646c` respectivamente, nunca blanco
- _Verificacion vitest:_ `test_root_tokens_use_correct_on_primary_value`

#### Scenario: no queda ningún literal de la paleta clara en el archivo de tokens

- GIVEN el bloque `:root` completo
- WHEN se busca por grep los valores claros previos a la migración (fondo blanco, azul marino `#143b54`)
- THEN no se encuentra ninguna coincidencia

#### Scenario: el par alfa-compuesto del ítem de nav activo cumple el piso de contraste real

- GIVEN el ternario `isActive` real de `AppNav.tsx` (`bg-<x>/<alpha>` + `text-<y>`)
  compuesto sobre el `bg-card` real de `AppSidebar.tsx`
- WHEN se computa el contraste del color resultante
- THEN es ≥4.5:1 — no el ~9:1 del par sólido subyacente sin componer
- _Verificacion vitest:_ `test_appnav_active_state_composited_pair_meets_contrast_ratio: the text token AppNav.tsx applies to its active item, composited against bg-accent/20 painted over AppSidebar's bg-card rail, is >=4.5:1` (`token-contrast.test.ts`)

### Requirement: m3-error-warning-scheme-defined

El set de variables de Figma no tiene esquema Error/Warning. `--destructive`,
`--warning` y `--danger` (con sus foregrounds) MUST recibir valores oscuros
explícitos derivados de M3, registrados aquí como decisión de producto pendiente
de aprobación de diseño — no importados de Figma. Cada par MUST cumplir un contraste ≥4.5:1
contra Surface. Los 33 consumidores existentes (`badge.tsx`, `ConfidenceBadge`,
`DeleteConfirmDialog`, entre otros) MUST seguir resolviendo sin cambios en el call site.

#### Scenario: los tokens destructive/warning/danger resuelven a valores oscuros definidos

- GIVEN un componente que consume `--destructive`, `--warning` o `--danger`
- WHEN se renderiza después del flip de tokens
- THEN resuelve al valor oscuro recién definido, nunca a una variable indefinida
- _Verificacion vitest:_ `test_error_warning_tokens_have_defined_dark_values`

#### Scenario: los valores derivados de error/warning cumplen los requisitos de contraste

- GIVEN los pares definidos
- WHEN se computa el contraste contra Surface
- THEN cada par es ≥4.5:1
- _Verificacion vitest:_ `test_error_warning_tokens_meet_contrast_ratio`

### Requirement: radius-typography-and-elevation-foundation

La escala de radios de `tailwind.config.ts` MUST agregar `Large-increased` (20px, como
`2xl`) junto al `Small` (8px) existente. La escala MUST NOT declarar una clave `full`
propia: el `Full` de M3 (1000px, píldora) y el `rounded-full` nativo de Tailwind (9999px)
son visualmente idénticos a cualquier tamaño real de elemento, de modo que una override
custom sería config muerta — prohibida por el criterio no-dead-CSS de este mismo cambio
(ver `no-dead-css-ledger`). Los componentes que necesiten la píldora usan el
`rounded-full` nativo. El radio de 12px (`xl`, M3 Medium) que usan el chip de icono de
la card de módulo y el avatar del menú es una elección razonada dentro de la escala
M3 ya existente, no una medida confirmada en Figma — `get_metadata` no devuelve radios
de esquina y no existe una medición Figma que la sobreescriba; a revisar si una lectura
futura confirma un valor distinto. `app/layout.tsx`
MUST cambiar la fuente de cuerpo/labels de `Inter` a `Wix_Madefor_Text` (via
`next/font/google`, verificada como disponible en Next 14.2.35 — no hace falta
fallback local), conservando `Familjen_Grotesk` para el texto display. `M3/Elevation Light/1`
MUST definirse como una utilidad de sombra reutilizable que combine ambas capas —
`0 1px 3px 1px #00000026` y `0 1px 2px 0 #0000004D` — para que las superficies elevadas
(cards de módulo, y los overlays que lleguen en lotes posteriores) la consuman en lugar de
un box-shadow ad hoc.

#### Scenario: se agrega el radio Large-increased y no se redefine `full`

- GIVEN `tailwind.config.ts` después de este cambio
- WHEN se inspecciona la escala `borderRadius`
- THEN existe la clave `2xl` resolviendo a 20px (`calc(var(--radius) + 12px)`)
- AND NO existe ninguna clave `full` propia, porque duplicaría el `rounded-full`
  nativo de Tailwind y sería config muerta
- _Verificacion vitest:_ `test_radius_scale_adds_large_increased_and_excludes_full` (lote
  13, finding #9 del review 4R: el nombre anterior prometía lo opuesto del cuerpo del
  test — decía "includes... full" cuando la aserción exige que `full` NO exista)

#### Scenario: el texto de cuerpo se renderiza en Wix Madefor Text

- GIVEN `app/layout.tsx` después del cambio de fuente
- WHEN el layout raíz renderiza
- THEN la fuente de cuerpo resuelve a `Wix_Madefor_Text` y los títulos a `Familjen_Grotesk`
- _Verificacion vitest:_ `test_layout_applies_wix_madefor_text_to_body`

#### Scenario: la utilidad elevation-1 combina ambas capas de sombra

- GIVEN la utilidad elevation-1
- WHEN se inspecciona en el CSS compilado
- THEN incluye tanto `0 1px 3px 1px #00000026` como `0 1px 2px 0 #0000004D`
- _Verificacion vitest:_ `test_elevation_1_utility_combines_both_shadow_layers`

### Requirement: transitional-token-aliasing

`--nav`/`--nav-foreground` y `--cta`/`--cta-foreground`/`--cta-hover` MUST
NOT eliminarse en este lote: quedan como alias de sus sucesores M3 (`--nav*` →
Surface/On Surface; `--cta*` → Primary/On Primary) para que sus consumidores vivos
(`ChatPanel.tsx`, `ChatComposer.tsx`, `CreateSourceForm.tsx`,
`login/page.tsx`) rendericen correctamente sin ninguna edición de componente. La baja espera
a que el último consumidor de cada token migre, según el registro de bajas.

#### Scenario: los tokens aliasados resuelven a los valores de su sucesor M3

- GIVEN `--nav` y `--cta` después del aliasing
- WHEN se leen sus valores computados
- THEN `--nav` es igual a Surface/On Surface y `--cta` es igual a Primary/On Primary
- _Verificacion vitest:_ `test_transitional_tokens_alias_to_m3_successors`

### Requirement: no-hardcoded-color-literals

Los 8 archivos que llevan literales de color hardcodeados de modo claro (`bg-white`,
`border-gray-*`, `text-gray-*`, `bg-gray-*`, `hover:bg-gray-*`) MUST tener
cada ocurrencia reemplazada por la clase de token equivalente, sin cambio de markup ni
de comportamiento: `app/(app)/sources/page.tsx`, `app/(auth)/login/page.tsx`,
`components/atoms/SourceTypeSelector.tsx`,
`components/molecules/ProjectSelector.tsx`,
`components/molecules/SourceConfigFields.tsx`,
`components/organisms/ChatComposer.tsx`, `components/organisms/ChatPanel.tsx`,
`components/organisms/CreateSourceForm.tsx`.

#### Scenario: no queda ninguna clase literal hardcodeada en los 8 archivos

- GIVEN los 8 archivos después del parche
- WHEN se busca por grep los patrones literales listados
- THEN no se encuentra ninguna coincidencia
- _Verificacion vitest:_ `test_no_hardcoded_color_literals_remain`

#### Scenario: los componentes parcheados conservan su comportamiento existente

- GIVEN los suites de tests preexistentes de los 8 archivos
- WHEN se corren después del parche de literal a token
- THEN pasan sin modificación — solo cambiaron nombres de clase

### Requirement: no-dead-css-ledger

Cada token de `globals.css` MUST tener al menos un consumidor vivo por className,
verificado con un grep className-first sobre todos los archivos `.tsx` antes de dar de baja
cualquier token o clase. Los tokens transitorios que todavía no son dables de baja MUST
registrarse en un registro de bajas que nombre el lote que los elimina.

#### Scenario: el grep confirma cero tokens huérfanos después de este lote

- GIVEN el set de tokens completo una vez que aterriza este lote
- WHEN se busca por grep cada nombre de token en `apps/frontend/**/*.tsx`
- THEN cada token tiene ≥1 consumidor, o está listado en el registro de bajas

#### Registro de bajas (Fase 9, task 9.4 — recuento final tras el lote #4)

`tests/unit/token-ledger.test.ts` es el gate ejecutable real; esta tabla es
documentación de apoyo, recontada al cierre del lote (no en el lote #1, cuando se
registró por primera vez) — el reskin del shell (Fase 6) fue la última oportunidad
para que alguno de estos alias cayera a cero consumidores. Ninguno lo hizo.

| Token | Alias target | Consumidores vivos (file:line) | Baja prevista |
|---|---|---|---|
| `--nav` / `--nav-foreground` | `--card` / `--card-foreground` | `components/molecules/AppNav.tsx:79` (`text-nav-foreground/70`), `components/organisms/ChatPanel.tsx:125,149` (`bg-nav`/`text-nav-foreground`), `components/organisms/UserMenuClient.tsx:106` (`focus-visible:ring-offset-nav`) | **No es candidato a baja todavía** — 4 consumidores vivos en 3 archivos (subió respecto del recuento del lote #3, que solo había contabilizado `ChatPanel.tsx`: la Fase 6 generalizó `AppNav`, pero no le quitó su clase `text-nav-foreground`, y `UserMenuClient.tsx` ya la usaba desde antes de este cambio). Baja cuando `AppNav.tsx`, `ChatPanel.tsx` y `UserMenuClient.tsx` migren a `--card`/`--card-foreground` directamente — sin fecha asignada, fuera de alcance de este cambio |
| `--cta` / `--cta-foreground` / `--cta-hover` | `--primary` / `--primary-foreground` / (derivado) | `app/(auth)/login/page.tsx:102`, `components/molecules/DuplicateNameDialog.tsx:193`, `components/organisms/ChatComposer.tsx:74-75`, `components/organisms/CreateSourceForm.tsx:731` | **No es candidato a baja todavía** — 5 ocurrencias en 4 archivos (el recuento del lote #1/#3 solo nombraba 3 de los 4 archivos; `DuplicateNameDialog.tsx` faltaba). Baja cuando los cuatro migren a `--primary`/`--primary-foreground` — sin fecha asignada, fuera de alcance de este cambio |
| `--danger` / `--danger-foreground` | `--destructive` / `--destructive-foreground` | `components/atoms/ConfidenceBadge.tsx:85`, `components/molecules/DeleteConfirmDialog.tsx:146,165`, `components/molecules/DuplicateNameDialog.tsx:161`, `components/molecules/SourceConfigFields.tsx:217`, `components/molecules/SourceList.tsx:61,247,278`, `components/organisms/CreateSourceForm.tsx:706,710`, `components/organisms/DocumentsSidebar.tsx:65,238,241`, `components/organisms/SourcesPanel.tsx:145` | Sin cambios respecto de lotes previos — baja cuando sus consumidores adopten `destructive` directamente |

**Total `--nav`/`--cta`: 9 ocurrencias vivas en 7 archivos distintos** (`AppNav.tsx`,
`ChatPanel.tsx`, `UserMenuClient.tsx`, `login/page.tsx`, `DuplicateNameDialog.tsx`,
`ChatComposer.tsx`, `CreateSourceForm.tsx`) — el mismo total agregado que motivó
mantenerlos como alias en el lote #1 en lugar de eliminarlos; el reskin del shell
reordenó CUÁLES archivos son los consumidores (perdió `app/(app)/layout.tsx`, que
nunca había consumido `--nav*` directamente tras la reescritura de la Fase 6) sin
reducir el total a cero en ningún token. Ninguno de los tres alias transicionales se
elimina en este lote.

### Requirement: textfield-primitive-lands-adoption-deferred

MUST construirse un nuevo primitivo `components/ui/text-field.tsx` que respete la
estructura de text-field de Figma (label, contenido, icono trailing opcional, texto
de apoyo opcional). MUST NOT adoptarse en los seis call sites de input artesanales
existentes (`ChatPanel`, `ChatComposer`, `CreateSourceForm`,
`SourceConfigFields`, `DocumentsSidebar`, `DocSearchInput`) en este lote.

#### Scenario: TextField renderiza label, contenido e icono trailing opcional

- GIVEN `components/ui/text-field.tsx`
- WHEN se renderiza con un label y una prop de icono trailing
- THEN ambos renderizan según la estructura de text-field de Figma
- _Verificacion vitest:_ `test_text_field_primitive_renders_label_and_trailing_icon`

#### Scenario: los inputs artesanales existentes quedan intactos

- GIVEN los seis call sites existentes
- WHEN se inspecciona el diff de este lote
- THEN ninguno de ellos importa ni renderiza `TextField`

### Requirement: native-control-themed-background

Todo control de formulario nativo (`<input>`, `<textarea>`, `<select>`) MUST resolver
a un `bg-*` temático explícito alcanzable desde su propia etiqueta. La ausencia total
de una declaración de fondo es un defecto de la MISMA CLASE que un literal
hardcodeado incorrecto — el control queda dependiendo implícitamente de que el fondo
por defecto del user-agent coincida con el tema, que es exactamente cómo un `<input>`
sin `bg-*` se convirtió en una caja blanca sobre fondo oscuro tras el flip a M3 dark.
Un control MAY quedar exceptuado (allowlisted) solo cuando genuinamente hereda un
fondo temático de un ancestro (p.ej. `<input type="file">`, que no pinta fondo de
user-agent en ningún navegador evergreen); la excepción MUST quedar comentada con su
razón real, y el gate MUST re-verificar que esa razón sigue aplicando — no una entrada
obsoleta.

#### Scenario: cada control nativo resuelve a un fondo temático explícito o está exceptuado

- GIVEN cada apertura de `<input>`/`<textarea>`/`<select>` en el repo
- WHEN se escanea estáticamente su etiqueta
- THEN cada una resuelve a un `bg-*` temático o figura en el allowlist
- _Verificacion vitest:_ `test_every_native_form_control_resolves_to_an_explicit_themed_background` (`tests/unit/native-control-themed-background.test.ts`)

#### Scenario: las entradas del allowlist siguen siendo válidas

- GIVEN una entrada del allowlist
- WHEN se re-analiza la línea señalada
- THEN la razón documentada (p.ej. seguir siendo `type="file"`) sigue aplicando; si ya
  no aplica, el test falla
- _Verificacion vitest:_ `test_allowlist_entries_stay_accurate`

### Requirement: aria-current-exclusivity

A lo sumo un elemento de navegación MUST llevar `aria-current="page"` — identifica LA
página actual, no un conjunto. Cuando el href activo es ambiguo (más de un ítem
visible comparte el mismo destino — hoy el caso en `/chat`, donde ambos módulos del
batch #1 apuntan al mismo lugar), NINGÚN ítem lo lleva; MUST NOT elegirse el primero
arbitrariamente, porque eso afirmaría falsamente en qué módulo está el usuario. El
estilo visual de "activo" se mantiene independiente del atributo ARIA y sigue
resaltando todos los ítems que matchean mientras la ambigüedad exista.

#### Scenario: ningún ítem lleva aria-current cuando el match es ambiguo

- GIVEN dos ítems de navegación que comparten el mismo href activo
- WHEN el sidebar renderiza
- THEN ningún elemento del DOM lleva `aria-current="page"`
- _Verificacion vitest:_ `test_sidebar_never_marks_more_than_one_item_current_when_hrefs_collide` (`AppSidebar.test.tsx`)

### Requirement: brand-mark-tokenization-exception

`TekiioWordmark` MUST usar el color de marca `#27b7c7` como literal, nunca un token —
la marca es la EXCEPCIÓN documentada a la tokenización: el tema no debe poder
recolorear un logo. Las letras del wordmark usan `currentColor` porque son
tipografía, no chroma de marca — el caller las controla. El SVG fuente es un asset de
co-branding "tekiio + ORACLE NetSuite"; solo los 8 paths del lockup Tekiio propio se
conservan (la marca cian más t-e-k-i-i-o). Un futuro mantenedor MUST NOT "restaurar"
el set completo de paths — el `+`, "ORACLE", "NetSuite" son marca ajena sin lugar en
el chrome de esta app.

#### Scenario: el wordmark expone el nombre accesible "Tekiio"

- GIVEN `TekiioWordmark`
- WHEN renderiza
- THEN expone `role="img"` con nombre accesible `"Tekiio"` — el contrato es el nombre
  accesible, no el tratamiento visual (que puede cambiar sin romper consumidores)
- _Verificacion vitest:_ `test_sidebar_consultas_renders_inicio_variant` (`AppSidebar.test.tsx`, asserts `getByRole("img", { name: "Tekiio" })`)
