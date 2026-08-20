# Design: figma-support-agent-migration (lote #2a)

> Espejo de Engram `sdd/figma-support-agent-migration/design`.
> Entradas: `proposal.md`, `exploration.md`, `reference/figma-context.md` (sustituto de Figma —
> esta fase no tiene herramientas MCP de Figma y no verificó nada contra el archivo),
> `reference/figma-metadata-raw.xml`.
> Alcance fijado: área de contenido sobre el shell del lote #1. La entidad conversación y todo
> lo que la necesita es del lote #2b.

## Enfoque técnico

Cuatro capas, de abajo hacia arriba:

1. **Guards primero.** Un guard nuevo anti-modo-claro y la corrección de un punto ciego real del
   `token-ledger` (ver Decisión 1), antes de tocar tokens.
2. **Tokens con consumidor.** De los 13 tokens capturados aterrizan **7**; los otros 6 quedan
   registrados en el ledger con su razón (Decisión 2). Ningún token huérfano.

   > **Corrección del orquestador.** Esta línea decía "aterrizan 6 … los otros 7", con los
   > números invertidos respecto de la tabla de la Decisión 2, que marca **Aterriza** en las
   > filas 1, 4, 5, 9, 10, 11 y 12 — siete tokens. Detectado por `sdd-spec` al reconciliarse
   > contra este documento y verificado contando las filas. Importa porque quien implemente
   > desde la prosa aterrizaría un token de menos y el ledger no cerraría.
3. **Primitivas.** `components/ui/tooltip.tsx` (Radix) + moléculas puras de feedback y drawer,
   todas testeables sin `ChatPanel`.
4. **Cableado.** `ChatPanel` deriva la fase, monta un único drawer y guarda el feedback; la ruta
   pasa a una sola columna y se dan de baja los 4 archivos de D1.

La máquina de estados **no** introduce estado nuevo: se **deriva** del estado que ya existe
(`history.length`, `isPending`, y el borrador local del composer). Esa es la costura que hace
cada unidad testeable behaviour-first.

## Correcciones verificadas a artefactos previos

| Afirmación previa | Evidencia | Corrección |
|---|---|---|
| «D1 le quita consumidores vivos a `--danger`» | `rg` sobre `*.tsx`: `ConfidenceBadge:85`, `CreateSourceForm:710`, `DeleteConfirmDialog:146,165`, `SourceList:61,247,278`, `DuplicateNameDialog:161`, `SourcesPanel:145`, `SourceConfigFields:217` | Cierto pero **inocuo**: `--danger`/`--danger-foreground` conservan 9 consumidores fuera de `DocumentsSidebar`. **Sin entrada de ledger.** |
| «D7 le quita consumidores vivos a `--nav`» | `UserMenuClient.tsx:137` usa `focus-visible:ring-offset-nav` | `--nav` conserva consumidor. **Sin entrada de ledger.** |
| «`--nav-foreground` queda huérfano» | `AppNav.tsx:110` usa `text-nav-foreground/70` | Tiene consumidor **real**; lo que falla es el guard: el lookahead de `hasLiveConsumer` (`token-ledger.test.ts:42`) no admite el modificador de opacidad `/70`. Es un **falso huérfano**: bug del guard, no muerte del token (Decisión 1). |
| «13 tokens nuevos» + «cero tokens huérfanos» | requirement `no-dead-css-ledger` (`openspec/specs/frontend-design-system/spec.md:222`) | Incompatibles tal cual. Aterrizan 6 (Decisión 2). |
| D4: «el correctivo de `ModuleCard` depende de los tokens de #2a» | `Static/Title Large` es `fontSize` de Tailwind (exento por precedente, lote 13 finding #8); `On Secondary Fixed` es token de color y **no tiene consumidor en #2a** | El orden de D4 se conserva (correctivo posterior). Se invierte solo **dónde** aterriza `--on-secondary-fixed`: lo trae el correctivo junto con su consumidor, para que #2a no quede con un token huérfano. |
| «los 4 fallos E2E son por `projectIds.length > 1`» | `analyst-flow.spec.ts` tiene 4 tests y los 4 empiezan en `getByRole("combobox")` (líneas 47-49, 92-94, ~116, ~150); la ruta solo renderiza `ProjectSelector` si `projectIds.length > 1` (`chat/page.tsx:75`) | Consistente. **Además** `analyst-flow.spec.ts:70-77` espera un link con nombre accesible `s3://mobeats-kb/teoria-musical.pdf` y `#2`, formato que **solo** produce `SourceCitation.tsx:28` — componente con **cero consumidores de producción**. Esa aserción está rota por una segunda causa, hoy inalcanzable. Por eso el control E2E se captura **con motivo por test**, no solo con el conteo. |
| «revisar el allowlist de `native-control-themed-background`» | el allowlist tiene una sola entrada: `SourceConfigFields.tsx:227` (input `type="file"`) | **No cambia.** El piso `totalControlsScanned >= 5` pasa de 9 a 7 controles (se van `DocSearchInput` y el `<input>` artesanal del composer): sigue en verde. |

