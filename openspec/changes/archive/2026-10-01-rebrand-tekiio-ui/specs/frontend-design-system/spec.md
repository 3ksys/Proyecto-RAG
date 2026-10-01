# Delta for frontend-design-system

Base: `openspec/specs/frontend-design-system/spec.md`. Cambio: `rebrand-tekiio-ui` (carril Medio).
Fuente de diseño: Figma `7325bmdNoMfqj4s4vtkvyV`, página `902:11743` (M3 dark). Los valores
exactos viven en `openspec/changes/rebrand-tekiio-ui/exploration.md` (tabla "Token delta",
"Typography", "Radii / shadows", "Logo"); este delta fija el contrato verificable y no transcribe
cada medida.

**Convención de roles.** Este delta nombra los colores por **rol M3**, no por nombre de variable,
porque el árbol y la tabla de `exploration.md` usan los nombres de forma distinta: en
`globals.css` el rol **Secondary** (relleno principal de botón) vive en `--accent`/`--accent-foreground`
y el rol **Secondary Container** vive en `--secondary`/`--secondary-foreground`
(`globals.css:64-74`). La tabla de `exploration.md` escribe "secondary #0d3750 → #a8bebb", lo que
leído literalmente pintaría de relleno claro a todos los consumidores de `bg-secondary` (avatar,
chip de card). El contrato es el rol; la variable que lo transporta se conserva. Este mapeo
(`--accent` = Secondary, `--secondary` = Secondary Container) lo aceptó el usuario el 2026-10-01.

- **MODIFIED** `m3-dark-root-tokens`, `m3-error-warning-scheme-defined`,
  `radius-typography-and-elevation-foundation`, `brand-mark-tokenization-exception`,
  `m3-batch2a-token-additions`, `no-light-mode-token-literal-guard`: se copian enteros.
- **ADDED** `rebrand-token-set-y-state-layers`, `rebrand-pares-on-color-cumplen-contraste`,
  `rebrand-escala-tipografica-space-grotesk-inter`, `rebrand-favicon-derivado-de-la-marca`,
  `rebrand-alcance-excluye-pantallas-de-administracion`.

## No objetivos (no normativo)

- Selección de **varias** áreas en el chat (cambio Grande posterior: `/query` recibe un solo
  `area_id` y la conversación persiste un único par `(scope_kind, area_id)`).
- Login por email/contraseña, "Mantener sesión" y "¿Olvidaste tu contraseña?".
- Re-maquetar Usuarios, Roles y permisos, Gestión de fuentes y la bitácora de sincronización.
  Estas pantallas **sí** heredan el cambio de valores de token (es global por construcción), pero
  no su layout ni su escala tipográfica.
- Tema claro: el diseño sigue siendo dark-only.

## MODIFIED Requirements

### Requirement: m3-dark-root-tokens

