# Proposal: figma-support-agent-migration (lote #2a)

> Lote **#2a** de la migración Figma de "Plataforma Tekiio | On-boarding".
> Área de contenido de la sección `Agente de Soporte` (`1873:18618`) sobre el shell del lote #1.
>
> Espejo openspec del topic de Engram `sdd/figma-support-agent-migration/proposal`.
> Insumos: `exploration.md`, `reference/figma-context.md`, `reference/figma-metadata-raw.xml`.
>
> **Trazabilidad PRD:** §11.1 (contrato `POST /query`), §5.1–5.2 (motor RAG que produce
> `sources` y `confidence`), §1.3 (analyst / viewer), §6.2 (E2E por rol).

## Purpose

Convertir la pantalla de consulta en una experiencia de respuesta explicable: el usuario ve
en qué estado está su consulta, sobre qué fuentes se construyó la respuesta, y puede
calificarla — todo sobre el `query` sin estado que ya existe.

## Intent

**Problema de negocio.** Hoy la ruta de chat es un formulario con dos paneles. El panel fijo
de documentos lista TODAS las fuentes del proyecto — información que no responde la pregunta
real del usuario ("¿de dónde salió *esta* respuesta?") y que ya tiene su propia ruta
(`/sources`). No hay ningún canal de feedback: no existe forma de saber si las respuestas
sirven, así que la calidad del RAG (§5.1 del PRD) no tiene señal de producto.

**Usuarios y momento.** Analyst y viewer, en el momento exacto en que leen una respuesta
generada y necesitan decidir si confiar en ella. La urgencia es de adopción: una respuesta
sin procedencia visible y sin forma de objetarla se descarta.

**Brecha del estado actual.** El ciclo de vida de la consulta es implícito (tres puntos
animados en vez del átomo `Spinner` que ya existe), el estado vacío no orienta, las
sugerencias de seguimiento son literales inventados en T3-09 en vez de copy de diseño, y las
fuentes de la respuesta se muestran mezcladas con el catálogo completo del proyecto.

**Resultado esperado.** Los cuatro estados de `tus consultas` legibles y distinguibles, el
drawer de fuentes por respuesta, y controles de feedback con confirmación.

## Scope

### In Scope

| # | Entregable | Nodos Figma |
|---|---|---|
| 1 | Los 4 estados de `tus consultas` sobre el `query` sin estado | `1873:18619`, `1873:18637`, `1873:18655`, `1873:18676` |
| 2 | Drawer de fuentes — **sin fetch nuevo**, consume `msg.response.sources` | `1873:18764` |
| 3 | Card de fuente, dos estados (atenuada / normal) | `1873:18782` |
| 4 | Controles de feedback (pulgar arriba/abajo, info) + affordance "Fundamentado en N fuentes ›" | `1873:18705`, `1873:18709` |
| 5 | Primitiva `Plain Tooltip` + los 5 tooltips de la sección | `1873:18805`–`1873:18813` |
| 6 | Confirmación de feedback (visual de `Rich Tooltip`) | `1873:18815` |
| 7 | Los 13 tokens que el lote #1 no capturó + guard anti-modo-claro + recuento del ledger | — |
| 8 | Layout 2-arriba + 1-centrada de los chips de sugerencia del estado vacío | `1890:24850` |
| 9 | Retiro del layout de dos paneles en esta ruta (ver D1) | geometría `1564×732` |

### Out of Scope — diferido al lote #2b

La entidad **conversación no existe en ninguna capa** (cero archivos de backend la mencionan;
`ChatPanel.tsx:83` guarda el historial en `useState`, sin id, sin título, sin persistencia).
Todo lo que la necesita queda fuera, con su razón, para que un lote posterior no lo
redescubra:

| Frame / elemento | Por qué queda fuera |
|---|---|
| Sidebar `tipo=Agente de Soporte` (`1080:21062`) | Su segunda columna ES la lista de conversaciones |
| Navbar `tipo=solo nombre` (`1873:17397`) | Muestra el título de la conversación |
| Navbar `tipo=editar nombre` (`1875:20292`) | Edita el título de la conversación |
| `renombrar - tus consultas` (`1873:18721`) | Renombra una conversación |
| `leftSlot?` de `AppTopBar` | Su único consumidor en esta sección es el título de conversación |
| Riel de iconos / `AppNav orientation="rail"` | Es la primera columna del sidebar de la sección; sin la segunda no tiene contexto donde vivir |