## Decisiones de arquitectura

### Decisión 1 — El guard anti-modo-claro es por **nombre de variable**, no por hex; y el ledger se corrige

**Elección**: `tests/unit/no-light-mode-tokens.test.ts` prohíbe (a) la cadena literal
`M3/sys/light` en cualquier `.tsx`/`.css`/`.ts` de `apps/frontend`, y (b) los hexes
`#171C1E` y `#20B7C6`. **No** prohíbe `#C7E1F1`.
**Alternativa rechazada**: prohibir los tres hexes de modo claro.
**Razonamiento**: `M3/sys/light/secondary-container` es `#C7E1F1`, **el mismo hex** que
`Schemes/On Secondary Container` del esquema oscuro, que este lote sí aterriza. El hex no
discrimina para ese token; prohibirlo bloquearía trabajo legítimo. La discriminación para ese
caso la da la aserción por nombre en `tokens.test.ts`.

En el mismo trabajo se corrige `hasLiveConsumer` en `token-ledger.test.ts` para reconocer el
modificador de opacidad de Tailwind (`text-x/70`) y el prefijo de variante. RED primero: un test
que demuestre que un token consumido **solo** como `text-nav-foreground/70` hoy se reporta como
huérfano.

### Decisión 2 — Aterrizan 6 de los 13 tokens; los otros 7 van al ledger

| # | Token capturado | Decisión en #2a | Consumidor / razón |
|---|---|---|---|
| 1 | `Schemes/On Secondary Container` `#c7e1f1` | **Aterriza** `--on-secondary-container` (`203 60% 86%`) + color Tailwind | badge numerado de la card de fuente (elección razonada, ver Supuesto A) |
| 2 | `Schemes/On Background` `#dee4e4` | Ledger | indistinguible de `--foreground` `#dee3e6`; aterriza cuando un nodo pruebe un uso distinto |
| 3 | `Schemes/On Secondary Fixed` `#10181d` | Ledger | sin consumidor en #2a; lo trae el correctivo de `ModuleCard` |
| 4 | `Corner/Large` 16 | **Aterriza** `borderRadius["m3-lg"]` | contenedor de la card de fuente |
| 5 | `Corner/Extra-large` 28 | **Aterriza** `borderRadius["m3-xl"]` | contenedor del `TextField` del composer |
| 6-8 | `space-025` 2, `space-050` 4, `space-250` 20 | Ledger | la escala por defecto de Tailwind ya da 2/4/20px (`0.5`/`1`/`5`); una clave custom sería **config muerta**, prohibida por el mismo criterio con que la spec rechazó una clave `full` |
| 9 | `Static/Title Large` 22/28 | **Aterriza** `fontSize["title-lg"]` | ninguno todavía — costura anti-deriva, precedente `body-lg`/`label-lg` |
| 10 | `Static/Title Medium` 16/24/.15 | **Aterriza** `fontSize["title-md"]` | nombre de archivo en la card de fuente |
| 11 | `Static/Label Small` 11/16/.5 | **Aterriza** `fontSize["label-sm"]` | «N fragmento(s)» |
| 12 | `M3/Elevation Light/2` | **Aterriza** `boxShadow["m3-2"]` | panel del drawer |
| 13 | `State Layers/On Surface/Opacity-10` `#e6e0e91a` | Ledger | se expresa como `bg-foreground/10`. `#e6e0e9` es el on-surface *baseline* de M3, no el nuestro (`#dee3e6`): declararlo crearía un segundo on-surface casi idéntico, exactamente la deriva que la capa de tokens existe para evitar |

Radios: la escala t-shirt ya está sesgada (`2xl` = 20px = *Large-increased*), así que 16 y 28
no caben sin invertirla. Se usan claves con prefijo M3 explícito (`rounded-m3-lg`,
`rounded-m3-xl`): procedencia legible y visible por grep para el ledger. Rechazado: renumerar la
escala (rompe consumidores shipeados) y `rounded-[16px]` (esquiva la escala y el test de config).

