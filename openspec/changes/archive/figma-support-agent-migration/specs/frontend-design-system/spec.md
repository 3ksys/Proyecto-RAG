# Delta for frontend-design-system

## ADDED Requirements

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

## MODIFIED Requirements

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
| `--danger` / `--danger-foreground` | `--destructive` / `--destructive-foreground` | `components/atoms/ConfidenceBadge.tsx:85`, `components/molecules/DeleteConfirmDialog.tsx:146,165`, `components/molecules/DuplicateNameDialog.tsx:161`, `components/molecules/SourceConfigFields.tsx:217`, `components/molecules/SourceList.tsx:61,247,278`, `components/organisms/CreateSourceForm.tsx:706,710`, `components/organisms/SourcesPanel.tsx:145` | 11 ocurrencias en 7 archivos, bajó de 14 en 8: las tres de `DocumentsSidebar.tsx` (65/238/241) desaparecieron con el archivo. Baja cuando sus consumidores adopten `destructive` directamente |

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

## Note — native-control-themed-background sin cambios

Verificado (coherente con `design.md`): el allowlist tiene una sola entrada
(`SourceConfigFields.tsx:227`, `type="file"`), no afectada por D1 ni D5. El piso de completitud
`totalControlsScanned >= 5` pasa de un conteo real de 9 a 7 tras eliminar `DocSearchInput.tsx`
(D1) y el `<input>` artesanal de `ChatComposer.tsx` (D5) — 7 sigue siendo ≥ 5, así que el guard
permanece en verde sin ningún cambio de código ni de test. Esta capability NO tiene un delta
para este requirement en este lote.