**Consecuencia declarada.** Este lote **NO** construye las variantes de shell de la sección.
La ruta conserva el sidebar `tipo=inicio` y el navbar actual. Separar el sidebar de dos
columnas, el título y el renombrado de su entidad produciría componentes sin sujeto — el
mismo error que el lote #1 evitó al diferir el toast host y el modal de compartir.

También fuera: **cualquier trabajo de backend**. El lote #2b es dueño de la entidad, los
endpoints, la persistencia y la decisión arquitectónica sobre cómo se relaciona con
`query.py`, que hoy es stateless por diseño.

## Capabilities

### New Capabilities

- `support-agent-answer-experience`: los 4 estados del ciclo de vida de la consulta, el drawer
  de fuentes por respuesta, los controles de feedback y su confirmación.

### Modified Capabilities

- `chat-query`: se retira el layout de dos paneles de la ruta; el estado de carga usa el átomo
  `Spinner`; el composer adopta la primitiva `TextField`.
- `frontend-design-system`: 13 tokens nuevos; guard que prohíbe literales `M3/sys/light/*`;
  primitivas `Plain Tooltip` / confirmación; recuento del `no-dead-css-ledger` (D1 y D7 le
  quitan consumidores vivos a `--danger` y a `--nav`); levantamiento parcial de
  `textfield-primitive-lands-adoption-deferred` (solo `ChatComposer`); revisión del allowlist
  de `native-control-themed-background` por los inputs que se dan de baja.

`frontend-app-shell`, `frontend-home` y `frontend-e2e` **no** cambian a nivel de spec
(verificado: `viewer-flow.spec.ts` no afirma nada sobre el sidebar de documentos).

## Decisions

### D1 — `ChatTwoPaneLayout` / `DocumentsSidebar`: se **reemplazan** y se dan de baja

Evidencia: `ChatTwoPaneLayout` tiene exactamente **un** consumidor
(`app/(app)/chat/page.tsx:103`); `DocumentsSidebar` tiene exactamente **uno**
(`ChatTwoPaneLayout:59`); `DocSearchInput` y `SourceFilterChips` tienen a `DocumentsSidebar`
como único consumidor de producción. La capacidad "explorar y buscar todas las fuentes del
proyecto" ya tiene ruta propia (`/sources` con `SourcesPanel`). Ningún requirement de
`openspec/specs/` exige el layout de dos paneles — solo aparece como plantilla estructural en
`frontend-app-shell:91` y en tablas de ledger/allowlist de `frontend-design-system`.

Decisión: la ruta pasa a una sola columna centrada en la respuesta, y el drawer por respuesta
reemplaza al panel fijo. Los cuatro archivos y sus tests unitarios se **eliminan en este
cambio**, porque dejarlos sin referencia viola el criterio de no-código-muerto y la baja es
causada por este cambio. Si `sdd-design` encuentra un consumidor vivo que este análisis pasó
por alto, el archivo se conserva y queda registrado en el ledger.

### D2 — `@radix-ui/react-tooltip`: **se agrega**

Los 5 `Plain Tooltip` son la descripción accesible de controles solo-icono (`thumb_up`,
`thumb_down`, `info`, 20×20, sin label visible). La primitiva MUST abrirse con foco de
teclado, cerrarse con Escape y cablear `aria-describedby`. `@radix-ui/react-hover-card` ya
está instalado y `components/ui/hover-card.tsx` existe **con cero consumidores de
producción**, pero es una primitiva de previsualización por hover, no de descripción
accesible: no es sustituto. Ya hay tres dependencias Radix shipeadas (`dialog`, `hover-card`,
`slot`), así que esto es coherente con el patrón vigente de `components/ui/`, no una dirección
nueva. **El resultado de cero dependencias del lote #1 fue un resultado, no una regla.**
Construirla a mano significa reimplementar portal, posicionamiento con detección de colisión,
agrupación de delays y semántica de Escape: más código autoral y más riesgo, sin ventaja de
testeo.