`apps/frontend/app/globals.css` MUST reemplazar el bloque `:root` claro de Tekiio
completo por el set M3 dark, aplicado globalmente y sin scope `.dark` (el diseño
es dark-only). `tailwind.config.ts` MUST espejar cada clave reemplazada. Mapeo por rol:
`--background` → `#0f0f0f`; `--foreground`/On Surface → `#dee3e6`;
`--card`/`--popover`/Surface → `#1e1f20`; `--primary` → `#89f0ff`;
`--primary-foreground` (On Primary) → `#005962` (nunca blanco);
rol Secondary (`--accent`) → `#a8bebb` / On Secondary (`--accent-foreground`) → `#112524`;
rol Secondary Container (`--secondary`) → `#1f3331`, con `--secondary-foreground` → `#a8bebb`
(el color Secondary como texto sobre su contenedor); `--on-secondary-container` → `#cae1dd`;
`--success` → `#a2ecd8` / foreground `#0e5844`; `--muted`/`--border`/`--input` → Outline `#8a9296` /
Outline Variant `#40484c`. Ningún valor de la paleta clara MUST quedar alcanzable, y ningún valor
oscuro **retirado por este cambio** (`#afe9ef`, `#11646c`, `#0d3750`, `#9fcbf2`, `#09293b`,
`#c7e1f1`, `#f3c96b`) MUST seguir siendo el valor de un token. Cada
par on-color MUST cumplir un contraste ≥4.5:1 — incluidos los pares
ALPHA-COMPUESTOS que la UI efectivamente renderiza (p.ej. `bg-accent/20` pintado
sobre `bg-card`), no solo el par sólido subyacente: medir únicamente el par sólido
(`accent-foreground`/`accent` ~9:1) es exactamente cómo el ítem de nav activo
ilegible (1.48:1 real, hallazgo 4R C1) pasó el gate anterior sin detectarse. El gate
de contraste para estos pares MUST leer el código fuente real del componente (regex
sobre la clase `bg-<x>/<alpha>` y el token `text-<y>` que aplica), no hardcodear qué
par corresponde verificar — así una regresión (volver a `text-accent-foreground`)
rompe el test solo, sin que nadie deba actualizar manualmente qué comparar.
(Previously: `--primary` `#afe9ef` / On Primary `#11646c`; el texto decía `--secondary` → `#9fcbf2`
/ `#09293b`, lo que ya no coincidía con el árbol —`--secondary` era el contenedor `#0d3750` y el
par `#9fcbf2`/`#09293b` vivía en `--accent`—.)

#### Scenario: los tokens raíz llevan el valor correcto de On Primary

- **GIVEN** `globals.css` después de este cambio
- **WHEN** se inspeccionan `--primary` y `--primary-foreground`
- **THEN** son `#89f0ff` y `#005962` respectivamente, nunca blanco
- _Verificación vitest:_ `test_on_primary_is_exactly_005962_never_white` (`token-contrast.test.ts`) —
  reemplaza al test que fijaba `185 73% 25%` (`#11646c`); el valor cambia por el rebrand, la
  propiedad "nunca blanco" se conserva

#### Scenario: los roles Secondary y Secondary Container resuelven a la paleta nueva

- **GIVEN** `globals.css` después de este cambio
- **WHEN** se leen `--accent`, `--accent-foreground`, `--secondary`, `--secondary-foreground` y
  `--on-secondary-container`
- **THEN** resuelven a `#a8bebb`, `#112524`, `#1f3331`, `#a8bebb` y `#cae1dd`
- _Verificación vitest:_ `test_secondary_roles_resolve_to_rebrand_palette` — **a crear**

#### Scenario: ningún token resuelve a un valor retirado por el rebrand

- **GIVEN** el bloque `:root` completo
- **WHEN** se convierte cada valor HSL a hex
- **THEN** ninguno es `#afe9ef`, `#11646c`, `#0d3750`, `#9fcbf2`, `#09293b`, `#c7e1f1` ni `#f3c96b`
- _Verificación vitest:_ `test_no_root_token_resolves_to_a_retired_pre_rebrand_value` — **a crear**

#### Scenario: no queda ningún literal de la paleta clara en el archivo de tokens

- **GIVEN** el bloque `:root` completo
- **WHEN** se busca por grep los valores claros previos a la migración (fondo blanco, azul marino `#143b54`)
- **THEN** no se encuentra ninguna coincidencia

#### Scenario: el par alfa-compuesto del ítem de nav activo cumple el piso de contraste real

- **GIVEN** el ternario `isActive` real de `AppNav.tsx` (`bg-<x>/<alpha>` + `text-<y>`)
  compuesto sobre el `bg-card` real de `AppSidebar.tsx`
- **WHEN** se computa el contraste del color resultante con los valores nuevos
- **THEN** es ≥4.5:1 — no el ratio del par sólido subyacente sin componer
- _Verificación vitest:_ `test_appnav_active_state_composited_pair_meets_contrast_ratio: the text token AppNav.tsx applies to its active item, composited against bg-accent/20 painted over AppSidebar's bg-card rail, is >=4.5:1` (`token-contrast.test.ts`) — EXISTENTE, sin cambios

### Requirement: m3-error-warning-scheme-defined

