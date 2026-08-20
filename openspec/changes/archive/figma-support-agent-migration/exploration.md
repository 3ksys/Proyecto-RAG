# Exploración: figma-support-agent-migration

> Lote #2 de 5 de la migración Figma de "Plataforma Tekiio | On-boarding".
> Sección `Agente de Soporte` (`1873:18618`), 13 frames.
>
> **Nota de persistencia.** Espejo openspec del topic de Engram
> `sdd/figma-support-agent-migration/explore`. El ejecutor de exploración no tiene
> herramienta de escritura en el filesystem, así que el orquestador persistió esta copia.
>
> El contexto de Figma capturado por el orquestador está en
> `reference/figma-context.md` y `reference/figma-metadata-raw.xml`.

## El hallazgo que define el alcance

**La entidad "conversación" no existe en ninguna capa de la pila.** Verificado de forma
independiente por el orquestador:

- `grep -rliE 'conversation|chat_session|session_id' apps/backend/src --include='*.py'`
  → **cero archivos**.
- Routers existentes: `auth`, `generate`, `projects`, `query`, `sources`, `validate`. No hay
  router de conversaciones. `query.py` es pregunta/respuesta **sin estado**.
- `components/organisms/ChatPanel.tsx:83` → `const [history, setHistory] = useState<ChatMessage[]>([])`.
  Historial en memoria, sin id, sin título, sin persistencia. Se pierde al refrescar.

El diseño de Figma muestra un sidebar con una **lista de conversaciones nombradas y
persistidas**, un navbar con el **título de la conversación**, y una pantalla dedicada a
**renombrarla**. Eso exige una entidad, endpoints y persistencia que hoy no existen.

**Esto no es una migración de UI.** Es una migración de UI más el diseño y construcción de
un dominio de conversaciones que toca el backend. La diferencia de tamaño es sustancial y
requiere una decisión de alcance explícita antes de proponer.

## Estado actual

### El chat está mucho más maduro que su spec

La spec archivada `chat-query` describe un MVP de una pregunta y una respuesta. El código
real ya tiene bastante más de lo que el estado "Respondido" de Figma necesita:

| Necesidad de Figma | Estado real |
|---|---|
| Markdown enriquecido | Ya existe — `react-markdown` + `remark-gfm` en `MessageBubble.tsx` |
| Chips de cita numerados inline | Ya existe — `CitationChip`, estilizado como `<sup>` teal en vez de badge circular |
| Chips de seguimiento | Ya existe — `FollowUpChips.tsx`, casi idéntico al diseño |
| Cards de fuente numeradas | Análogo cercano — `SourceGroupList` |
| Spinner | Ya existe — `components/atoms/Spinner.tsx` |
| Input chip (sugerencias) | Reutilizable desde `FollowUpChips`; falta el layout 2-arriba + 1-centrada |
| Plain / Rich Tooltip | **No existen.** Sin `@radix-ui/react-tooltip`, sin `components/ui/tooltip.tsx` |
| Toast host / share modal | **No existen.** `components/ui/dialog.tsx` (Radix) sí existe con precedente de uso |

Inconsistencia menor detectada: el estado "Procesando" de `ChatPanel` usa tres puntos
animados en vez del átomo `Spinner` que ya existe. Es un defecto de consistencia, no un
hueco de primitiva.

### Los componentes del shell no aceptan variantes hoy

`AppSidebar` recibe `items: NavItem[]` + `activePath` y renderiza una sola columna.
`AppTopBar` recibe `name`/`roleLabel` fijos, sin slot izquierdo. Ninguno acepta una prop
`tipo`/`variant`.

El único precedente real de variante en el código es `AppNav`, que soporta
`orientation: "horizontal" | "vertical"` con props **opcionales y aditivas** — no una
ramificación condicional.

### El panel de fuentes NO es `DocumentsSidebar`

`DocumentsSidebar.tsx` (hoy en `ChatTwoPaneLayout`) lista TODAS las fuentes del proyecto,
con su propio fetch. El panel de Figma (`1873:18764`) muestra solo las fuentes de la
respuesta actual — dato ya disponible sin fetch nuevo, en `msg.response.sources`.

Y la geometría de los cuatro estados no muestra ninguna columna de sidebar de fuentes. Eso
sugiere que este lote **reemplaza** `ChatTwoPaneLayout` en esta ruta en vez de extenderlo.
Decisión de propuesta pendiente, no detalle de implementación.

## Áreas afectadas

