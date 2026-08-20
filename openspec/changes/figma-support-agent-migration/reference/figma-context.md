# Contexto de Figma — lote #2, Agente de Soporte

> Sección `1873:18618`, file key `7325bmdNoMfqj4s4vtkvyV`.
>
> **Los agentes de fase SDD no tienen herramientas de Figma MCP.** El orquestador capturó
> todo lo de acá con `get_metadata`, `get_variable_defs`, `get_design_context` y
> `get_screenshot`. Tratá este archivo como el sustituto de Figma. Si te falta algo que no
> está, declaralo en `risks` en vez de inventarlo — el orquestador puede volver a consultar
> (hay cuota: seat Full en Professional, 200/día, 10/min).
>
> El XML crudo con coordenadas está en `figma-metadata-raw.xml`, en este mismo directorio.

## Hallazgo que define la arquitectura del lote

**Los componentes del shell son sistemas de variantes, y el lote #1 implementó UNA variante
de cada uno.** Este lote no consume el shell: lo extiende.

```
sidebar-consultas (1868:17121) — 3 variantes, todas 309×916
  tipo=inicio                  1868:17122   ← construida en el lote #1
  tipo=Agente de Soporte       1080:21062   ← LA QUE NECESITA ESTE LOTE
  tipo=Asistente de Proyecto   1868:17219   ← lote #3

navbar (1873:17359) — 7 variantes
  tipo=inicio                  1872:17357   1572×54   ← construida en el lote #1
  tipo=solo nombre             1873:17397   1572×54   ← título de conversación
  tipo=editar nombre           1875:20292   1572×54   ← estado "renombrar"
  tipo=con proyecto y nombre   1873:17360   1572×54
  tipo=solo proyecto           1873:17376   1572×54
  tipo=titulo y bajada         1882:20426   1572×86
  tipo=titulo y back           1882:20532   1572×98
```

Este lote necesita, como mínimo: la variante de sidebar `tipo=Agente de Soporte`, y las
variantes de navbar `tipo=solo nombre` y `tipo=editar nombre`.

La geometría del shell NO cambia: navbar en `x=24, y=16, 1572×54`, sidebar `309×916`,
idénticas al inicio. Eso ya está implementado y se reusa.

## Tokens que el lote #1 NO capturó

La paleta del lote #1 estaba materialmente incompleta. Barrido de `get_variable_defs` sobre
cuatro nodos de esta sección:

| Categoría | Token | Valor |
|---|---|---|
| Color | `Schemes/On Secondary Container` | `#c7e1f1` |
| Color | `Schemes/On Background` | `#dee4e4` |
| Color | `Schemes/On Secondary Fixed` | `#10181d` |
| Radio | `Corner/Large` | `16` |
| Radio | `Corner/Extra-large` | `28` |
| Espaciado | `space-025` | `2` |
| Espaciado | `space-050` | `4` |
| Espaciado | `space-250` | `20` |
| Tipografía | `Static/Title Large` | 22px, Familjen Grotesk Medium, LH 28, tracking 0 |
| Tipografía | `Static/Title Medium` | 16px, Wix Madefor Text Medium, LH 24, tracking 0.15 |
| Tipografía | `Static/Label Small` | 11px, Wix Madefor Text Medium, LH 16, tracking 0.5 |
| Elevación | `M3/Elevation Light/2` | `0 2px 6px 2px #00000026` + `0 1px 2px 0 #0000004D` |
| State layer | `State Layers/On Surface/Opacity-10` | `#e6e0e91a` |

También aparecen variantes tipográficas no-emphasized/emphasized que faltaban:
`M3/title/small`, `M3/body/medium-emphasized`, `M3/label/large-emphasized` (SemiBold).

### PELIGRO — tokens de modo claro en el archivo

El archivo contiene tokens de tema CLARO con prefijo `M3/sys/light/`:

```
M3/sys/light/on-surface          #171C1E
M3/sys/light/primary             #20B7C6
M3/sys/light/secondary-container #C7E1F1
```

**No se consumen nunca.** El diseño es dark-only por decisión de producto. Si alguno se
cablea, entra el tema claro por la ventana. Conviene un guard estático que los prohíba, en
la línea de `no-hardcoded-colors.test.ts`.

## Los 4 estados de `tus consultas` — un ciclo de vida

Las cuatro pantallas de 1920×916 son **estados de la misma pantalla**, no cuatro pantallas.

### 1. Vacío — `1873:18619`
Centro de la región: chip de ícono `manage_search` 44×44, dos líneas de copy
("Escribí tu consulta para empezar." / "Preguntá lo que quieras sobre la documentación
oficial de NetSuite."), y **3 chips de sugerencia** (`Input chip`, 32px de alto, en dos
filas: 2 arriba, 1 centrada abajo). Composer vacío, botón **Enviar deshabilitado**.

Geometría del centro (dentro de la región `1564×732` en `x=24, y=86`):
```
Frame 7            x=760    y=263.5   44×44     chip de icono
Frame 1000003096   x=555.5  y=323.5   453×53    las dos lineas de copy
Frame 1000003129   x=187    y=392.5   1190×76   fila de chips
  Input chip       x=171.5  y=0       411×32
  Input chip       x=602.5  y=0       416×32
  Input chip       x=378    y=44      434×32
Frame 1000003105   x=24     y=834     1564×50   composer
  Text field       x=0                1446×50
  Button           x=1462   y=1       102×48
```

### 2. Escribiendo — `1873:18637`
Idéntico al vacío, salvo el composer: **con foco** (borde cyan visible), texto tipeado y
cursor, y el botón **Enviar habilitado** (icono y label en cyan).

### 3. Procesando — `1873:18655`
La pregunta del usuario aparece como **burbuja tipo pill alineada a la derecha**, fondo
claro azulado con texto oscuro (aparenta Secondary Container / On Secondary Container).
Al centro-izquierda: spinner + "Procesando...". Composer vacío y deshabilitado.

**Nota de desvío:** el `ChatPanel` existente usa `bg-nav` para las burbujas de usuario. El
diseño usa otro token. Verificar antes de implementar.

### 4. Respondido — `1873:18676`
El estado rico. Contiene:
- **Markdown enriquecido**: encabezados en negrita, listas con bullets, párrafos
- **Chips de cita numerados inline** (①②③④) intercalados en el texto
- Affordance **"Fundamentado en 10 fuentes ›"** con icono, abre el panel de fuentes
- **Controles de feedback**: pulgar arriba, pulgar abajo, icono de info
- **3 chips de seguimiento** sobre el composer (más anchos que los de sugerencia inicial)
- Navbar en variante `tipo=solo nombre`: título de la conversación con **dropdown** a la
  izquierda ("Consulta conciliación bancaria ⌄")

## `renombrar - tus consultas` — `1873:18721`

Es el estado 4 con el navbar en variante `tipo=editar nombre`: el título del navbar se
reemplaza por un **input con borde** conteniendo el texto y un cursor. Edición inline, no
un modal. El resto de la pantalla no cambia.

## El sidebar `tipo=Agente de Soporte` — dos columnas

No se parece al del inicio. Estructura:

```
┌─────┬───────────────────────────┐
│ ▣   │ tekiio (wordmark)         │   ← el wordmark cruza ambas columnas
├─────┼───────────────────────────┤
│ ⌾   │ AGENTE DE SOPORTE         │   ← label de seccion, small caps
│ ⌾   │ + Nueva consulta          │   ← accion primaria
│     │ ───────────────────────── │
│     │ Configuración de nota de… │   ← lista de conversaciones,
│     │ Cómo dar de alta un nuev… │     titulos truncados con ellipsis
│     │ Roles y permisos por mód… │
│     │ …                         │
└─────┴───────────────────────────┘
  ~50px        ~259px
```