**El `Rich Tooltip` NO es un tooltip.** Se dispara *después* de un click en pulgar
arriba/abajo, así que su semántica correcta es una live region `role="status"` con el visual de
Figma (`bg-accent` #9fcbf2 / `text-accent-foreground` #09293b, tokens ya existentes).
Implementarlo como tooltip lo dejaría sin anunciar y se cerraría al perder el foco. No
requiere dependencia.

### D3 — Copy de los tooltips: dependencia dura, previa a `sdd-tasks`

La propuesta necesita el texto literal de: las 5 instancias `Plain Tooltip` (`1873:18806`,
`1873:18808`, `1873:18810`, `1873:18812`, `1873:18814`), el `Rich Tooltip` (`1873:18816`), los
3 chips del estado vacío (`1890:24851`, `1890:24852`, `1890:24853`) y los 3 chips de
seguimiento del estado respondido (`1873:18714`, `1873:18715`, `1873:18716`) — estos últimos
porque los `FOLLOW_UP_PROMPTS` de `ChatPanel.tsx:35` son placeholders de T3-09, no copy de
diseño, y los anchos difieren (461/419/458 contra 411/416/434). El orquestador tiene cuota
Figma. Fallback si no se obtiene: los specs afirman estructura y descripción accesible no
vacía, y el copy literal queda como seguimiento. Se MUST NOT inventar copy de usuario.

### D4 — Desvíos de `ModuleCard` del lote #1: **cambio correctivo separado, posterior a #2a**

Se confirma la recomendación de la exploración, con una corrección del razonamiento: no es
solo independiente, es **downstream**. Dos de las cuatro correcciones necesitan tokens que
este lote introduce (`Schemes/On Secondary Fixed` #10181d, `Static/Title Large` 22px), así que
el correctivo depende del trabajo de tokens de #2a. Empaquetarlo mezclaría "construir la
experiencia de respuesta" con "corregir una card de inicio ya shipeada": dos intenciones
revisables distintas.

### D5 — El composer es el primer consumidor de producción de `TextField`

Figma modela el input del composer como una instancia `Text field` (1446×50), y el lote #1
construyó `components/ui/text-field.tsx` a partir de ese mismo componente (`1873:18829`)
difiriendo su adopción. Hoy `TextField` tiene **cero consumidores de producción**. Adoptarlo
acá retira ese diferimiento solo para `ChatComposer`. La extensión que haga falta MUST ser
aditiva (opción de label visualmente oculto — el diseño no muestra label), nunca una
reescritura. Si `sdd-design` encuentra que la extensión aditiva no es trivial, el composer
queda artesanal y el diferimiento sigue en pie: es un override documentado, no un descuido.

### D6 — "＋ Nuevo chat" se conserva como desvío transitorio declarado

El composer de Figma (`1873:18633`) tiene exactamente dos hijos: `Text field` + `Button`.
"+ Nueva consulta" vive en el sidebar diferido a #2b. Quitar el botón existente en #2a dejaría
sin forma de limpiar la transcripción. Se conserva, marcado `TODO(#2b)`, y se registra como
desvío intencional para que el review no lo clasifique como migración infiel.

### D7 — El token de la burbuja del usuario se resuelve por **hex**, no por nombre

`--secondary-foreground` está cableado a `Secondary` #9fcbf2, no a `On Secondary Container`
#c7e1f1: el par existente no es un par M3 fiel. La burbuja del estado "Procesando" es fondo
celeste con texto oscuro, que corresponde a `--accent`/`--accent-foreground` (#9fcbf2/#09293b)
ya existentes, no a `--secondary` (#0d3750, azul oscuro). `Schemes/On Secondary Container`
aterriza como token **nuevo**; `--secondary-foreground` MUST NOT sobrescribirse (tiene
consumidores vivos). Esto retira `ChatPanel.tsx:125,149` de los consumidores de `--nav` /
`--nav-foreground`, de ahí el recuento obligatorio del ledger.

## Approach

Reuso mayoritario, no reescritura. `MessageBubble`, `CitationChip`, `FollowUpChips`,
`SourceGroupList`, `Spinner` y `sheet.tsx` ya existen y cubren la mayor parte del estado
"Respondido"; lo genuinamente nuevo son las primitivas de tooltip, el drawer por respuesta, los
controles de feedback y los tokens. Los cambios sobre componentes shipeados son **aditivos**
(props opcionales con default = comportamiento anterior), siguiendo el único precedente real de
variantes del código (`AppNav`, `orientation`).

## Work Breakdown

Unidades para `sdd-spec` y `sdd-design`. El troceado en PRs se decide por **intención
revisable**, no por tamaño.

| U | Intención | Depende de |
|---|---|---|
| U1 | Tokens (13) + guard anti-`M3/sys/light/*` + recuento del ledger | — |
| U2 | Primitivas: `Plain Tooltip` (Radix) + confirmación `role="status"` | U1 |
| U3 | Composer: 4 estados, adopción de `TextField`, `Spinner` en "Procesando" | U1 |
| U4 | Estado vacío: chip de icono, copy, 3 chips 2-arriba + 1-centrada | U1, D3 |
| U5 | Estado respondido: affordance de fuentes + controles de feedback + tooltips | U2, D3 |
| U6 | Drawer de fuentes (`sheet.tsx`) + card de fuente, dos estados | U1 |
| U7 | Retiro del layout de dos paneles, bajas de archivos, control E2E previo | U3, U6 |

## Affected Areas

| Área | Impacto | Detalle |
|---|---|---|
| `app/(app)/chat/page.tsx` | Modified | Una sola columna; se va `contextSourceUrls` |
| `components/organisms/ChatPanel.tsx` | Modified | 4 estados, `Spinner`, feedback, drawer |
| `components/organisms/ChatComposer.tsx` | Modified | Estados de Figma + `TextField` (D5, D6) |
| `components/organisms/ChatTwoPaneLayout.tsx` | Removed | D1 |
| `components/organisms/DocumentsSidebar.tsx` | Removed | D1 |
| `components/molecules/DocSearchInput.tsx`, `SourceFilterChips.tsx` | Removed | D1 |
| `components/ui/tooltip.tsx` | New | D2 |
| `components/molecules/` | New | Card de fuente, controles de feedback, drawer |
| `app/globals.css`, `tailwind.config.ts` | Modified | 13 tokens |
| `tests/unit/token-ledger.test.ts`, `token-contrast.test.ts`, `no-hardcoded-colors.test.ts`, `native-control-themed-background.test.ts` | Modified | Tokens nuevos y bajas |
| `apps/frontend/package.json` | Modified | `@radix-ui/react-tooltip` |
| `apps/backend/**` | **Sin cambios** | Explícitamente fuera de alcance |

## Acceptance Criteria

- [ ] Los 4 estados renderizan y son distinguibles por test, sobre el `query` stateless actual
- [ ] El drawer de fuentes NO hace ningún fetch nuevo: consume `msg.response.sources`
- [ ] Cada control solo-icono tiene descripción accesible que aparece con **foco de teclado**
- [ ] La confirmación de feedback se anuncia (`role="status"`), no es un tooltip
- [ ] Ningún literal `M3/sys/light/*` en el repo — guard estático en verde
- [ ] `token-ledger.test.ts` en verde con el recuento actualizado; cero tokens huérfanos
- [ ] Sin CSS ni componentes muertos: los archivos de D1 eliminados junto con sus tests
- [ ] `npm run test`, `typecheck`, `lint` en verde desde `apps/frontend`
- [ ] `npm run test:e2e` sin fallos **nuevos** respecto del control tomado antes de tocar la ruta
- [ ] Los desvíos declarados (D6) documentados en el cambio, no silenciosos

## Risks

| Riesgo | Prob. | Mitigación |
|---|---|---|
| Los 4 fallos E2E preexistentes (`projectIds.length > 1`) se confunden con regresiones nuevas | **Alta** | Correr `npm run test:e2e` como **control** y registrar la salida exacta ANTES de tocar `app/(app)/chat/page.tsx` |
| Copy de tooltips y chips no capturado | Alta | D3: consulta Figma previa a `sdd-tasks`; fallback declarado; MUST NOT inventar copy |
| La baja de 4 archivos rompe tests que este análisis no vio | Media | `sdd-design` re-verifica consumidores; el ledger registra cualquier archivo que se conserve |
| Cablear la burbuja por nombre de token da el color equivocado | Media | D7: resolver por hex contra `figma-context.md` |
| Radios de esquina no confirmables por Figma | Media | Elección razonada dentro de la escala M3 existente, documentada como tal (igual que el lote #1) |
| `Property 1=Variant2` (state layer) sigue sin definir | Baja | Heredado; no se resuelve acá. Si reaparece, es pregunta a diseño |
| Repetir el gap de receipt del lote #1 | Media | **`sdd-tasks` y `sdd-apply` MUST correr `gentle-ai review-start` con el árbol SUCIO, ANTES de cualquier commit** |
| `npm run dev` corrompe el cache `.next` | Media | **MUST NOT** ejecutarse; verificación por tests, no por servidor de dev |

## Rollback Plan

Sin cambios de infraestructura, backend, base de datos ni contrato de API — el rollback es de
código puro.

1. `git revert` del rango de commits del cambio; `app/(app)/chat/page.tsx` vuelve al layout de
   dos paneles y los cuatro archivos de D1 reaparecen con sus tests.
2. `npm ci` en `apps/frontend` para desinstalar `@radix-ui/react-tooltip` desde el
   `package-lock.json` revertido.
3. Los 13 tokens son aditivos: revertir `globals.css` / `tailwind.config.ts` no deja
   consumidores huérfanos, porque nada preexistente los referencia.
4. Correr `npm run test`, `typecheck`, `lint` y `test:e2e`; el E2E debe volver exactamente al
   control preexistente (los mismos 4 fallos, ni más ni menos).

## Dependencies

- **Bloqueante antes de `sdd-tasks`:** copy de Figma de D3.
- **Bloqueante antes de tocar la ruta:** control E2E registrado.
- npm: `@radix-ui/react-tooltip` (D2).
- Ya presentes, sin trabajo nuevo: `components/ui/sheet.tsx`, `Spinner`, `MessageBubble`,
  `FollowUpChips`, `SourceGroupList`, `TextField`.
- Ningún endpoint nuevo. `POST /query` (§11.1 del PRD) se consume tal cual está.

## Contract for lotes #2b–#5

Lo que este lote fija, y que los lotes siguientes heredan sin volver a decidir:

1. **La ruta de chat es de una sola columna.** El lote #2b agrega el sidebar de dos columnas
   como organismo hermano nuevo (`AppSidebarSupport`), NO reintroduce `ChatTwoPaneLayout`.
2. **Las fuentes se muestran por respuesta, en drawer a demanda.** El catálogo completo del
   proyecto vive en `/sources`. Ningún lote posterior vuelve a poner un panel fijo de fuentes
   junto al chat.
3. **`@radix-ui/react-tooltip` es la primitiva de tooltip del sistema.** Los lotes #3–#5 la
   reutilizan; `hover-card.tsx` no es su sustituto.
4. **Las confirmaciones post-acción son live regions `role="status"`, no tooltips.** Aplica al
   `toast compartido` (`1873:18817`) diferido, que probablemente sea otro `Rich Tooltip`.
5. **Los componentes shipeados se extienden con props aditivas** (default = comportamiento
   anterior); una estructura y un modelo de datos distintos justifican un hermano nuevo, no una
   prop `variant`.
6. **`TextField` está adoptado en producción.** Los 5 call sites artesanales restantes migran en
   los lotes que los toquen; el diferimiento global del lote #1 queda cerrado.
7. **Los tokens se resuelven por valor hex contra `figma-context.md`**, nunca por parecido de
   nombre con un token existente.
8. **`review-start` corre con el árbol sucio, antes del primer commit.** Vale para todo lote
   posterior.
9. **La entidad conversación es propiedad del lote #2b**, incluida la decisión arquitectónica
   sobre su relación con `query.py`, hoy stateless por diseño.

## Proposal question round

No hay canal directo al usuario desde esta fase. Estas preguntas MUST revisarse antes de
`sdd-tasks`; entre paréntesis, el supuesto con el que se escribió la propuesta.

1. **Feedback sin destino.** Los pulgares no tienen endpoint que los reciba (`query.py` es
   stateless y no hay tabla de feedback). ¿El feedback de #2a es solo visual — se registra en el
   cliente y se descarta al refrescar — o el lote #2b debe persistirlo junto con la conversación?
   *(Supuesto: solo visual en #2a, con la confirmación como único efecto observable; la
   persistencia es de #2b.)*
2. **Pérdida de la exploración de fuentes junto al chat.** D1 retira el panel fijo. ¿Se acepta
   que quien quiera ver todas las fuentes del proyecto vaya a `/sources`, o hace falta un
   acceso desde la propia pantalla de consulta? *(Supuesto: `/sources` alcanza; el diseño no
   muestra ninguna columna de fuentes.)*
3. **Chips de sugerencia del estado vacío.** ¿Son copy fijo de producto, o deben derivarse del
   proyecto activo? El diseño muestra tres literales sobre NetSuite. *(Supuesto: literales
   fijos de diseño, igual que hoy los `FOLLOW_UP_PROMPTS`.)*
4. **"＋ Nuevo chat" (D6).** ¿Se acepta conservarlo fuera de diseño hasta que #2b lo mueva al
   sidebar, o se prefiere quitarlo ya y quedarse sin forma de limpiar la transcripción?
   *(Supuesto: se conserva, marcado como transitorio.)*
5. **Adopción de `TextField` (D5).** ¿Se acepta cerrar el diferimiento del lote #1 en este
   lote, aunque agrande el diff del composer? *(Supuesto: sí — sin eso, `TextField` sigue
   siendo código sin consumidores.)*