`--on-secondary-container` con `--accent-foreground` (`#09293b`) da ~11.1:1. Como en el lote #1,
`token-contrast.test.ts` afirma el **HSL shipeado**, no el hex: `hsl(203 60% 86%)` renderiza
`#c6e0f0`, un punto por canal de deriva por redondeo.

### Decisión 3 — La máquina de estados es **derivada** y de **dos niveles**

**Elección**: una función pura `deriveQueryPhase` en `lib/chat/queryPhase.ts` para la fase del
**transcript** (`empty | processing | answered`), y la fase del **composer**
(`idle | typing | disabled`) local a `ChatComposer`.
**Alternativas rechazadas**: (a) `useReducer` con una máquina explícita de 4 estados en
`ChatPanel`; (b) subir el borrador del composer a `ChatPanel`; (c) un store zustand.
**Razonamiento**: los estados 1 y 2 de Figma (`vacío` / `escribiendo`) son **idénticos salvo el
composer** (`figma-context.md`: «Idéntico al vacío, salvo el composer»). Por lo tanto
`escribiendo` no es una fase del transcript: es estado local del composer. Subir el borrador
re-renderizaría todo el transcript en cada tecla, y un reducer duplicaría información que
`history.length` y `isPending` ya determinan — dos fuentes de verdad para lo mismo. Un store no
tiene segundo consumidor.

```
                 submit                    onSuccess
   empty ──────────────────► processing ──────────────► answered
     ▲                          │  ▲                        │
     │ nuevo chat               │  └──── submit ────────────┘
     └──────────────────────────┘   (chip de seguimiento o composer)

   composer (local, no afecta al transcript):
     idle ──(draft.length > 0)──► typing        disabled ⇐ fase === processing
```

Precedencia: `processing` gana sobre `answered` (`isPending` primero). El bucle
`answered → processing` es lo que hace que los chips de seguimiento y el composer compartan una
única ruta de envío, la que ya existe (`handleSubmit`).

**Invariante que el diseño impone**: en cada fase existe **exactamente un** nodo
`role="status"`. Hoy el `Spinner` vive dentro del botón *Enviar* (`ChatComposer:80`) y el
transcript usa tres puntos animados sin rol. Al llevar el `Spinner` al transcript (lo que pide
Figma) habría **dos** `role="status"` y `getByRole("status")` de
`ChatPanel.test.tsx:118` fallaría por múltiples coincidencias. Por eso el `Spinner` **sale** del
botón. La fila de «Procesando…» se condiciona a `fase === processing` **sola**, no a
`isPending && pendingQuestion`, para que `test_spinner_visible_when_is_pending_true` (que no
envía nada, `pendingQuestion === null`) siga en verde. La burbuja del usuario es un condicional
aparte sobre `pendingQuestion`.

Reuso vs. reescritura, por componente:

| Componente | Veredicto | Cambio |
|---|---|---|
| `ChatPanel.tsx` | Reuso + extensión | deriva fase; `EmptyQueryState` en vacío; `Spinner` en lugar de los 3 puntos; burbuja `bg-accent text-accent-foreground` (D7); dueño del drawer y del feedback; se va `onContextChange` |
| `ChatComposer.tsx` | Reuso + modificación | adopta `TextField` (D5) con label oculto; se va el `Spinner` del botón; se conserva «＋ Nuevo chat» (D6) |
| `MessageBubble.tsx` | Reuso, props **aditivas** | `onOpenSources?` (convierte el pill existente en botón «Fundamentado en N fuentes ›») y `actions?` (cuando viene, sustituye la fila de badges). Sin props = DOM de hoy |
| `FollowUpChips.tsx` | Reuso + prop aditiva | `layout?: "wrap" \| "two-plus-one"`, default `"wrap"` |
| `SourceGroupList.tsx` | Reuso + extensión aditiva | badge circular, icono de link, clamp a 2 líneas, par reposo/hover. Sus tests afirman `data-testid` y texto, no clases de forma: siguen en verde |
| `atoms/Spinner.tsx` | Reuso **sin cambios** | cambia de lugar, no de contrato |

### Decisión 4 — El drawer: organismo puro, estado en `ChatPanel`, **un solo** drawer montado