- `components/organisms/AppSidebar.tsx` / `AppSidebarClient.tsx` — precedente de patrón, no modificación directa
- `components/organisms/AppTopBar.tsx` / `AppTopBarClient.tsx` — extensión aditiva (slot izquierdo)
- `components/molecules/AppNav.tsx` — candidato a `orientation="rail"` aditivo
- `components/organisms/ChatPanel.tsx`, `ChatComposer.tsx`, `ChatTwoPaneLayout.tsx` — corazón del trabajo
- `components/molecules/MessageBubble.tsx`, `FollowUpChips.tsx`, `SourceGroupList.tsx` — reuso con ajustes
- `components/organisms/DocumentsSidebar.tsx` — a decidir si sigue viviendo en esta ruta
- `components/ui/` — nuevo `tooltip.tsx`; dependencia npm `@radix-ui/react-tooltip`
- `app/globals.css`, `tailwind.config.ts` — 13 tokens nuevos + guard anti-modo-claro
- Los cuatro guards estáticos: `token-ledger`, `token-contrast`, `no-hardcoded-colors`, `native-control-themed-background`
- `apps/backend/` — no existe ningún endpoint de conversación

## Enfoques considerados

### 1. Prop `tipo`/`variant` en `AppSidebar`/`AppTopBar`, con ramificación interna

- **A favor:** un solo punto de entrada por componente.
- **En contra:** viola el precedente que el propio lote #1 sentó (Decisión 5). El sidebar de
  inicio (lista simple) y el de Agente de Soporte (dos columnas + conversaciones) son
  modelos de DOM y de datos distintos, no una variación de estilo.
- **Esfuerzo:** medio, con deuda de legibilidad.

### 2. Sibling nuevo para el sidebar + extensión aditiva solo donde el diff es realmente un slot

- **A favor:** coherente con el precedente ya sentado; cada pieza testeable en aislamiento.
- **En contra:** más archivos nuevos.
- **Esfuerzo:** medio-alto, en piezas chicas.

**Recomendación: Enfoque 2**, con criterio diferenciado por evidencia:

1. **Sidebar** → sibling nuevo `AppSidebarSupport` / `AppSidebarSupportClient`, NO una prop
   `variant`. La estructura de dos columnas es otro DOM y otro modelo de datos. El riel de
   iconos reutiliza `AppNav` con `orientation="rail"` nuevo y aditivo.
2. **Navbar** → `leftSlot?: React.ReactNode` en `AppTopBar`, con default intacto. La
   identidad y el avatar son constantes en las 7 variantes de Figma, así que es
   genuinamente un slot. `ConversationTitle` y `ConversationTitleEditor` como moléculas nuevas.
3. **Chat** → reuso mayoritario, no reescritura. Lo nuevo: drawer de fuentes (sin fetch
   nuevo), controles de feedback con sus 5 tooltips, y la entidad conversación.
4. **Tokens + guard anti-modo-claro** → extender `globals.css` y `tailwind.config.ts` con el
   patrón probado; un guard análogo a `no-hardcoded-colors.test.ts` que prohíba los literales
   `M3/sys/light/*`.
5. **Deuda de la card del lote #1** → el riel de iconos NO reutiliza `ModuleCard.tsx` (es un
   botón de icono angosto, no la card de 400px). Recomendado: **cambio correctivo separado**.
