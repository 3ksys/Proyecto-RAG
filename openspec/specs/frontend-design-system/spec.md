# Especificación frontend-design-system

> **Producido al archivar.** Esta spec nació enteramente del delta de
> `figma-shell-home-migration` (lote #1) y fue extendida al archivar
> `figma-support-agent-migration` (lote #2a).
>
> **Convención de encabezados:** una spec principal no es un delta, así que la distinción
> `ADDED` / `MODIFIED` deja de tener sentido una vez integrada — todo requirement que sobrevive es
> simplemente un requirement. El encabezado `## ADDED Requirements` del delta se colapsa
> en un único **`## Requirements`**.

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad | Aporte |
|---|---|---|---|
| `figma-shell-home-migration` | base | design.md — Decisiones 1-6; tareas Fase 1, 2, 3, 5, 9 | 10 `ADDED` |
| `figma-support-agent-migration` | lote #2a | design.md — Decisión 2 (tokens), Decisión 5 (`labelHidden`); tareas Fase 0, 1, 4, 8 | 3 `ADDED` + 2 `MODIFIED` |
| | | **Total** | **13 requirements** |

> El aporte del lote #1 figuraba como «7 `ADDED`» en la primera versión de esta tabla, mientras
> el mapa de abajo enumeraba 10 requirements. Corregido a 10 al archivar el lote #2a: el conteo
> de la tabla era el equivocado, no el mapa.

### Mapa requirement → origen

| # | Requirement | Origen final | Resolución |
|---|---|---|---|
| 1 | `m3-dark-root-tokens` | `openspec/changes/figma-shell-home-migration/specs/frontend-design-system/spec.md:12` | intacto |
| 2 | `m3-error-warning-scheme-defined` | ídem:54 | intacto |
| 3 | `radius-typography-and-elevation-foundation` | ídem:77 | intacto |
| 4 | `transitional-token-aliasing` | ídem:123 | intacto |
| 5 | `no-hardcoded-color-literals` | ídem:139 | intacto |
| 6 | `no-dead-css-ledger` | `openspec/changes/figma-support-agent-migration/specs/frontend-design-system/spec.md:96` | **`MODIFIED` por el lote #2a** — reemplaza el cuerpo del lote #1 y **sustituye el `Registro de bajas`** por el recuento posterior a las bajas D1/D7 |
| 7 | `textfield-primitive-lands-adoption-deferred` | ídem:180 | **`MODIFIED` por el lote #2a** — la lista de call sites diferidos baja de 6 a 3 |
| 8 | `native-control-themed-background` | `openspec/changes/figma-shell-home-migration/…:220` | intacto (el lote #2a lo verificó sin delta — ver nota al final) |
| 9 | `aria-current-exclusivity` | ídem:249 | intacto |
| 10 | `brand-mark-tokenization-exception` | ídem:266 | intacto |
| 11 | `m3-batch2a-token-additions` | `openspec/changes/figma-support-agent-migration/specs/frontend-design-system/spec.md:5` | `ADDED` por el lote #2a |
| 12 | `no-light-mode-token-literal-guard` | ídem:43 | `ADDED` por el lote #2a |
| 13 | `textfield-supports-visually-hidden-label` | ídem:70 | `ADDED` por el lote #2a |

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
`components/molecules/CollectionSelector.tsx`,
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

El chequeo `hasLiveConsumer` MUST reconocer un consumidor vivo también cuando la clase aparece
con un modificador de opacidad de Tailwind (p.ej. `text-nav-foreground/70`) o con un prefijo de
variante — hoy ese lookahead produce un **falso huérfano**: `AppNav.tsx` consume
`text-nav-foreground/70` y `UserMenuClient.tsx:106` consume `--nav` vía
`focus-visible:ring-offset-nav`, ambos consumidores reales que el guard actual no reconoce. Este
lote corrige ese punto ciego. D1 (baja de `DocumentsSidebar.tsx`, 3 ocurrencias de `--danger` en
líneas 65/238/241) y D7 (baja del uso de `--nav`/`--nav-foreground` en `ChatPanel.tsx:125,149`)
retiran consumidores reales sin llevar a ninguno de los dos tokens a cero — `--danger` conserva
sus otros consumidores listados, y `--nav`/`--nav-foreground` conservan `AppNav.tsx` y
`UserMenuClient.tsx` una vez corregido el punto ciego — así que ninguna entrada nueva de ledger
es necesaria por esas dos bajas en sí mismas.

(Previamente: `hasLiveConsumer` no reconocía modificadores de opacidad ni prefijos de variante,
lo que podía reportar un token con consumidor real como huérfano.)

El chequeo MUST ignorar los **comentarios** al decidir si un token tiene consumidor vivo, y al
extraer los alias declarados. Una mención en prosa no es un consumidor: `ChatPanel.tsx` nombra
`bg-nav` dos veces en comentarios, justamente para explicar que deliberadamente NO usa ese token,
y `globals.css` documenta la forma `--x: var(--y);` dentro de un comentario de cabecera. Sin el
strip, lo primero mantiene vivo un token muerto y lo segundo hace extraer un alias fantasma que
ninguna CSS declara — y el fantasma quedaba satisfecho por otra mención en comentario
(`centre-x` en `HomeClient.tsx`), así que dos defectos se cancelaban entre sí y el gate quedaba
verde por coincidencia.

Además, el gate MUST afirmar la implicación en **ambas direcciones**. Afirmar solo que los tokens
ledgereados no aterrizaron deja el converso sin cubrir: un token puede aterrizar sin consumidor
y sin entrada de ledger con todos los gates verdes. Todo token que aterriza MUST tener un
consumidor real, o MUST estar registrado con su razón en una lista explícita de aterrizados sin
consumidor.

#### Registro de bajas (recuento tras el lote #2a)

`tests/unit/token-ledger.test.ts` es el gate ejecutable real; esta tabla es documentación de
apoyo, recontada al cierre de este lote. Reemplaza el recuento del lote #1: D1 borró
`DocumentsSidebar.tsx` y D7 retiró el uso de `--nav`/`--nav-foreground` de `ChatPanel.tsx`, así
que cinco de las referencias que la tabla anterior listaba como vivas ya no existen.

| Token | Alias target | Consumidores vivos (file:line) | Baja prevista |
|---|---|---|---|
| `--nav` / `--nav-foreground` | `--card` / `--card-foreground` | `components/molecules/AppNav.tsx:110` (`text-nav-foreground/70`), `components/organisms/UserMenuClient.tsx:137` (`focus-visible:ring-offset-nav`) | **No es candidato a baja todavía** — 2 consumidores en 2 archivos, bajó de 4 en 3: las dos ocurrencias de `ChatPanel.tsx` (antes 125 y 149) las retiró D7. Baja cuando `AppNav.tsx` y `UserMenuClient.tsx` migren a `--card`/`--card-foreground` directamente — sin fecha asignada, fuera de alcance de este cambio |
| `--cta` / `--cta-foreground` / `--cta-hover` | `--primary` / `--primary-foreground` / (derivado) | `app/(auth)/login/page.tsx:104`, `components/molecules/DuplicateNameDialog.tsx:193`, `components/organisms/ChatComposer.tsx:92,93`, `components/organisms/CreateSourceForm.tsx:622,731` | **No es candidato a baja todavía** — 6 ocurrencias en 4 archivos. Los mismos 4 archivos que el recuento anterior; las líneas se movieron por el reskin del composer. Baja cuando los cuatro migren a `--primary`/`--primary-foreground` |
| `--danger` / `--danger-foreground` | `--destructive` / `--destructive-foreground` | `components/atoms/ConfidenceBadge.tsx:85`, `components/molecules/DeleteConfirmDialog.tsx:146,165`, `components/molecules/DuplicateNameDialog.tsx:161`, `components/molecules/SourceConfigFields.tsx:217`, `components/molecules/SourceList.tsx:61,260,291`, `components/organisms/CreateSourceForm.tsx:706,710`, `components/organisms/SourcesPanel.tsx:145` | 11 ocurrencias en 7 archivos, bajó de 14 en 8: las tres de `DocumentsSidebar.tsx` (65/238/241) desaparecieron con el archivo. Baja cuando sus consumidores adopten `destructive` directamente |

**Total `--nav`/`--cta`: 8 ocurrencias vivas en 6 archivos** (`AppNav.tsx`, `UserMenuClient.tsx`,
`login/page.tsx`, `DuplicateNameDialog.tsx`, `ChatComposer.tsx`, `CreateSourceForm.tsx`).

#### Scenario: una mención en un comentario no cuenta como consumidor vivo

- **GIVEN** un token cuyas únicas apariciones textuales están dentro de comentarios
- **WHEN** `hasLiveConsumer` lo evalúa
- **THEN** lo reporta como huérfano, no como vivo
- _Verificación vitest:_ `test_has_live_consumer_ignores_comments` y
  `test_extract_aliases_ignores_documented_examples`

#### Scenario: un token que aterriza sin consumidor y sin razón registrada falla el gate

- **GIVEN** el set de tokens que este lote aterrizó
- **WHEN** el gate evalúa cada uno
- **THEN** cada uno tiene un consumidor real, o una razón registrada explícita
- _Verificación vitest:_ `test_every_landed_batch_2a_token_has_a_consumer_or_a_recorded_reason` y
  `test_landed_without_consumer_exemptions_are_neither_stale_nor_empty`

#### Scenario: el grep confirma cero tokens huérfanos después de este lote

- **GIVEN** el set de tokens completo una vez que aterriza este lote
- **WHEN** se busca por grep cada nombre de token en `apps/frontend/**/*.tsx`
- **THEN** cada token tiene ≥1 consumidor, o está listado en el registro de bajas
- _Verificación vitest (existente):_ gate de `token-ledger.test.ts`

#### Scenario: un consumidor con modificador de opacidad cuenta como vivo

- **GIVEN** un token consumido únicamente como `text-nav-foreground/70`
- **WHEN** `hasLiveConsumer` lo evalúa
- **THEN** lo reconoce como consumidor vivo, no como huérfano
- _Verificación vitest:_ `test_has_live_consumer_recognizes_opacity_modifier_and_variant_prefix`
  (RED primero: el test debe demostrar que hoy ese caso se reporta como huérfano)

### Requirement: textfield-primitive-lands-adoption-deferred

MUST construirse un nuevo primitivo `components/ui/text-field.tsx` que respete la
estructura de text-field de Figma (label, contenido, icono trailing opcional, texto
de apoyo opcional). MUST NOT adoptarse en los call sites de input artesanales existentes que
siguen en pie después de este lote.

La lista de call sites diferidos cambia en este lote por dos causas independientes, verificadas
contra `LEGACY_INPUT_FILES` en `tests/unit/components/text-field.test.tsx`: D5 saca a
`ChatComposer.tsx` de la lista (adopta `TextField`); D1 elimina los archivos
`DocumentsSidebar.tsx` y `DocSearchInput.tsx` por completo, así que también salen de la lista —
no porque migren, sino porque dejan de existir, y su sola presencia en la lista haría que el
test lance una excepción de archivo no encontrado en vez de fallar limpio. La lista de diferidos
que sobrevive es `ChatPanel.tsx`, `CreateSourceForm.tsx`, `SourceConfigFields.tsx` (3 archivos).
Esto corrige la proyección de la propuesta ("5 call sites artesanales restantes"), que no había
descontado las dos bajas de D1 contra la migración de D5 — 6 originales − 1 migrado (D5) − 2
eliminados (D1) = 3.

(Previamente: la lista de diferidos tenía 6 archivos: `ChatPanel`, `ChatComposer`,
`CreateSourceForm`, `SourceConfigFields`, `DocumentsSidebar`, `DocSearchInput`.)

> **Corrección de la enumeración, posterior al delta (VER-003 / `RELI-006`).** La lista real del
> árbol entregado tiene **2** archivos, no 3: la entrada `ChatPanel.tsx` era **vacua desde su
> origen** —ese archivo no renderiza ningún `<input>`, su campo siempre vivió en
> `ChatComposer.tsx`— y `RELI-006` la retiró, agregando el guard compañero
> `test_every_legacy_input_entry_actually_has_a_hand_rolled_input` para que no vuelva a entrar.
> La aritmética correcta es 6 − 1 migrado (D5) − 2 eliminados (D1) − 1 vacuo = **2**
> (`CreateSourceForm.tsx`, `SourceConfigFields.tsx`). El MUST normativo se cumple en ambas
> lecturas (ninguno de los archivos con input artesanal importa `TextField`); lo que quedó
> desactualizado es la enumeración descriptiva del párrafo anterior, que el delta no alcanzó a
> reconciliar antes del archivo. Se conserva el texto del delta tal como se aprobó y se registra
> la corrección acá, en vez de reescribir un requirement que el delta no autorizó a cambiar.

#### Scenario: TextField renderiza label, contenido e icono trailing opcional

- **GIVEN** `components/ui/text-field.tsx`
- **WHEN** se renderiza con un label y una prop de icono trailing
- **THEN** ambos renderizan según la estructura de text-field de Figma
- _Verificación vitest (existente, sin cambios):_ `test_text_field_primitive_renders_label_and_trailing_icon`

#### Scenario: los tres call sites artesanales restantes quedan intactos, sin excepción por archivo faltante

- **GIVEN** `ChatPanel.tsx`, `CreateSourceForm.tsx` y `SourceConfigFields.tsx` después de este
  lote, con `LEGACY_INPUT_FILES` recortado a esos tres
- **WHEN** se inspecciona el diff
- **THEN** ninguno de los tres importa ni renderiza `TextField`, y el test no lanza excepción
  por intentar leer `DocumentsSidebar.tsx`/`DocSearchInput.tsx` (ya eliminados)
- _Verificación vitest:_ `test_text_field_primitive_not_imported_by_remaining_legacy_inputs`
  (reemplaza a `test_text_field_primitive_not_imported_by_legacy_inputs` — mismo test, con
  `LEGACY_INPUT_FILES` recortado a los 3 archivos vigentes)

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
- _Verificacion vitest:_ `test_sidebar_consultas_renders_the_redesigned_inicio_variant` (`AppSidebar.test.tsx`, asserts `getByRole("img", { name: "Tekiio" })`) — reapuntado desde `test_sidebar_consultas_renders_inicio_variant`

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
token existente (Contract punto 7).

#### Scenario: cada token que aterriza resuelve al valor capturado

- **GIVEN** los tokens de este lote que tienen un consumidor real verificado
- **WHEN** se inspeccionan en `globals.css`/`tailwind.config.ts`
- **THEN** cada uno resuelve al valor hex/px/tipográfico capturado en `figma-context.md`
- _Verificación vitest:_ `test_batch_2a_landed_tokens_resolve_to_captured_figma_values`

#### Scenario: ningún token de este lote aterriza sin consumidor real

- **GIVEN** los 13 tokens capturados
- **WHEN** se verifica cada uno contra el grep className-first de `no-dead-css-ledger`
- **THEN** todo token que aterriza tiene ≥1 consumidor real, y todo el que no lo tiene queda
  en el registro de bajas/altas en vez de en `globals.css`
- _Verificación vitest:_ `test_batch_2a_tokens_without_a_consumer_are_ledgered_not_landed`

#### Scenario: la utilidad elevation-2 combina ambas capas de sombra

- **GIVEN** la utilidad `elevation-2` (aterriza — consumidor: panel del drawer)
- **WHEN** se inspecciona en el CSS compilado
- **THEN** incluye tanto `0 2px 6px 2px #00000026` como `0 1px 2px 0 #0000004D`
- _Verificación vitest:_ `test_elevation_2_utility_combines_both_shadow_layers`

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
> **VER-010 (SUGGESTION, abierto).** El escenario de `elevation-2` dice «se inspecciona en el CSS
> compilado» y `test_elevation_2_utility_combines_both_shadow_layers` inspecciona
> `tailwind.config.ts`. No es un falso verde: `sdd-verify` lo comprobó donde el escenario pide, en
> `.next/static/css/`, y `.shadow-m3-2` resuelve a
> `--tw-shadow: 0 2px 6px 2px #00000026, 0 1px 2px 0 #0000004d` con ambas capas presentes. Lo que
> difiere es el método del test respecto del que el escenario nombra.

### Requirement: no-light-mode-token-literal-guard

Un guard estático MUST prohibir cualquier literal `M3/sys/light/` en `apps/frontend`, en la
misma línea que `no-hardcoded-colors.test.ts`. El diseño es dark-only por decisión de producto;
el archivo de Figma contiene tokens del tema claro (`M3/sys/light/on-surface`, `.../primary`,
`.../secondary-container`, entre otros) que MUST NOT consumirse nunca. El guard discrimina por
NOMBRE de variable de Figma, no por valor hex: al menos un hex de modo claro
(`M3/sys/light/secondary-container` `#C7E1F1`) coincide con el hex de un token oscuro legítimo
que este lote sí aterriza (`Schemes/On Secondary Container`) — prohibir ese hex bloquearía
trabajo legítimo, así que el guard MUST NOT usar una lista de hexes prohibidos como único
criterio para ese caso.

#### Scenario: cero ocurrencias del literal M3/sys/light en el repo

- **GIVEN** el árbol de `apps/frontend` después de este cambio
- **WHEN** se busca por grep el patrón `M3/sys/light/`
- **THEN** no se encuentra ninguna coincidencia
- _Verificación vitest:_ `test_no_m3_sys_light_literal_exists_in_repo`

#### Scenario: el guard no bloquea un hex oscuro legítimo que coincide con uno claro

- **GIVEN** el token oscuro `Schemes/On Secondary Container` (`#c7e1f1`) landeado por este lote
- **WHEN** se corre el guard
- **THEN** no lo marca como ofensor, aun cuando ese mismo hex también aparece bajo
  `M3/sys/light/secondary-container`
- _Verificación vitest:_ `test_guard_does_not_flag_dark_token_sharing_a_light_theme_hex`

### Requirement: textfield-supports-visually-hidden-label

`TextField` MUST soportar una opción aditiva (prop opcional) que oculte visualmente su label
preservando la asociación de nombre accesible (`htmlFor`/`aria-labelledby`) — el composer de
Figma no muestra label visible. Omitir la opción MUST preservar el comportamiento actual
(label siempre visible) para todos los demás callers. El nombre accesible resultante MUST seguir
siendo el texto del `label` (p.ej. "Pregunta"), no un placeholder.

#### Scenario: la opción oculta el label visualmente sin perder el nombre accesible

- **GIVEN** `<TextField label="Pregunta" labelHidden />` (o prop equivalente)
- **WHEN** se renderiza
- **THEN** el label no es visible pero el input sigue expuesto por su nombre accesible
  "Pregunta" (`getByLabelText`/`getByRole("textbox", { name: /pregunta/i })`)
- _Verificación vitest:_ `test_text_field_hides_label_visually_while_preserving_accessible_name`

#### Scenario: el comportamiento por defecto no cambia

- **GIVEN** `<TextField label="Nombre" trailingIcon={<span data-testid="trailing-icon">*</span>} />`
  sin la opción de ocultar label
- **WHEN** se renderiza
- **THEN** el label es visible, igual que antes de este cambio
- _Verificación vitest (existente, sin cambios):_ `test_text_field_primitive_renders_label_and_trailing_icon`

---

### Requirement: selector-multiple-de-colecciones-accesible

`components/molecules/CollectionMultiSelector.tsx` MUST ser una molécula **pura** (sin hooks de datos,
sin stores, sin HTTP; sólo estado local de apertura y foco) que recibe el conjunto de colecciones, la
selección y un callback de cambio. MUST NOT agregar dependencias.

- **Disparador**: un `<button>` con `aria-haspopup="listbox"`, `aria-expanded` y `aria-controls`
  apuntando al panel. Su rótulo visible MUST ser "Todas las colecciones" **sólo** cuando la selección
  es el "todas" simbólico (`"all"`), el **nombre** cuando hay una, "N colecciones" cuando hay varias
  —aunque cubran todo el conjunto actual—, y "Ninguna colección" cuando no hay ninguna; su nombre
  accesible MUST incluir ese rótulo.
- **Panel**: `role="listbox"` con `aria-multiselectable="true"`. Cada colección es un
  `role="option"` con `aria-selected`. La primera opción es "Todas las colecciones", con
  `aria-checked` **tri-estado**: `true` **sólo** con el "todas" simbólico, `false` si no hay ninguna,
  `mixed` si hay una lista con alguna —también una lista que cubre todo el conjunto actual, porque no
  incluye la próxima colección—. Activarla con el "todas" simbólico deja la selección vacía;
  activarla en cualquier otro estado guarda el "todas" simbólico.
- **Teclado**: al abrir, el foco va a la primera opción. Flecha abajo/arriba mueven el foco,
  `Home`/`End` van a la primera/última, `Espacio` alterna la opción enfocada, `Escape` cierra y
  **devuelve el foco al disparador**. Flecha abajo sobre el disparador cerrado lo abre.
- **Click afuera** cierra el panel, con el mismo patrón `mousedown` sobre `document` que
  `ConversationListItemClient`/`UserMenuClient`.
- **Tokens**: sólo clases de token (`bg-popover`, `bg-background`, `border-input`, `text-foreground`,
  …), nunca literales de color ni tokens de modo claro; los checks visuales son `span` decorativos
  (`aria-hidden`), no `<input type="checkbox">`, así que no hay control nativo que pueda heredar la
  caja blanca del agente de usuario. Rigen `no-hardcoded-colors`, `no-light-mode-tokens`,
  `token-contrast`, `token-ledger` y `native-control-themed-background`.

#### Scenario: el disparador anuncia un listbox y su estado

- **GIVEN** el selector cerrado
- **WHEN** se lo activa
- **THEN** `aria-expanded` pasa de `false` a `true` y aparece un `listbox` multiselección
- _Verificación vitest:_ `test_multi_selector_trigger_exposes_listbox_popup_and_expanded_state`
  (`CollectionMultiSelector.test.tsx`)

#### Scenario: el rótulo dice todas, el nombre, o cuántas

- **GIVEN** tres colecciones
- **WHEN** la selección es todas, una, dos o ninguna
- **THEN** el rótulo es "Todas las colecciones", el nombre de la única, "2 colecciones" o
  "Ninguna colección"
- _Verificación vitest:_ `test_multi_selector_trigger_label_reflects_all_one_or_many`

#### Scenario: una lista que cubre todo el conjunto se muestra como lista

- **GIVEN** tres colecciones y la selección guardada como la lista de las tres
- **WHEN** se renderiza el selector
- **THEN** el rótulo es "3 colecciones", no "Todas las colecciones", y la fila Todas tiene
  `aria-checked="mixed"`
- **AND** activar la fila Todas guarda el "todas" simbólico y recién ahí el rótulo dice "Todas las
  colecciones"
- _Verificación vitest:_ `test_multi_selector_a_list_covering_every_collection_reads_as_a_list_not_all`

#### Scenario: las opciones exponen su selección

- **GIVEN** el panel abierto con una colección elegida de dos
- **WHEN** se leen las opciones
- **THEN** la elegida tiene `aria-selected="true"` y la otra `"false"`, dentro de un listbox con
  `aria-multiselectable="true"`
- _Verificación vitest:_ `test_multi_selector_listbox_is_multiselectable_with_aria_selected_options`

#### Scenario: la fila Todas es tri-estado

- **GIVEN** tres colecciones
- **WHEN** la selección es el "todas" simbólico, una lista con algunas, o ninguna
- **THEN** la opción "Todas las colecciones" tiene `aria-checked` `true`, `mixed` o `false`
- **AND** activarla con el "todas" simbólico deja la selección vacía, y con una lista guarda el
  "todas" simbólico
- _Verificación vitest:_ `test_multi_selector_all_row_is_tri_state`,
  `test_multi_selector_clicking_all_from_all_clears_and_from_mixed_selects_all`

#### Scenario: se opera con teclado

- **GIVEN** el panel abierto
- **WHEN** se usan flechas, `Home`, `End` y `Espacio`
- **THEN** el foco se mueve entre opciones y `Espacio` alterna la enfocada
- _Verificación vitest:_ `test_multi_selector_arrows_home_end_move_focus_and_space_toggles`

#### Scenario: Escape cierra y devuelve el foco

- **GIVEN** el panel abierto con el foco en una opción
- **WHEN** se pulsa `Escape`
- **THEN** el panel se cierra y el foco vuelve al disparador
- _Verificación vitest:_ `test_multi_selector_escape_closes_and_returns_focus_to_the_trigger`

#### Scenario: un click afuera cierra el panel

- **GIVEN** el panel abierto
- **WHEN** se hace click fuera del selector
- **THEN** el panel se cierra
- _Verificación vitest:_ `test_multi_selector_click_outside_closes`

---

## Nota no normativa — `native-control-themed-background` sin delta en el lote #2a

Verificado por el lote #2a (coherente con su `design.md`) y traído acá porque afecta la lectura
del requirement, no su texto: el allowlist tiene una sola entrada (`SourceConfigFields.tsx:227`,
`type="file"`), no afectada por D1 ni D5. El piso de completitud `totalControlsScanned >= 5` pasa
de un conteo real de 9 a 7 tras eliminar `DocSearchInput.tsx` (D1) y el `<input>` artesanal de
`ChatComposer.tsx` (D5) — 7 sigue siendo ≥ 5, así que el guard permanece en verde sin ningún
cambio de código ni de test. El lote #2a NO emitió delta para este requirement.