`--destructive` y `--danger` (con sus foregrounds) MUST conservar sus valores oscuros explícitos
derivados de M3 (Error `#ffb4ab`). `--warning` MUST pasar a `#f7dda4`, el valor que el archivo de
Figma del rebrand sí define; `--warning-foreground` MUST conservar su valor derivado `#432c00`
(el Figma no define un On Warning sólido). Cada par MUST cumplir un contraste ≥4.5:1
contra Surface. Los consumidores existentes (`badge.tsx`, `ConfidenceBadge`,
`DeleteConfirmDialog`, entre otros) MUST seguir resolviendo sin cambios en el call site.
(Previously: `--warning` era `#f3c96b`, derivado y pendiente de aprobación de diseño, porque el set
de variables de Figma no tenía esquema Warning.)

#### Scenario: los tokens destructive/warning/danger resuelven a valores oscuros definidos

- **GIVEN** un componente que consume `--destructive`, `--warning` o `--danger`
- **WHEN** se renderiza después del cambio de tokens
- **THEN** resuelve a un valor oscuro definido, nunca a una variable indefinida, y `--warning` es `#f7dda4`
- _Verificación vitest:_ `test_error_warning_tokens_have_defined_dark_values` — EXISTENTE, se amplía al valor de `--warning`

#### Scenario: los valores de error/warning cumplen los requisitos de contraste

- **GIVEN** los pares definidos
- **WHEN** se computa el contraste contra Surface y entre cada token y su foreground
- **THEN** cada par es ≥4.5:1
- _Verificación vitest:_ `test_error_warning_tokens_meet_contrast_ratio`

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
futura confirma un valor distinto. `app/layout.tsx` MUST cargar, vía `next/font/google`,
**Inter** como fuente de cuerpo/labels (`--font-sans`) y **Space Grotesk** como fuente display
(`--font-display`), reemplazando a `Wix_Madefor_Text` y `Familjen_Grotesk`; ninguna de las dos
fuentes retiradas MUST seguir cargándose. `M3/Elevation Light/1`
MUST definirse como una utilidad de sombra reutilizable que combine ambas capas —
`0 1px 3px 1px #00000026` y `0 1px 2px 0 #0000004D` — para que las superficies elevadas
la consuman en lugar de un box-shadow ad hoc.
(Previously: el cuerpo usaba `Wix_Madefor_Text` y el display `Familjen_Grotesk`.)

#### Scenario: se agrega el radio Large-increased y no se redefine `full`

- **GIVEN** `tailwind.config.ts` después de este cambio
- **WHEN** se inspecciona la escala `borderRadius`
- **THEN** existe la clave `2xl` resolviendo a 20px (`calc(var(--radius) + 12px)`)
- **AND** NO existe ninguna clave `full` propia, porque duplicaría el `rounded-full`
  nativo de Tailwind y sería config muerta
- _Verificación vitest:_ `test_radius_scale_adds_large_increased_and_excludes_full`

#### Scenario: el cuerpo se renderiza en Inter y el display en Space Grotesk

- **GIVEN** `app/layout.tsx` después del cambio de fuente
- **WHEN** el layout raíz renderiza
- **THEN** la fuente de cuerpo resuelve a `Inter` y la display a `Space_Grotesk`
- **AND** el archivo no importa `Wix_Madefor_Text` ni `Familjen_Grotesk`
- _Verificación vitest:_ `test_layout_applies_inter_to_body_and_space_grotesk_to_display` —
  reemplaza a `test_layout_applies_wix_madefor_text_to_body`

#### Scenario: la utilidad elevation-1 combina ambas capas de sombra

- **GIVEN** la utilidad elevation-1
- **WHEN** se inspecciona en el CSS compilado
- **THEN** incluye tanto `0 1px 3px 1px #00000026` como `0 1px 2px 0 #0000004D`
- _Verificación vitest:_ `test_elevation_1_utility_combines_both_shadow_layers`

### Requirement: brand-mark-tokenization-exception