6. **Los frames diferidos del lote #1** → decidido por **evidencia de node-ID**: ninguno de
   `1873:18817` (toast compartido), `1873:18821`/`1873:18841` (share-chat modal) ni
   `1873:18802` (blocked-project tooltip) aparece en los 13 frames de esta sección. El
   renombrado SÍ está en alcance (frame propio `1873:18721`); los otros tres siguen
   diferidos y probablemente pertenecen a "Asistente de Proyecto" (lote #3).

## Riesgos

| Riesgo | Detalle |
|---|---|
| **Entidad conversación ausente** | No existe en backend ni frontend. Vacío conocido desde ahora, no un descubrimiento tardío. La propuesta MUST declarar el alcance de persistencia de forma explícita. |
| **Defecto E2E preexistente** | `app/(app)/chat/page.tsx` (`projectIds.length > 1`), 4 fallos de Playwright abiertos desde el lote #1. Este lote reescribe activamente esa ruta: correr la suite E2E como control ANTES de tocarla, para no confundir una regresión nueva con el defecto viejo. |
| Copy de los 5 `Plain Tooltip` | No capturado. Puede requerir consulta adicional a Figma. |
| Supuestos heredados | `Property 1=Variant2` (state layer) y radios no confirmables; pueden reaparecer en elementos nuevos. |
| **Proceso de review** | El lote #1 commiteó de forma incremental y revisó después, dejando el lifecycle sin receipt válido. Este lote MUST correr `review-start` con árbol sucio ANTES de cualquier commit. Instrucción a heredar explícitamente por `sdd-apply` y `sdd-verify`. |
| Alcance de `ChatTwoPaneLayout` | Su destino y el de `DocumentsSidebar` en esta ruta es decisión de propuesta. |

## Listo para propuesta

Sí, con **dos decisiones de producto** que hay que declarar antes de `sdd-tasks`:

1. **Alcance de persistencia de conversaciones** — la pregunta grande. Determina si este lote
   toca el backend o no.
2. **Destino de `ChatTwoPaneLayout` / `DocumentsSidebar`** en esta ruta.

El resto tiene evidencia suficiente para avanzar a `sdd-propose`.

---

## Decisión de alcance (usuario, 2026-08-20): partir en #2a y #2b

Se descartaron el alcance completo (construir el dominio de conversaciones dentro de este
lote) y el alcance solo-UI-sin-partir. Se eligió **partir**, por el mismo criterio que
funcionó en el lote #1 con la sección de login: cuando una parte del diseño contradice la
arquitectura shipeada, se carvea esa parte y se shipea el resto.

Acá lo que contradice no es la autenticación sino el **diseño sin estado** del backend:
`query.py` es pregunta/respuesta stateless, y el sidebar del diseño exige conversaciones
persistidas.

### Lote #2a — este cambio

El **área de contenido** sobre el shell que YA existe. La ruta conserva el sidebar
`tipo=inicio` y el navbar actual, y gana la experiencia de respuesta nueva.

En alcance:

- Los 4 estados de `tus consultas` sobre el `query` sin estado existente:
  `1873:18619` (vacío), `1873:18637` (escribiendo), `1873:18655` (procesando),
  `1873:18676` (respondido)
- El drawer de fuentes (`1873:18764`, `1873:18782`) — sin fetch nuevo, consume
  `msg.response.sources`
- Controles de feedback (pulgar arriba/abajo, info) y sus 5 `Plain Tooltip`
  (`1873:18805`, `1873:18807`, `1873:18809`, `1873:18811`, `1873:18813`)
- El `Rich Tooltip` de confirmación de feedback (`1873:18815`)
- Las primitivas `Plain Tooltip` y `Rich Tooltip`, que no existen
- Los 13 tokens que el lote #1 no capturó, más el guard anti-modo-claro
- El layout 2-arriba + 1-centrada de los chips de sugerencia del estado vacío
- Corregir el estado "Procesando" para que use el átomo `Spinner` existente en vez de tres
  puntos animados

### Fuera de alcance — quedan para el lote #2b

Todo lo que necesita la entidad conversación, que no existe en ninguna capa:

| Frame / elemento | Por qué queda fuera |
|---|---|
| Sidebar `tipo=Agente de Soporte` (`1080:21062`) | Su segunda columna ES la lista de conversaciones |
| Navbar `tipo=solo nombre` (`1873:17397`) | Muestra el título de la conversación |
| Navbar `tipo=editar nombre` (`1875:20292`) | Edita el título de la conversación |
| `renombrar - tus consultas` (`1873:18721`) | Renombra una conversación |
| El `leftSlot?` de `AppTopBar` | Su único consumidor en esta sección es el título de conversación |
| El riel de iconos / `AppNav orientation="rail"` | Es la primera columna del sidebar de la sección; sin la segunda columna no tiene contexto donde vivir |

**Consecuencia declarada:** este lote NO construye las variantes de shell de la sección. El
sidebar de dos columnas, el título de conversación y el renombrado son inseparables de la
entidad, y separarlos produciría componentes sin sujeto — el mismo error que el lote #1
evitó al diferir el toast host y el modal de compartir por no tener quién los dispare.

### Lote #2b — cambio futuro, no este

Dominio de conversaciones: entidad, endpoints, persistencia, y con eso el sidebar de dos
columnas, el título en el navbar y el renombrado. Requiere una decisión de arquitectura sobre
dónde vive la persistencia y cómo se relaciona con `query.py`, que hoy es stateless por
diseño. Merece su propio ciclo SDD con su propia exploración de backend.