- **Riel de iconos** (~50px): los dos módulos como iconos verticales. El activo lleva un
  fondo redondeado resaltado (se ve en el render como un cuadrado con esquinas redondeadas
  y fondo más claro).
- **Panel** (~259px): label de sección, botón "+ Nueva consulta", y la lista de
  conversaciones con títulos truncados.
- Total 309px, igual que el sidebar del inicio.

El riel de iconos es un **conmutador de módulos** — es la misma información que las cards
del inicio y las entradas del sidebar de inicio, en otra presentación.

## Panel de fuentes — `1873:18764` (489×916)

Un drawer/sheet. `components/ui/sheet.tsx` ya existe en el proyecto: candidato de reuso.

- Título "Fuentes" + botón X de cierre
- Subtítulo: "Estos son los fragmentos que la IA utilizó para construir la respuesta"
- Lista de **cards de fuente**, cada una con: badge numerado circular, nombre de archivo
  (puede ocupar 2 líneas), "N fragmento(s)", y un icono de link a la derecha

## Card de fuente — `1873:18782` (481×208)

Dos estados de la card, uno sobre el otro:
- **Atenuada**: borde visible, texto en gris apagado — parece disabled o loading
- **Normal**: fondo oscuro sólido, texto legible, badge numerado en azul claro

El borde punteado magenta del render es el indicador de selección de Figma, **no** parte del
diseño.

## Los 5 tooltips + el "toast"

**CORRECCIÓN IMPORTANTE:** el frame se llama `toast feedback` pero contiene un
`Rich Tooltip` de 312×64 — **no es un toast/snackbar**. Es el patrón *rich tooltip* de M3.
Lo mismo probablemente aplica a `toast compartido` (`1873:18817`), diferido del lote #1.
Implementarlo como toast sería construir la primitiva equivocada.

| Frame | Nodo | Tamaño | Instancia |
|---|---|---|---|
| fragmento tooltip | `1873:18805` | 348×36 | `Plain Tooltip` 348×28 |
| thumb up tooltip | `1873:18807` | 131×36 | `Plain Tooltip` 131×28 |
| info consumo tooltip | `1873:18809` | 348×36 | `Plain Tooltip` 348×28 |
| thumb down tooltip | `1873:18811` | 193×36 | `Plain Tooltip` 193×28 |
| info tooltip | `1873:18813` | 792×36 | `Plain Tooltip` 792×28 |
| toast feedback | `1873:18815` | 342×94 | `Rich Tooltip` 312×64 |

El `toast feedback` renderiza: pill de fondo azul claro (aparenta `Secondary` `#9fcbf2`) con
texto oscuro — "Gracias, tu feedback nos ayuda a mejorar las respuestas". En nuestros tokens
sería `bg-accent text-accent-foreground`.

**El copy exacto de los 5 Plain Tooltip NO fue capturado.** Los anchos dan una pista del
largo (131px es corto, 792px es una frase larga). Si el diseño los necesita textualmente,
pedirle al orquestador que consulte esos nodos.

## Deuda del lote #1 a corregir en este lote

`get_design_context` sobre las dos variantes de `card modulos - inicio` (`1885:21494`
Default y `1885:21496` Variant2) reveló tres desvíos en lo que se shipeó:

| Propiedad | Figma | Implementado | Nodo |
|---|---|---|---|
| Fondo de la card | `--schemes/on-secondary-fixed` `#10181d` | `bg-card` `#1e1f20` | `1885:21494` |
| Fondo del chip | `--schemes/on-secondary` `#09293b` | `bg-secondary` `#0d3750` | `1885:21486` |
| Título | `Static/Title Large` **22px** LH 28 | `text-headline-sm` | `1885:21489` |
| Descripción | `on-surface`, **mismo color que el título** | `text-muted-foreground` | `1885:21490` |