`TekiioWordmark` MUST usar los colores de marca como literales, nunca tokens — la marca es la
EXCEPCIÓN documentada a la tokenización: el tema no debe poder recolorear un logo. La marca
(isotipo) MUST ser `#28B7C7` y las letras t-e-k-i-i-o MUST ser `#F0F2E3`. El trazado MUST provenir
del vector limpio exportado del nodo Figma `2579:39407` (104,67×29,91) y MUST contener solo el
lockup Tekiio propio. Un futuro mantenedor MUST NOT "restaurar" paths del asset de co-branding
"tekiio + ORACLE NetSuite" — el `+`, "ORACLE", "NetSuite" son marca ajena sin lugar en el chrome de
esta app. El wordmark MUST renderizar a 105×30 en el login y a 87×25 en el sidebar.
(Previously: la marca era `#27b7c7` y las letras usaban `currentColor`, controladas por el caller.)

#### Scenario: el wordmark expone el nombre accesible "Tekiio"

- **GIVEN** `TekiioWordmark`
- **WHEN** renderiza
- **THEN** expone `role="img"` con nombre accesible `"Tekiio"` — el contrato es el nombre
  accesible, no el tratamiento visual (que puede cambiar sin romper consumidores)
- _Verificación vitest:_ `test_sidebar_consultas_renders_the_redesigned_inicio_variant` (`AppSidebar.test.tsx`, asserts `getByRole("img", { name: "Tekiio" })`)

#### Scenario: el wordmark lleva los dos colores de marca como literales

- **GIVEN** `TekiioWordmark` renderizado dentro de un ancestro con un `color` arbitrario
- **WHEN** se inspeccionan los `fill` de sus paths
- **THEN** la marca es `#28B7C7`, las letras son `#F0F2E3`, y ningún path usa `currentColor`
  ni un `var(--…)`
- _Verificación vitest:_ `test_wordmark_uses_brand_literals_not_current_color` — **a crear**

### Requirement: m3-batch2a-token-additions