**Elección**: `components/organisms/SourcesDrawer.tsx` puro (`sources`, `open`, `onOpenChange`),
sobre `components/ui/sheet.tsx`; `ChatPanel` guarda
`openSourcesForMessageId: number | null`.
**Alternativas rechazadas**: (a) el estado dentro de cada `MessageBubble`; (b) dentro de una
molécula `AnswerActions`.
**Razonamiento**: el sheet es modal con overlay, así que solo puede haber uno abierto. Con el
estado por burbuja habría N overlays montables y `role="dialog"` duplicados en el transcript,
además de volver stateful una molécula que hoy es pura. Sin `*Client`: el drawer no lee ningún
store, así que la frontera de pureza del lote #1 no pide wrapper.

Datos: `groupSources(msg.response.sources)` — el mismo helper puro que ya usa `MessageBubble`.
**Cero fetch.**

**Los dos estados de la card** (`1873:18782`) se implementan como el par **reposo / hover-focus**
del mismo componente: reposo = borde visible + `text-muted-foreground`; hover/focus = fondo
sólido + `text-foreground`.
**Alternativa rechazada**: una prop `dimmed` orientada a datos. En #2a el drawer recibe datos
completos y sin latencia: no existe ningún estado del modelo que pueda poner `dimmed=true`, así
que la prop nacería muerta — prohibido por el criterio de no-código-muerto. Queda como
Supuesto B.

### Decisión 5 — El tooltip: `aria-label` es la descripción; el tooltip es su duplicado visible

**Elección**: `components/ui/tooltip.tsx` (envoltorio Radix con la forma de `sheet.tsx`/
`dialog.tsx`) + `components/molecules/IconTooltipButton.tsx` con contrato
`{ description, icon, onClick, pressed?, className? }`. El `<button>` lleva
`aria-label={description}`; el contenido Radix muestra **la misma cadena**.
**Alternativa rechazada**: depender del `aria-describedby` que Radix cablea solo mientras el
tooltip está abierto.
**Razonamiento**: una descripción que solo existe mientras el tooltip está abierto no se anuncia
de forma fiable en un control **solo-icono**, que además necesita un nombre accesible sí o sí.
Con `aria-label` el anuncio está garantizado al recibir foco, en cualquier AT, abierto o cerrado;
el tooltip aporta la fidelidad visual con Figma. Los tests lo verifican por **comportamiento**
(`toHaveAccessibleName`, apertura con `Tab`, cierre con `Escape`, y que la cadena no se anuncie
dos veces con el tooltip cerrado), no por internals de Radix — que esta fase **no** pudo
verificar (la dependencia no está instalada y no hay acceso a documentación).

`TooltipProvider` se monta **dentro** de `IconTooltipButton`, no en `(app)/layout.tsx`:
las 5 instancias viven en dos subárboles distintos (respuesta y drawer) y meter todo el shell
—propiedad del lote #1— en contexto de Radix por 5 controles es acoplamiento innecesario. Costo
aceptado y declarado: se renuncia al agrupamiento de delays entre controles hermanos, un detalle
de M3 que ninguna spec exige.

Copy, verbatim de `figma-context.md`: `thumb up` → `Marcar como útil`; `thumb down` →
`Marcar como no relevante`; card de fuente → `Fragmento utilizado para generar esta respuesta`.

### Decisión 6 — El control ⓘ **consume** `ConfidenceBadge` y `UsageBadge`

**Elección**: el contenido del tooltip ⓘ renderiza los dos átomos existentes tal cual.
**Alternativas rechazadas**: (a) re-presentar los datos con un formateador nuevo; (b) reemplazar
los átomos.
**Razonamiento**: el string de `1873:18813` es exactamente
`ConfidenceBadge` (`Alta · 0.99`) + `UsageBadge` (`3344 tokens (entrada 2854 · salida 490) ·
~US$0.0053 · <model>`). Un formateador nuevo sería la **tercera** copia del mapeo
confianza→label (después del componente y de las claves i18n sin cablear que documenta
`ConfidenceBadge.tsx:20-31`) y perdería `data-variant`. Reemplazarlos rompería sus suites y sus
`data-testid`.

**Desvío declarado**: el label visible queda largo — «Alta concordancia de búsqueda · 0.99» en
vez del «Alta · 0.99» de Figma. Es deliberado: el label largo fue una corrección explícita
(`tabular-aggregation-guard` D4 — el score mide concordancia de recuperación, no confianza en la
respuesta) y «Alta» sola reintroduce el malentendido que esa decisión arregló.