Radio confirmado en **12px** (`Corner/Medium`) tanto en la card como en el chip — el supuesto
del lote #1 era correcto y queda cerrado.

**`Property 1=Variant2` es un state layer**, no otra configuración de contenido: el diff
entre las dos variantes es UNA sola propiedad, el fondo. Variant2 = Default + capa
`rgba(199,225,241,0.16)`. Todo lo demás es idéntico.

Qué estado representa sigue sin definir: 16% en la spec de M3 corresponde a `dragged`
(hover es 8%, pressed 10%), y la variante se llama "Variant2", no "Hover". Implementado como
hover/focus. **Pregunta abierta para la diseñadora**, no deducible del archivo.

---

## Copy capturado — cierra el bloqueante D3 de la propuesta

### Los 5 `Plain Tooltip`

| Nodo | Frame | Ancho | Texto |
|---|---|---|---|
| `1873:18805` | fragmento tooltip | 348 | `Fragmento utilizado para generar esta respuesta` |
| `1873:18807` | thumb up tooltip | 131 | `Marcar como útil` |
| `1873:18809` | info consumo tooltip | 348 | `Fragmento utilizado para generar esta respuesta` |
| `1873:18811` | thumb down tooltip | 193 | `Marcar como no relevante` |
| `1873:18813` | info tooltip | 792 | `Alta · 0.99  \|  3344 tokens (entrada 2854 · salida 490) · ~US$0.0053 · us.anthropic.claude-haiku-4-5-20251001-v1:0` |

**ATENCIÓN — dos tooltips distintos con el MISMO texto.** `1873:18805` (`fragmento tooltip`)
y `1873:18809` (`info consumo tooltip`) tienen ambos 348px y el mismo string. Por el nombre
del frame, el segundo debería describir el consumo, no el fragmento. Se lee como un
**descuido del archivo de diseño**: la variante se duplicó y no se le actualizó el texto.

Implementar `info consumo` con el texto del fragmento sería replicar el error. **Pregunta
para la diseñadora**, no deducible del archivo.

### El `info tooltip` ya tiene sus datos en el código

Su contenido —confianza, tokens de entrada/salida, costo estimado y model id— es exactamente
lo que exponen dos átomos que YA existen: `components/atoms/ConfidenceBadge.tsx` y
`components/atoms/UsageBadge.tsx`.

O sea que el control ⓘ no necesita datos nuevos: es una **re-presentación** de información
que la respuesta ya trae, consolidando dos badges en un solo affordance. Verificar el shape
de esos átomos antes de diseñar el tooltip.

El `us.anthropic.claude-haiku-4-5-20251001-v1:0` del render es dato de muestra de la
diseñadora, no un modelo a hardcodear — muestra el formato de model id que se espera mostrar.

### Chips del estado vacío — `1890:24851` / `24852` / `24853`

```
¿Cómo configuro una nota de crédito en NetSuite?
¿Qué pasos sigo para dar de alta un nuevo usuario?
¿NetSuite tiene una función de conciliación bancaria?
```

Layout: los dos primeros en una fila, el tercero centrado debajo.

### Chips de seguimiento del estado respondido — `1873:18714` / `18715` / `18716`

```
¿Cómo se configura la conciliación bancaria en NetSuite?
¿Qué roles tienen acceso a la conciliación bancaria?
¿NetSuite permite conciliación automática con el banco?
```

Son distintos de los del estado vacío, y también distintos de los `FOLLOW_UP_PROMPTS`
hardcodeados en `ChatPanel.tsx:35`, que la propuesta identificó como placeholders de T3-09.

### `Rich Tooltip` de confirmación de feedback — `1873:18816`

```
Gracias, tu feedback nos ayuda a mejorar las respuestas
```

Pill de fondo azul claro con texto oscuro. En nuestros tokens: `bg-accent` /
`text-accent-foreground`.