De los 13 tokens capturados de `figma-context.md` que el lote #1 no relevó (color `Schemes/On
Secondary Container` `#c7e1f1`, `Schemes/On Background` `#dee4e4`, `Schemes/On Secondary Fixed`
`#10181d`; radio `Corner/Large` 16px, `Corner/Extra-large` 28px; espaciado `space-025`/
`space-050`/`space-250`; tipografía `Static/Title Large`/`Title Medium`/`Label Small`; elevación
`M3/Elevation Light/2`; state layer `State Layers/On Surface/Opacity-10`), MUST aterrizar en
`globals.css`/`tailwind.config.ts` únicamente aquellos con un consumidor real verificado dentro
del alcance de este lote — un token sin consumidor real es CSS muerto, prohibido por
`no-dead-css-ledger` tanto para tokens que se dan de baja como para tokens que se agregan. Cada
token capturado que NO tenga consumidor en este lote MUST quedar registrado en el registro de
bajas/altas con su razón (p.ej. indistinguible de un token existente, o reservado para un
correctivo posterior que sí lo consume) en vez de aterrizar sin uso. Todo token que aterriza
MUST resolverse por su valor hex/px/tipográfico capturado, nunca por parecido de nombre con un
token existente (Contract punto 7) — **salvo que `rebrand-tekiio-ui` lo haya reemplazado**: los
colores `Schemes/On Secondary Container` (`#c7e1f1` → `#cae1dd`) y `Schemes/On Secondary Fixed`
(`#10181d` → `#041816`) MUST resolver al valor del rebrand, y el gate MUST comparar contra ese
valor, no contra el capturado por el lote #2a.
(Previously: todo token aterrizado resolvía al valor capturado en `figma-context.md` por el lote
#2a, sin excepción.)

#### Scenario: cada token que aterriza resuelve al valor vigente

- **GIVEN** los tokens de este lote que tienen un consumidor real verificado
- **WHEN** se inspeccionan en `globals.css`/`tailwind.config.ts`
- **THEN** cada uno resuelve al valor capturado en `figma-context.md`, o al valor de
  `rebrand-tekiio-ui` para los dos colores que ese cambio reemplazó
- _Verificación vitest:_ `test_batch_2a_landed_tokens_resolve_to_captured_figma_values` — EXISTENTE,
  sus esperados de color se actualizan a los del rebrand

#### Scenario: ningún token de este lote aterriza sin consumidor real

- **GIVEN** los 13 tokens capturados
- **WHEN** se verifica cada uno contra el grep className-first de `no-dead-css-ledger`
- **THEN** todo token que aterriza tiene ≥1 consumidor real, y todo el que no lo tiene queda
  en el registro de bajas/altas en vez de en `globals.css`
- _Verificación vitest:_ `test_batch_2a_tokens_without_a_consumer_are_ledgered_not_landed`

#### Scenario: elevation-2 se da de baja con su único consumidor

**Baja de `m3-2` por `rebrand-tekiio-ui` (apply, 2026-10-01).** `M3/Elevation Light/2` aterrizó con
el lote #2a con un único consumidor, el panel del drawer de fuentes. El rebrand le da a ese panel la
sombra lateral de `exploration.md` (`support-agent-answer-experience
§panel-de-fuentes-contrato-visual-del-rebrand`, utilidad `shadow-sources-panel`), así que `m3-2`
queda huérfano y se elimina con la misma regla que la baja de `m3-xl` de abajo: un token sin
consumidor no se exime, se da de baja y se registra.

- **GIVEN** el árbol después de este cambio, donde ningún `.tsx` consume `shadow-m3-2`
- **WHEN** corre el gate del ledger del lote #2a
- **THEN** `tailwind.config.ts` no declara `m3-2`, y `M3/Elevation Light/2` figura en el registro de
  tokens no aterrizados con su razón
- _Verificación vitest:_ `test_batch_2a_tokens_without_a_consumer_are_ledgered_not_landed`
  (`token-ledger.test.ts`) — EXISTENTE, su registro pasa de 5 a 6 entradas.
  `test_elevation_2_utility_combines_both_shadow_layers` se retira junto con la clave que fijaba.
  (Previously: la utilidad `elevation-2` aterrizaba con el panel del drawer como consumidor.)

> **Estado de cierre de este requirement al archivar (VER-001, CRITICAL, resuelto).** El escenario
> 2 quedó falsificado en el árbol entregado y se cerró antes del archivo: `borderRadius["m3-xl"]`
> y `fontSize["title-lg"]` habían aterrizado con **cero** consumidores y sin entrada de ledger, y
> el guard nombrado solo afirmaba la dirección «ledgereado ⇒ no aterrizó», nunca su converso.
> Resolución, en este orden: (1) el punto ciego primero —
> `test_every_landed_batch_2a_token_has_a_consumer_or_a_recorded_reason` recorre las 7 claves
> marcadas «Aterriza» y exige consumidor real O entrada en `LANDED_WITHOUT_CONSUMER` con razón no
> vacía, con `test_landed_without_consumer_exemptions_are_neither_stale_nor_empty` como compañero
> anti-exención-obsoleta; RED real:
> `AssertionError: expected [ 'm3-xl', 'title-lg' ] to deeply equal []`; (2) `m3-xl` cableado —
> `components/ui/text-field.tsx` pasa de `rounded-lg` a `rounded-m3-xl`, el consumidor que la
> Decisión 2 fila 5 había asignado y nunca se cableó (además de cerrar una desviación visual real:
> `Corner/Extra-large` es 28px, no 8px); (3) `title-lg` registrado en `LANDED_WITHOUT_CONSUMER`
> como costura anti-deriva declarada, con precedente `body-lg`/`label-lg` y su consumidor previsto
> en el correctivo de `ModuleCard`. Prueba en el CSS compilado tras build propio:
> `.rounded-m3-xl{border-radius:28px}` ahora se emite; `title-lg` sigue en 0 reglas, ahora
> declarado. Queda como WARNING abierto (VER-002) la contradicción de texto: este requirement dice
> «únicamente aquellos con un consumidor real verificado» sin exceptuar las claves `fontSize`, que
> `design.md` y el header del test sí exceptúan por precedente.
>
> **VER-010 (cerrado por `rebrand-tekiio-ui`).** La nota se refería a `shadow-m3-2` y a
> `test_elevation_2_utility_combines_both_shadow_layers`. Ambos se retiraron en este cambio: el
> único consumidor (`SourcesDrawer`) pasó a la sombra lateral del panel de fuentes, y la clave
> quedó registrada en `BATCH_2A_LEDGER` como ausente.
>
**Baja de `m3-xl` por `rebrand-tekiio-ui`.** El composer del chat pasa a un campo outlined de radio
4px (`exploration.md`, "Chat"). Si después del cambio ningún `.tsx` consume `rounded-m3-xl`, la
clave `borderRadius["m3-xl"]` MUST eliminarse de `tailwind.config.ts` **en el mismo cambio, junto
con su entrada** en la lista de tokens aterrizados de `token-ledger.test.ts` (y de cualquier lista
de exenciones que la nombre). MUST NOT quedar como token sin consumidor ni registrarse como exención
para conservarlo: un token huérfano es CSS muerto (`no-dead-css-ledger`). Si algún consumidor real
sobrevive, el token se conserva sin cambios.

#### Scenario: m3-xl no queda huérfano

- **GIVEN** el árbol después de este cambio
- **WHEN** se busca `rounded-m3-xl` en `apps/frontend/**/*.tsx`
- **THEN** o hay ≥1 consumidor real y la clave existe, o no hay ninguno y ni la clave ni su entrada
  de ledger existen
- _Verificación vitest:_ `test_every_landed_batch_2a_token_has_a_consumer_or_a_recorded_reason` —
  EXISTENTE; su lista de claves aterrizadas pierde `m3-xl` si la clave se elimina, y
  `test_landed_without_consumer_exemptions_are_neither_stale_nor_empty` falla si se la exime en vez de
  darla de baja

### Requirement: no-light-mode-token-literal-guard

Un guard estático MUST prohibir cualquier literal `M3/sys/light/` en `apps/frontend`, en la
misma línea que `no-hardcoded-colors.test.ts`. El diseño es dark-only por decisión de producto;
el archivo de Figma contiene tokens del tema claro (`M3/sys/light/on-surface`, `.../primary`,
`.../secondary-container`, entre otros) y su código generado trae **fallbacks claros** en la
forma `var(--x, #hex)`; ninguno MUST consumirse nunca. El guard discrimina por NOMBRE de
variable de Figma, no por valor hex: un hex de modo claro puede coincidir con el hex de un token
oscuro legítimo (el lote #2a lo vio con `M3/sys/light/secondary-container` `#C7E1F1`), y prohibir
ese hex bloquearía trabajo legítimo, así que el guard MUST NOT usar una lista de hexes
prohibidos como único criterio.
(Previously: el ejemplo de coincidencia era un token oscuro vigente —`#c7e1f1`—, que el rebrand
retira a favor de `#cae1dd`.)

#### Scenario: cero ocurrencias del literal M3/sys/light en el repo

- **GIVEN** el árbol de `apps/frontend` después de este cambio
- **WHEN** se busca por grep el patrón `M3/sys/light/`
- **THEN** no se encuentra ninguna coincidencia
- _Verificación vitest:_ `test_no_m3_sys_light_literal_exists_in_repo`

#### Scenario: el guard no bloquea un hex oscuro legítimo que coincide con uno claro

- **GIVEN** un token oscuro aterrizado cuyo hex coincide con el de una variable `M3/sys/light/…`
  (fixture del test, no un valor del árbol)
- **WHEN** se corre el guard
- **THEN** no lo marca como ofensor
- _Verificación vitest:_ `test_guard_does_not_flag_dark_token_sharing_a_light_theme_hex` — EXISTENTE,
  su fixture deja de depender de `#c7e1f1`

## ADDED Requirements

### Requirement: rebrand-token-set-y-state-layers

`globals.css` y `tailwind.config.ts` MUST aterrizar los roles nuevos del rebrand con sus valores de
`exploration.md`: On Primary Container `#cbf8ff`, On Secondary Fixed `#041816`, Success Container
`#0e6b52` / On Success Container `#d0f3ea`, Warning Container `#7a5600` / On Warning Container
`#f9edd1`. Los dos contenedores **se apartan de Figma** (`#147b5f` y `#a47408`) por contraste WCAG
(ver `rebrand-pares-on-color-cumplen-contraste`); los colores de texto son los de Figma. Cada token nuevo MUST tener un consumidor real `.tsx` en una pantalla de este cambio
(`no-dead-css-ledger`). Las state layers (Secondary 16%, On Primary Container 16%, Outline 8%,
On Surface 10%) MUST expresarse como opacidad sobre el token de su rol, nunca como literal hex con
alfa (`#a8bebb29`, etc.). Ningún componente MUST copiar el fallback `var(--x, #hex)` del código
generado por Figma.

#### Scenario: los roles nuevos resuelven a sus valores

- **GIVEN** `globals.css` después de este cambio
- **WHEN** se leen los seis tokens nuevos
- **THEN** cada uno resuelve al hex de este requirement (los de `exploration.md`, salvo los dos
  contenedores ajustados por contraste: `#0e6b52` y `#7a5600`)
- _Verificación vitest:_ `test_rebrand_new_role_tokens_resolve_to_figma_values` — **a crear**

#### Scenario: cada token nuevo tiene un consumidor real

- **GIVEN** los seis tokens nuevos
- **WHEN** corre el gate de `token-ledger.test.ts`
- **THEN** cada uno tiene ≥1 consumidor por className en un `.tsx`
- _Verificación vitest:_ `test_every_rebrand_token_has_a_live_consumer` — **a crear**

#### Scenario: ninguna state layer se escribe como hex con alfa

- **GIVEN** `apps/frontend/**/*.tsx`
- **WHEN** se buscan `#a8bebb29`, `#cbf8ff29`, `#938f9914`, `#e6e0e91a` y cualquier `var(--…, #…)`
- **THEN** no hay coincidencias
- _Verificación vitest:_ `test_state_layers_are_token_opacity_not_hex_literals` (`no-hardcoded-colors.test.ts`) — **a crear**

### Requirement: rebrand-pares-on-color-cumplen-contraste

Cada par texto/fondo nuevo o modificado por este cambio MUST cumplir ≥4.5:1, medido por
`tests/unit/token-contrast.test.ts` a partir de los valores parseados de `globals.css`. Como
mínimo: On Primary/Primary, On Secondary/Secondary, Secondary/Secondary Container,
On Secondary Container/Secondary Container, On Success Container/Success Container,
On Warning Container/Warning Container, y On Primary Container sobre su state layer de 16%
compuesta sobre Surface (chip "Tu área").

**Desvío deliberado de Figma por WCAG (decisión del usuario, 2026-10-01).** Con los hex de Figma,
On Success Container `#d0f3ea` / `#147b5f` daba ≈4.39:1 y On Warning Container `#f9edd1` / `#a47408`
≈3.56:1, ambos texto de 14px Medium (no aplica la excepción de texto grande). Se conservan los
colores de **texto** de Figma y se oscurecen **solo los fondos de contenedor**: Success Container
MUST ser `#0e6b52` (≈5.45:1 con `#d0f3ea`) y Warning Container MUST ser `#7a5600` (≈5.72:1 con
`#f9edd1`). El comentario de cada token en `globals.css` MUST registrar el valor de Figma que
reemplaza y el motivo, y el equipo de diseño MUST ser notificado para que el archivo de Figma se
alinee; hasta entonces, el código y Figma difieren a propósito en esos dos valores. El piso de
4.5:1 no se baja. Los demás pares listados pasan (≈6.1, 8.2, 6.8, 9.7 y 9.0:1).

#### Scenario: los pares nuevos superan el piso

- **GIVEN** los valores de `globals.css` después de este cambio
- **WHEN** se computa el contraste de cada par listado
- **THEN** cada uno es ≥4.5:1
- _Verificación vitest:_ `test_rebrand_on_color_pairs_meet_contrast_ratio` (`token-contrast.test.ts`) — **a crear**

#### Scenario: los contenedores de estado usan los valores ajustados, no los de Figma

- **GIVEN** `globals.css` después de este cambio
- **WHEN** se leen Success Container y Warning Container
- **THEN** son `#0e6b52` y `#7a5600`, y ninguno es `#147b5f` ni `#a47408`
- **AND** el par de cada uno con su texto (`#d0f3ea`, `#f9edd1`) es ≥4.5:1
- _Verificación vitest:_ `test_status_containers_are_darkened_for_wcag_not_figma_values` (`token-contrast.test.ts`) — **a crear**

#### Scenario: el diseño sigue siendo dark-only

- **GIVEN** el árbol después de este cambio
- **WHEN** corren `no-light-mode-tokens.test.ts` y el chequeo de ausencia de scope `.dark`
- **THEN** ambos pasan sin modificar su criterio
- _Verificación vitest:_ `test_no_m3_sys_light_literal_exists_in_repo` — EXISTENTE

### Requirement: rebrand-escala-tipografica-space-grotesk-inter

`tailwind.config.ts` MUST exponer la escala M3 completa del rebrand (`headline-lg/md/sm`,
`title-lg/md/sm`, `body-lg/md/sm`, `label-lg/md/sm`) con el tamaño, interlineado y tracking de
`exploration.md` ("Typography"). Headline y `title-lg` MUST usar la fuente display; el resto MUST
usar la de cuerpo. Las pantallas de este cambio (login, shell, Inicio, Áreas, detalle de área,
Proyectos, chat) MUST usar la escala M3 en el texto que rediseñan, no las clases crudas
`text-xs/sm/base/lg/2xl`. Los headings del chat que Figma marca en "Wix Madefor Text Bold" MUST
usar la fuente de cuerpo (descuido del archivo de diseño).

#### Scenario: cada estilo de la escala resuelve a su medida

- **GIVEN** `tailwind.config.ts`
- **WHEN** se lee `fontSize` para los 12 estilos
- **THEN** cada uno trae su tamaño/interlineado/tracking y su familia
- _Verificación vitest:_ `test_type_scale_matches_rebrand_spec` — **a crear**

#### Scenario: los títulos de página usan headline-md en la fuente display

- **GIVEN** los títulos de Áreas, detalle de área y Proyectos
- **WHEN** se renderizan
- **THEN** llevan la clase de `headline-md` y la familia display
- _Verificación vitest:_ `test_page_titles_use_headline_md_display` — **a crear**

### Requirement: rebrand-favicon-derivado-de-la-marca

La app MUST declarar un favicon SVG derivado del isotipo del wordmark (`#28B7C7`), servido desde la
convención de íconos del App Router. Figma no tiene nodo de favicon: el asset MUST marcarse en el
propio archivo como **pendiente de confirmación de marketing**, para que reemplazarlo no requiera
redescubrir su origen.

#### Scenario: el layout expone un ícono SVG

- **GIVEN** el árbol de `app/` después de este cambio
- **WHEN** se resuelve el ícono de la app
- **THEN** existe un SVG cuyo fill de marca es `#28B7C7` y que declara su estado pendiente
- _Verificación vitest:_ `test_app_icon_is_an_svg_derived_from_the_brand_mark` — **a crear**

### Requirement: rebrand-alcance-excluye-pantallas-de-administracion

Usuarios, Roles y permisos, Gestión de fuentes y la bitácora de sincronización MUST NOT cambiar de
markup ni de escala tipográfica en este cambio; solo heredan los valores nuevos de token.

#### Scenario: las suites de las pantallas excluidas pasan sin edición

- **GIVEN** los tests existentes de esas cuatro pantallas
- **WHEN** corren después del cambio
- **THEN** pasan sin modificación
- _Verificación:_ suite completa de la fase de gates; `git diff --stat` no toca sus componentes