**Consecuencia E2E que hay que registrar**: al mover los badges dentro del ⓘ dejan de estar
visibles por defecto. `analyst-flow.spec.ts:80-81` y las aserciones equivalentes de los otros
tres tests dependen de que estén visibles. Hoy los 4 tests **fallan antes**, en el combobox, así
que esas líneas son inalcanzables; este lote las actualiza igual (misma intención: abrir el ⓘ y
después afirmar el contenido) para no dejar una trampa al lote que arregle el selector.

**Nombre accesible del ⓘ**: `Confianza y consumo`, **interino**. Las dos palabras vienen de
artefactos existentes (`confidence-badge` y el nombre de frame `info consumo tooltip`), no de una
invención de copy; el literal capturado para `1873:18809` está duplicado y no se usa
(Supuesto C).

### Decisión 7 — El feedback no se persiste: `useState` en `ChatPanel`, misma vida que el historial

**Elección**: `feedback: Record<number, "up" | "down">` en `ChatPanel`; al hacer click se setea
el valor, el control queda `aria-pressed`, y se renderiza la confirmación
`role="status"` con `Gracias, tu feedback nos ayuda a mejorar las respuestas`. Sin red, sin
`localStorage`, sin log.
**Alternativas rechazadas**: (a) `localStorage`; (b) un `POST` a un endpoint que no existe.
**Razonamiento**: no hay endpoint (`query.py` es stateless) ni tabla. `localStorage` crearía la
**ilusión** de persistencia sobre datos que nadie consume y sin política de retención — una
decisión de privacidad que pertenece al #2b junto con el endpoint real. Se pierde al refrescar,
exactamente igual que `history` (`ChatPanel.tsx:83`): ninguna inconsistencia nueva.

La confirmación **no** se autodescarta: persiste mientras el mensaje tenga feedback. Un timer
agregaría comportamiento que Figma no especifica y exigiría fake timers para testear.

### Decisión 8 — Adopción de `TextField` por extensión aditiva de una sola prop

**Elección**: `TextField` gana `labelHidden?: boolean` (label `sr-only`); `ChatComposer` lo
adopta con `label="Pregunta"` y `placeholder="Escribí tu pregunta..."`.
**Razonamiento**: el nombre accesible sigue siendo «Pregunta», así que
`ChatComposer.test.tsx` (`getByRole("textbox", { name: /pregunta/i })`) queda en verde sin
tocarse, y el placeholder literal se **conserva** porque cinco aserciones E2E lo usan como
selector (`analyst-flow` ×4, `viewer-flow` ×1) y el placeholder del composer de Figma **no fue
capturado**. La extensión es trivial y aditiva: D5 se cumple sin override.

El guard `test_text_field_primitive_not_imported_by_legacy_inputs`
(`tests/unit/components/text-field.test.tsx:95-116`) hace `readFileSync` sobre
`DocumentsSidebar.tsx` y `DocSearchInput.tsx`: cuando D1 los borre, el test **lanza excepción**,
no falla limpio. Su lista MUST actualizarse en la misma unidad que las bajas, dejando los 3 call
sites artesanales que siguen diferidos.

## Flujo de datos

```
  usuario ─► ChatComposer (draft local)
                │ onSubmit(question)
                ▼
            ChatPanel.handleSubmit ──► useQueryKnowledge.mutate ──► POST /query
                │                                                      │
                │ pendingQuestion / isPending                           │ QueryResponse
                ▼                                                       ▼
            deriveQueryPhase ──► empty | processing | answered ◄── history[]
                │                                                       │
    ┌───────────┼───────────────────────┬───────────────────────────────┘
    ▼           ▼                       ▼
EmptyQueryState  Spinner+«Procesando»   MessageBubble
 + FollowUpChips                         ├─ pill «Fundamentado en N fuentes ›» ──► openSourcesForMessageId
 (two-plus-one)                          └─ actions = AnswerFeedbackControls
                                              ├─ 👍/👎 ─► feedback[id] ─► FeedbackConfirmation (role="status")
                                              └─ ⓘ ─► ConfidenceBadge + UsageBadge (dentro del tooltip)
                                                             │
        SourcesDrawer (uno solo, en la raíz de ChatPanel) ◄───┘ groupSources(msg.response.sources)
```

Secuencia del feedback (el flujo con más aristas de accesibilidad):

