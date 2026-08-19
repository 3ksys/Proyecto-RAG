# Especificación frontend-design-system

## Purpose

Establece el set de tokens M3 dark, la escala de radios extendida, el cableado tipográfico, el
contrato del primitivo compartido `TextField` y el registro de bajas del criterio no-dead-CSS,
heredados por `frontend-app-shell`, `frontend-home` y los lotes #2-#5. Fuente de verdad de
diseño: archivo Figma `7325bmdNoMfqj4s4vtkvyV`.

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
par on-color MUST cumplir un contraste ≥4.5:1.

#### Scenario: los tokens raíz llevan el valor correcto de On Primary

- GIVEN `globals.css` después de este cambio
- WHEN se inspeccionan `--primary` y `--primary-foreground`
- THEN son `#afe9ef` y `#11646c` respectivamente, nunca blanco
- _Verificacion vitest:_ `test_root_tokens_use_correct_on_primary_value`

#### Scenario: no queda ningún literal de la paleta clara en el archivo de tokens

- GIVEN el bloque `:root` completo
- WHEN se busca por grep los valores claros previos a la migración (fondo blanco, azul marino `#143b54`)
- THEN no se encuentra ninguna coincidencia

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
`rounded-full` nativo. `app/layout.tsx`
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
- _Verificacion vitest:_ `test_radius_scale_includes_large_increased_and_full`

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