```
usuario        IconTooltipButton      ChatPanel          FeedbackConfirmation
  │ Tab ─────────► foco                  │                        │
  │ ◄─── aria-label anunciado + tooltip visible                   │
  │ Enter/click ─► onClick ─────────────► setFeedback(id,"up")     │
  │                aria-pressed=true      │ ──── monta ──────────► role="status"
  │ ◄──────────────────────────── anuncio del texto de gracias ────┘
  │ Escape ──────► tooltip cerrado; la confirmación NO se cierra
```
Sin red en ningún paso.

## Cambios de archivos

| Archivo | Acción | Detalle |
|---|---|---|
| `tests/unit/no-light-mode-tokens.test.ts` | Crear | guard D1 |
| `tests/unit/token-ledger.test.ts` | Modificar | fija el punto ciego `/opacidad` + RED que lo demuestra |
| `app/globals.css` | Modificar | `--on-secondary-container` |
| `tailwind.config.ts` | Modificar | color, `m3-lg`/`m3-xl`, `title-lg`/`title-md`/`label-sm`, `m3-2` |
| `tests/unit/tokens.test.ts`, `token-contrast.test.ts` | Modificar | aserciones de los 6 tokens |
| `components/ui/tooltip.tsx` | Crear | Radix (D2) |
| `components/molecules/IconTooltipButton.tsx` | Crear | Decisión 5 |
| `components/molecules/FeedbackConfirmation.tsx` | Crear | `role="status"` (D2b) |
| `components/molecules/AnswerFeedbackControls.tsx` | Crear | 👍/👎/ⓘ (Decisiones 6 y 7) |
| `components/molecules/EmptyQueryState.tsx` | Crear | chip `manage_search` + 2 líneas + 3 chips |
| `components/organisms/SourcesDrawer.tsx` | Crear | Decisión 4 |
| `lib/chat/queryPhase.ts` | Crear | `deriveQueryPhase` puro |
| `components/ui/text-field.tsx` | Modificar | `labelHidden?` |
| `components/molecules/FollowUpChips.tsx` | Modificar | `layout?` |
| `components/molecules/SourceGroupList.tsx` | Modificar | card de Figma, aditivo |
| `components/molecules/MessageBubble.tsx` | Modificar | `onOpenSources?`, `actions?` |
| `components/organisms/ChatComposer.tsx` | Modificar | `TextField`, sin `Spinner` |
| `components/organisms/ChatPanel.tsx` | Modificar | fase, drawer, feedback, D7 |
| `app/(app)/chat/page.tsx` | Modificar | una columna; se va `contextSourceUrls` |
| `components/organisms/{ChatTwoPaneLayout,DocumentsSidebar}.tsx` | Borrar | D1 |
| `components/molecules/{DocSearchInput,SourceFilterChips}.tsx` | Borrar | D1 |
| `tests/unit/{DocumentsSidebar,DocSearchInput,SourceFilterChips}.test.tsx` | Borrar | con sus componentes |
| `tests/unit/ChatPageLayout.test.tsx` | **Retirar** | era el test del layout de dos paneles |
| `tests/unit/ChatPage.test.tsx` | **Crear** | afirma una columna; reemplaza la cobertura del anterior |
| `tests/unit/components/text-field.test.tsx` | Modificar | lista del guard (D8) |
| `tests/unit/native-control-themed-background.test.ts` | Sin cambios | verificado: allowlist y piso intactos |
| `components/organisms/AppSidebar.tsx` | Modificar | comentario `:6` que referencia un archivo borrado |
| `tests/e2e/analyst-flow.spec.ts` | Modificar | abrir ⓘ antes de afirmar badges |
| `package.json` | Modificar | `@radix-ui/react-tooltip` |
| `apps/backend/**` | Sin cambios | fuera de alcance |

## Interfaces / contratos

```ts
// lib/chat/queryPhase.ts
export type QueryPhase = "empty" | "processing" | "answered";
export function deriveQueryPhase(i: {
  historyLength: number;
  isPending: boolean;
}): QueryPhase; // processing gana sobre answered

// components/molecules/IconTooltipButton.tsx
interface IconTooltipButtonProps {
  description: string;      // aria-label Y contenido visible del tooltip
  icon: React.ReactNode;
  onClick?: () => void;
  pressed?: boolean;        // aria-pressed; undefined => no es toggle
  className?: string;
}

// components/organisms/SourcesDrawer.tsx  (puro: sin store, sin fetch)
interface SourcesDrawerProps {
  sources: QuerySource[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

// components/molecules/AnswerFeedbackControls.tsx  (puro)
interface AnswerFeedbackControlsProps {
  confidence: number | null;
  usage: QueryUsage | null;
  value: "up" | "down" | null;
  onVote: (v: "up" | "down") => void;
}
```

## Estrategia de testing

| Capa | Qué se prueba | Cómo |
|---|---|---|
| Unit puro | `deriveQueryPhase` (4 casos + precedencia), `groupSources` reusado | vitest sin DOM |
| Unit estático | 6 tokens declarados, contraste del par nuevo, guard anti-modo-claro, punto ciego del ledger, lista del guard de `TextField` | lectura de archivos, patrón ya usado por `tokens.test.ts` |
| Unit componente | tooltip (nombre accesible, `Tab` abre, `Escape` cierra, sin doble anuncio), feedback (`aria-pressed`, confirmación `role="status"`), drawer (un solo `role="dialog"`, N cards, cero fetch), card reposo/hover, `EmptyQueryState`, layout 2+1 | `@testing-library/react` + `user-event` |
| Unit organismo | las 3 fases del transcript, **exactamente un `role="status"` por fase**, el pill abre el drawer del mensaje correcto | render de `ChatPanel` con el hook mockeado, como hoy |
| E2E | control **antes** de tocar la ruta, con motivo por test; después, diff exacto | `npm run test:e2e` |

Strict TDD: cada unidad empieza por un test RED behaviour-first. Las tres costuras que lo hacen
posible son `deriveQueryPhase` (puro), las moléculas de feedback/drawer (props-only) y los guards
estáticos (leen archivos, no renderizan).

Verificación: `npm run test`, `npm run typecheck`, `npm run lint`, `npm run build`, `npm run
test:e2e` desde `apps/frontend`. **`npm run dev` MUST NOT ejecutarse** (corrompe el cache `.next`
en este entorno); `npm run build` es el check autoritativo.

## Matriz de amenazas

**N/A** — este cambio no toca routing (la estructura de rutas, `AuthGuard` y los redirects quedan
idénticos; solo cambia el árbol de componentes **dentro** de `chat/page.tsx`), ni comandos de
shell, ni subprocesos, ni automatización de VCS/PR, ni clasificación de archivos ejecutables.

Dos ítems de higiene que sí aplican y no requieren tarea propia: la dependencia npm nueva se
fija con lockfile committeado y rollback por `npm ci`; los links externos de la card de fuente
conservan `target="_blank" rel="noopener noreferrer"` (`SourceGroupList.tsx:54`). El markdown
sigue sin `rehype-raw` ni `dangerouslySetInnerHTML` (`MessageBubble.tsx:75`).

## Multi-tenancy y RBAC

Sin impacto. No hay endpoint nuevo: `POST /query` se consume igual y sigue acotado por el
`project_id` de `activeProjectId`. El feedback nunca sale del navegador, así que ningún dato
cruza una frontera de tenant. Analyst y viewer ven la misma UI en esta área (PRD §1.3: ambos
consultan); no se agrega gating por rol. El defecto del `ProjectSelector`
(`projectIds.length > 1`) se **conserva tal cual** para no alterar el control E2E: es un defecto
preexistente con seguimiento propio, no trabajo de este lote.

## Unidades de trabajo

Nada se commitea hasta que exista el receipt (`review-start` con árbol **sucio**). Por eso la
frontera de rollback de cada unidad es su **conjunto disjunto de archivos**, restaurable desde
HEAD con `git checkout --` / `git stash push` sobre esa lista, porque HEAD no se mueve hasta
WU-9. Las unidades son fronteras de **verificación**, no de commit.

| WU | Intención (una sola, revisable) | Testeable al aterrizar | Frontera de rollback |
|---|---|---|---|
| WU-1 | Control E2E con motivo por test + guard anti-modo-claro + fix del punto ciego del ledger | los 3 guards en verde; el baseline nombra cada fallo y su causa | `tests/unit/*` + el doc de baseline |
| WU-2 | Los 6 tokens + entradas de ledger de los 7 restantes | `tokens`, `token-contrast`, `token-ledger` en verde | `globals.css`, `tailwind.config.ts`, 2 tests |
| WU-3 | Primitiva de tooltip + `IconTooltipButton` (+ dependencia) | foco abre, `Escape` cierra, nombre accesible | `ui/tooltip.tsx`, la molécula, `package.json` |
| WU-4 | Controles de feedback + confirmación `role="status"` | `aria-pressed`, anuncio, ⓘ consume los 2 átomos | 2 moléculas nuevas + sus tests |
| WU-5 | Composer: `TextField`, `Spinner` fuera del botón, `deriveQueryPhase` | `ChatComposer.test.tsx` intacto en verde | `text-field.tsx`, `ChatComposer.tsx`, `lib/chat/`, guard de `TextField` |
| WU-6 | Estado vacío + layout 2+1 | copy y layout afirmados | `EmptyQueryState.tsx`, `FollowUpChips.tsx` |
| WU-7a | Card de fuente + drawer (presentacional) | un solo `role="dialog"`, N cards, cero fetch | `SourceGroupList.tsx`, `SourcesDrawer.tsx` |
| WU-7b | Cableado de `ChatPanel`: fase, drawer, feedback, burbuja D7 | 3 fases, un `role="status"` por fase | `ChatPanel.tsx`, `MessageBubble.tsx` |
| WU-8 | Retiro del layout de dos paneles + las 4 bajas + E2E actualizado | suite completa + diff **exacto** contra el baseline de WU-1 | `chat/page.tsx`, 4 componentes, 4 tests, `AppSidebar` (comentario), `analyst-flow.spec.ts` |
| WU-9 | `gentle-ai review-start` con árbol sucio → receipt → primer commit | receipt válido antes de cualquier commit | — (gate de lifecycle) |

Orden y razón: guards antes que tokens (el trabajo de tokens necesita su gate); tokens antes que
sus consumidores; primitivas antes que quien las compone; **WU-8 al final** porque es la única
unidad que puede producir fallos E2E nuevos y necesita el baseline de WU-1 para ser diffeable.

Nota para `sdd-tasks`: el volumen autoral supera cómodamente las 400 líneas del presupuesto de
review. WU-1→WU-2, WU-3→WU-6, WU-7a→WU-7b y WU-8 son cuatro cortes con intención propia y
frontera limpia, aptos para PRs encadenados.

## Migración / rollout

Sin migración: no hay cambios de backend, base de datos ni contrato de API. Los 6 tokens son
aditivos; revertir `globals.css`/`tailwind.config.ts` no deja consumidores huérfanos. Rollback
completo según `proposal.md` (revert del rango + `npm ci` + suite, con el E2E volviendo
**exactamente** al control de WU-1).

## Supuestos abiertos

- **Supuesto A** — que el badge numerado de la card de fuente sea `On Secondary Container`
  (`#c7e1f1`) es una elección razonada dentro de la paleta capturada: `figma-context.md` dice
  «badge numerado en azul claro», que también podría ser `--accent` (`#9fcbf2`). Lo resuelve una
  lectura de `get_design_context` sobre `1873:18782`.
- **Supuesto B** — el par atenuada/normal de la card se lee como reposo/hover. Lo resuelve
  preguntarle a la diseñadora qué estado representa la variante atenuada; si es un estado de
  datos, hace falta un dato que #2a no tiene.
- **Supuesto C (heredado, no se resuelve acá)** — `1873:18805` y `1873:18809` tienen 348px y el
  **mismo** string, aunque el nombre del segundo frame dice que debería describir el consumo. Se
  lee como descuido del archivo de diseño. **No se inventa copy de reemplazo**: el ⓘ usa el
  nombre accesible interino de la Decisión 6. Lo resuelve la diseñadora confirmando el texto de
  `1873:18809`.
- **Supuesto D (heredado)** — los radios 16/28 se asignan a la card de fuente y al `TextField`
  del composer por elección razonada: `get_variable_defs` prueba que la sección los usa, pero
  `get_metadata` no devuelve radios por elemento. Mismo precedente que el 12px del lote #1.
- **Supuesto E** — el placeholder del composer no fue capturado; se conserva
  `Escribí tu pregunta...` porque 5 aserciones E2E lo usan como selector.
- **Supuesto F (heredado)** — `Property 1=Variant2` (state layer al 16%) sigue sin definir. No
  reaparece en los elementos de este lote.

## Preguntas abiertas

- [ ] ¿Se acepta el desvío de la Decisión 6 (label largo de confianza dentro del ⓘ, en vez del
      «Alta · 0.99» de Figma)?
- [ ] ¿Se acepta que el feedback de #2a no se persista en ninguna capa (Decisión 7)?
- [ ] Supuestos A, B y C requieren una lectura más de Figma o una respuesta de diseño; ninguno
      bloquea `sdd-tasks`, los tres bloquean la fidelidad final.
