# Design: migración de shell + inicio desde Figma (lote #1 de 5)

> Espejo de Engram `sdd/figma-shell-home-migration/design`.
> Entradas: `proposal.md`, `exploration.md`, `reference/figma-frames.md`.
> Figma es la fuente de verdad de UI/navegación; la arquitectura de auth OIDC PKCE está fuera de alcance.

## Enfoque técnico

Cuatro capas, de abajo hacia arriba: (1) un set global de tokens M3 dark en `:root` más el espejo de Tailwind; (2) un
parche literal→token para que ninguna ruta renderice claro sobre oscuro; (3) un shell de sidebar+topbar propiedad de
`(app)/layout.tsx`; (4) `inicio` en `/`, alimentado por un único registro de módulos acotado por rol compartido por el
sidebar y las cards de inicio. Cada unidad está gobernada por un test RED behaviour-first; las capas de tokens y
config usan el patrón de test de análisis estático ya existente en el proyecto
(`tests/unit/tokens.test.ts`, `tests/unit/root-layout.test.tsx`).

## Correcciones verificadas a artefactos previos

| Afirmación | Evidencia | Corrección |
|---|---|---|
| "Navbar 1612x593 → rediseño estructural" (exploración) | los hijos de `1873:17359` son 7 symbols, cada uno con `height=54` (dos en 86/98); el inicio embebe `1873:18610` con `height=54` | El navbar es una **barra de 54px con 7 variantes de contenido**; 593 es la altura de la hoja de variantes. Reskin, no rediseño. |
| 30 literales / 8 archivos | `rg` sobre `**/*.tsx` devuelve **32** ocurrencias / 10 archivos | 30 en los 8 archivos nombrados ✓; los otros 2 son `AppNav.tsx:53,54` (`text-white`), eliminados por la reescritura del shell, más un hex en un comentario de `(app)/layout.tsx` (archivo que se borra y se reescribe). Totalmente reconciliado. |
| `/` está protegida | `app/page.tsx` está **fuera** de `(app)/` | `/` está actualmente **sin proteger**. Mover `inicio` a `app/(app)/page.tsx` pone `/` detrás de `AuthGuard` — un cambio de comportamiento relevante para seguridad. |
| `app/page.tsx` "eliminar el redirect" | Next.js App Router | La eliminación es **obligatoria**: `app/page.tsx` y `app/(app)/page.tsx` resuelven ambos a `/` → error de build. |
| Toast/modales/tooltip renderizan en `inicio` | render de `1868:2726` en `reference/figma-frames.md` | **No** lo hacen. Ver Decisión 2. |

## Decisiones de arquitectura

### Decisión 1 — Mapeo de tokens (`:root` global, dark-only, alias por indirección de `var()`)

**Elección**: reemplazo total de valores en `app/globals.css`. Los tokens transitorios se expresan como
indirección de custom properties CSS (`--nav: var(--card);`), nunca como tripletas duplicadas.
**Alternativas rechazadas**: duplicar el HSL literal en los alias (deriva en silencio, y el grep no puede
probar el destino del alias); scope `.dark` (rechazado por la decisión zanjada 1).
**Razonamiento**: la indirección vuelve al alias imposible de derivar, mantiene en verde las aserciones del
`tokens.test.ts` existente (`--nav\s*:`, `--cta\s*:`) y es visible por grep para el registro de bajas.

Todos los valores en HSL (`H S% L%`) porque Tailwind los envuelve en `hsl(var(--x))`.

| Token | Valor nuevo (HSL) | Origen M3 | Contraste contra su par |
|---|---|---|---|
| `--background` | `0 0% 6%` | Background `#0f0f0f` | — |
| `--foreground` | `203 14% 89%` | On Surface `#dee3e6` | 14.8:1 sobre bg |
| `--card` / `--popover` | `210 3% 12%` | Surface `#1e1f20` | — |
| `--card-foreground` / `--popover-foreground` | `203 14% 89%` | On Surface | 13.0:1 |
| `--primary` | `186 67% 81%` | Primary `#afe9ef` | — |
| `--primary-foreground` | `185 73% 25%` | **On Primary `#11646c`** | **4.92:1 shipped** (5.13:1 en el hex exacto — ver nota) |
| `--secondary` | `202 72% 18%` | Secondary Container `#0d3750` | — |
| `--secondary-foreground` | `208 76% 79%` | Secondary `#9fcbf2` | 7.32:1 |
| `--accent` | `208 76% 79%` | Secondary `#9fcbf2` | — |
| `--accent-foreground` | `202 74% 13%` | On Secondary `#09293b` | 8.83:1 |
| `--success` | `164 66% 78%` | Success `#a2ecd8` | — |
| `--success-foreground` | `164 73% 20%` | On Success `#0e5844` | 6.22:1 |
| `--muted` | `200 9% 27%` | Surface Variant `#40484c` | — |
| `--muted-foreground` | `270 11% 79%` | On Surface Variant `#cac4d0` | 11.2:1 sobre bg |
| `--border` | `200 9% 27%` | Outline Variant `#40484c` | solo decorativo (1.77:1 contra Surface) |
| `--input` | `200 5% 56%` | Outline `#8a9296` | 5.22:1 contra Surface (≥3:1 ✓) |
| `--ring` | `186 67% 81%` | Primary | foco de alto contraste |
| `--destructive` | `5 100% 84%` (`#ffb4ab`) | **DERIVADO** — M3 baseline dark Error | — |
| `--destructive-foreground` | `357 100% 21%` (`#690005`) | **DERIVADO** — M3 On Error | 7.72:1 |
| `--danger` / `--danger-foreground` | `var(--destructive)` / `var(--destructive-foreground)` | alias (duplicado exacto hoy) | heredado |
| `--warning` | `41 85% 69%` (`#f3c96b`) | **DERIVADO** — ámbar tono-80 | — |
| `--warning-foreground` | `37 100% 13%` (`#432c00`) | **DERIVADO** — ámbar tono-20 | 8.37:1 |
| `--nav` / `--nav-foreground` | `var(--card)` / `var(--card-foreground)` | alias → Surface / On Surface | heredado |
| `--cta` / `--cta-foreground` | `var(--primary)` / `var(--primary-foreground)` | alias → Primary / On Primary | 4.92:1 shipped (hereda de On Primary, ver nota) |
| `--cta-hover` | `186 67% 72%` | **DERIVADO** — Primary L−9 | delta de hover visible |
| `--radius` | `0.5rem` | M3 Small (8) | sin cambios |

**Nota — On Primary: 5.13:1 en el hex exacto, 4.92:1 en lo que efectivamente se sirve.**
El par M3 `#afe9ef`/`#11646c` computa 5.13:1 en espacio hex exacto. Pero la propia tabla
de arriba exige volcar esos valores como HSL de grados/porcentajes enteros
(`186 67% 81%` / `185 73% 25%`) porque Tailwind envuelve `hsl(var(--x))` — y ese
redondeo entero cuesta 0.21 de contraste: el color que el navegador efectivamente
renderiza es `#aee9ef`/`#11676e`, **4.92:1** (verificado con el mismo algoritmo WCAG
2.1 aplicado a ambos espacios de color en `tests/unit/token-contrast.test.ts`). Sigue
cumpliendo el piso normativo real del requirement `m3-dark-root-tokens`
("cada par on-color MUST cumplir ≥4.5:1") con 0.42 de margen — es, de lejos, el par
más ajustado del sistema (el resto va de 6.2:1 a 14.8:1). `app/globals.css` documenta
el valor shipped (4.92:1) directamente junto a la variable, y
`token-contrast.test.ts` asserta el piso normativo sobre el HSL real, no la cifra de
5.13 que la variable CSS efectivamente entregada no puede alcanzar. **No bloqueante**
— documentado para que quien retinte `--primary` en el futuro sepa cuál de las dos
cifras es la que realmente gobierna la UI.

`--destructive`/`--warning` son derivados porque el esquema M3 de Error/Warning está genuinamente ausente
de las variables de Figma (confirmado en todos los nodos). Registrado como **decisión de producto** explícita;
aprobación de diseño **pendiente**, no bloqueante — 33 consumidores vivos deben tener valores hoy. Ambos siguen
la propia regla de inversión de la paleta capturada (tono claro + on-tono oscuro), así que no pueden verse ajenos.

`--cta-hover` no puede aliasar `--primary`: eso haría que `bg-cta-hover` fuese idéntico a `bg-cta` y
eliminaría en silencio el affordance de hover en tres pantallas.

**Formato del registro de bajas** — una tabla por lote en `openspec/specs/frontend-design-system/spec.md`,
forzada por `tests/unit/token-ledger.test.ts`:

`| token | alias target | live consumers (file:line) | delete-when |`

El test lee cada alias `--x: var(--y)` de `globals.css` y verifica ≥1 consumidor `.tsx` vivo de
su familia de clases Tailwind. Cuando el último consumidor migra, el test **falla**, forzando la baja.
El registro no puede pudrirse, y "nada de CSS muerto" pasa a ser un gate ejecutable en vez de una auditoría manual.

Registro del lote #1: `--nav`,`--nav-foreground` → baja en el #2 (`ChatPanel.tsx:125,149`);
`--cta`,`--cta-foreground`,`--cta-hover` → baja cuando migren `ChatComposer.tsx:74`,
`CreateSourceForm.tsx:731`, `login/page.tsx:102`; `--danger*` → baja cuando sus consumidores
adopten `destructive`.

### Decisión 2 — Set de primitivos: solo TextField + ModuleCard; **cero dependencias nuevas**

**Elección**: construir `components/ui/text-field.tsx` (desde cero, sin Radix) y
`components/atoms/ModuleCard.tsx`. Diferir Toast, Tooltip, Switch, Select, Table/Cell, Paginador.
**Alternativas rechazadas**: entregar Toast + `@radix-ui/react-toast` según el proposal.
**Razonamiento** — justificado por frame:

| Primitivo | Requerido por qué frame en alcance | Veredicto |
|---|---|---|
| ModuleCard | `1885:21495` `card modulos - inicio`, renderizado en `1868:2726` | **Incluir** — desde cero (un link + chip de icono + texto; Radix no tiene contraparte) |
| TextField | ninguno en el lote #1 | **Incluir** — decisión zanjada 6, respetada; desde cero (`<input>` nativo + label + `aria-describedby`; Radix no tiene primitivo de text-field) |
| Toast | `1873:18817` es *"toast compartido"* — la confirmación de la acción de **compartir conversación** | **Diferir** al lote dueño de las conversaciones |
| Tooltip | `1873:18802` es un `Plain Tooltip` sobre un **proyecto bloqueado** | **Diferir** al lote dueño de la selección de proyecto |
| Switch / Select / Table / Paginador | ningún frame en alcance | **Diferir** |

**Reducción de alcance respecto del proposal — el orquestador debe confirmar.** `reference/figma-frames.md`
muestra que la pantalla de inicio es un lanzador de módulos: wordmark, `TUS MÓDULOS`, lista de módulos, saludo, dos
cards. **No** tiene lista de conversaciones ni proyecto. Los frames `1873:18817` (toast),
`1873:18821`/`1873:18841` (modal de compartir chat, ambos estados) y `1873:18802` (tooltip de
proyecto bloqueado) son assets de overlay compartidos estacionados en la *sección* `inicio`; ninguno de ellos tiene un disparador en
ninguna pantalla en alcance. Construirlos ahora significa un host de toasts sin emisor, un modal de compartir sin
conversación y un tooltip sin proyecto — más una dependencia nueva de Radix y cuatro superficies de TDD —
que es exactamente la inflación de lote que el proposal señala como riesgo. Los frames en alcance se
reducen entonces a `1868:2726`, `1873:17359` variante `tipo=inicio` (`1872:17357`), `1868:17121` variante
`tipo=inicio` (`1868:17122`) y `1885:21495`. Neto: **cero dependencias npm nuevas en el lote #1.**

TextField se entrega con tests y sin sitio de render; el contrato del lote obliga al lote #2 a adoptarlo.
Esta tensión se declara en lugar de esconderse.

### Decisión 3 — Shell: `AuthGuard` envuelve todo el shell; sidebar de 309px + topbar de 54px

**Elección**:

```
app/(app)/layout.tsx                       ← rewritten (server)
└── AuthGuard                              ← MOVED: now wraps chrome + content
    └── div.flex.h-screen
        ├── AppSidebarClient   w-[309px]   ← new (client: claims → modules)
        └── div.flex-1.flex-col
            ├── AppTopBarClient  h-[54px]  ← new (client: identity)
            │   ├── UserIdentityBlock      ← new pure molecule {name, roleLabel}
            │   └── UserMenuClient         ← REUSED unchanged (already token-driven)
            └── main.flex-1.overflow-y-auto → {children}
```

Composición a partir de `1868:2726`: `1612 (columna principal) + 309 (sidebar) = 1921 ≈ 1920` ✓; navbar `1572x54`
dentro de la columna principal ✓; el render ubica el sidebar pegado a la izquierda.

**Alternativas rechazadas**: dejar `AuthGuard` dentro de `<main>` (los usuarios anónimos ven un flash del chrome, y
el chrome renderiza la lista de módulos del usuario — una fuga de información); forkear un segundo componente de nav
(duplica el contrato de `aria-current` que `tests/unit/AppNav.test.tsx` ya codifica).

**Razonamiento / destino de cada componente**:

| Componente | Destino |
|---|---|
| `molecules/AppNav.tsx` | **Generalizado, sigue puro**: `NavItem` gana `icon?: ReactNode`; nuevo `orientation?: "horizontal" \| "vertical"`. Ambos opcionales con los defaults actuales → los 8 tests existentes siguen en verde. Sus dos literales `text-white` mueren acá. |
| `molecules/AppNavClient.tsx` | **Eliminado** — su lista hardcodeada `[Chat, Fuentes]` queda superada por el registro de módulos para la entrada `Chat`. **Corrección (4R, hallazgo C2)**: la afirmación original de esta fila ("no queda ningún huérfano") era falsa — `Fuentes` (`/sources`) SÍ quedó huérfana, porque `MODULE_REGISTRY` solo tiene dos entradas y ambas apuntan a `/chat`; no hay ningún módulo `/sources` en este batch. **Corrección posterior (lote 10, decisión de producto)**: esa entrada NO vive en el sidebar. Al comparar el Figma con el menú de usuario abierto quedó claro que el sidebar lleva SOLO módulos, y que los destinos de backoffice — `Gestión de fuentes`, `Usuarios`, `Roles y permisos` — viven en el dropdown del avatar. La entrada se movió a `UserMenuClient.tsx`; `AppSidebarClient.tsx` ya no la hospeda. Lo que se conserva es la INVARIANTE, no su ubicación: el shell mantiene una ruta viva a la gestión de fuentes, y el requirement `user-menu-navigation-surface` la formula así a propósito, porque este destino ya se movió una vez y se moverá otra cuando "gestión de fuentes" sea un módulo real en un lote posterior. |
| `organisms/UserMenuClient.tsx` | **Reutilizado** y luego ampliado. Diseño original: `getInitial` → `getInitials` (2 caracteres, según el avatar `MR` del render), y `getDisplayName` extraído a `lib/auth/displayName.ts` para que el inicio y el topbar compartan una sola implementación. **Ampliado en el lote 10**: deja de ser solo una tarjeta de identidad y pasa a ser una superficie de NAVEGACIÓN — hospeda `Gestión de fuentes` → `/sources` con icono, `Cerrar sesión` pasa de `text-destructive` a color neutro con icono de salida al final (cerrar sesión no es una acción destructiva), y el avatar adopta el par contenedor/on-container de M3 `bg-secondary`/`text-secondary-foreground`, el mismo del chip de icono de la card, medido en 7.45:1. `Usuarios` y `Roles y permisos` aparecen en el Figma de este menú pero NO se agregan: sus rutas llegan en un lote posterior y un item que lleva a un 404 es peor que un item ausente. El menú todavía no filtra por rol — decisión temporal explícita. |
| header de `(app)/layout.tsx` | **Eliminado en el mismo commit** que el nuevo shell (criterio de éxito). |

### Decisión 4 — Inicio: un registro de módulos, acotado por rol a través de la tabla `useCan` existente

**Elección**: `lib/navigation/modules.ts` contiene `MODULE_REGISTRY: AppModule[]` y el selector puro
`visibleModules(registry, claims)`. `lib/auth/useCan.ts` gana `canDoAnywhere(action, claims)` /
`useCanAnywhere(action)`, que **llaman al `canDo` existente** sobre `claims.project_ids`.
**Alternativas rechazadas**: un mapa de permisos paralelo en el registro (forkea la tabla RBAC que
espeja `rbac.py` — exactamente la duplicación que AD-B6-4 existe para prevenir); llamar a `useCan(action, activeProjectId)`
(devuelve `false` siempre que no haya proyecto seleccionado, que es el estado normal en `inicio`, con lo cual
todas las cards desaparecerían).
**Razonamiento**: una tabla de permisos, un selector, consumido por **ambos**, el sidebar y las cards →
no pueden discrepar. Se preserva la defensa en profundidad: el backend sigue siendo la autoridad.

```
authStore.claims ──┬─> canDoAnywhere ─> visibleModules ─┬─> AppSidebarClient ─> AppNav (vertical)
                   │                                    └─> HomeClient ─> ModuleCardList ─> ModuleCard
                   └─> displayName / roleLabel ─────────> UserIdentityBlock ─> AppTopBarClient
projectStore.activeProjectId ─────────────────────────────> roleLabel (role of the active project)
```

Movimiento de ruta (obligatorio, no estilístico):

```
app/page.tsx          DELETE  (redirect("/chat"); would collide with (app)/page.tsx on "/")
app/(app)/page.tsx    CREATE  (serves "/", inherits shell + AuthGuard)
```

Composición: `(app)/page.tsx` (server) → `HomeClient` → `GreetingHeader` (puro: `¡Hola, {name}!` /
`¿Qué necesitás hacer hoy?` / `Elegí un módulo para empezar`) + `ModuleCardList` (puro) →
`ModuleCard` (puro). `[user]` interpola `claims.name ?? claims.email ?? claims.sub`.
Ambas cards apuntan a `/chat` (decisión zanjada 7). El registro contiene exactamente los dos módulos diseñados, así que
la Q5 del proposal (cards deshabilitadas de "próximamente") queda sin efecto — y `1885:21495` no tiene variante deshabilitada.
`Property 1=Variant2` se implementa como **hover/focus** (elevación `m3-1` + énfasis de contorno);
esto es un supuesto, ver Riesgos.

**Etiqueta de rol**: `roleLabel` mapea los cinco roles entregados a strings de display en español
(`org_admin`→Administrador, `project_manager`→Gerente de proyecto, `analyst`→Analista, `qa`→QA,
`viewer`→Lector), tomados de `claims.roles[activeProjectId]`, cayendo a la única membresía
cuando el usuario tiene exactamente una, y omitiendo la línea en caso contrario. El `Rol: Soporte técnico` de Figma
**no** es un rol RBAC entregado; no se inventa ningún sexto rol. Ver Riesgos.

### Decisión 5 — Sidebar: componente aparte, sin abstracción compartida con `DocumentsSidebar`

**Elección**: `components/organisms/AppSidebar.tsx` + `AppSidebarClient.tsx`, independientes de
`DocumentsSidebar`.
**Alternativa rechazada**: generalizar `DocumentsSidebar` en un shell + cuerpo enchufable.
**Razonamiento**: modelo de contenido distinto (módulos vs. las fuentes de un proyecto); `DocumentsSidebar` es un
organism que hace fetch de datos con react-query y cuatro estados asíncronos, `AppSidebar` (`tipo=inicio`) es
chrome puro guiado por props sin ninguno — fusionarlos arrastra react-query al shell e impone una
máquina de estados a un componente que no tiene estado asíncrono. También tienen dueños y ciclos de vida distintos:
`DocumentsSidebar` es contenido de página dentro de `ChatTwoPaneLayout`, `AppSidebar` es chrome del shell fuera
de `<main>`. Lo único en común es "un `<aside>` de altura completa con un header y una lista", que
`<aside className>` ya provee — abstraerlo es generalidad especulativa. Las variantes
`tipo=Agente de Soporte` / `tipo=Asistente de Proyecto` son listas de conversaciones propiedad de los lotes
#2/#3; pueden compartir una abstracción **entre sí**, y decidir eso sin sus frames
sería adivinar.

**Estado transitorio conocido**: `/chat` va a renderizar dos rieles (el `AppSidebar` del shell + el
`DocumentsSidebar` in-page). Aceptado para el lote #1 — `/chat` se re-tematiza, no se rediseña; el lote #2 es dueño
de la resolución. Se lo nombra acá para que no se descubra en la review.

### Decisión 6 — Tipografía, radios, elevación

- `app/layout.tsx`: `Inter` → `Wix_Madefor_Text` en `--font-sans` (confirmada como exportada por Next
  14.2.35). Sin array de `weight` — usar el eje variable (payload más chico, cubre 400/500/600).
  `Familjen_Grotesk` en `--font-display` sin cambios.
- El `fontSize` de Tailwind gana una clave por token de tipografía M3, cada una con su line-height **y**
  peso: `headline-md` 28/36, `headline-sm` 24/32, `title-sm` 14/20/600, `body-lg` 16/24/400,
  `body-md` 14/20/400, `body-sm` 12/16/400, `label-lg` 14/20/500, `label-md` 12/16/500. Una clase
  por token es la costura anti-deriva y es verificable por el test estático de config.
- Radios: `sm`=4 (M3 Extra-small) ✓, `lg`=8 (Small) ✓, `xl`=12 (Medium) ✓ ya existen. **Agregar
  `2xl: calc(var(--radius) + 12px)` = 20px** (Large-increased). **`full` NO se agrega**: el
  `rounded-full` por defecto de Tailwind es `9999px`, visualmente idéntico a los `1000px` de M3 en cualquier tamaño real de elemento
  — un override redundante es en sí mismo config muerta. Desvío respecto del brief, declarado deliberadamente.
  `md`=6px está fuera de escala; tiene consumidores fuera de alcance, así que entra en el registro de bajas
  (re-apuntar a 8px cuando migren) en lugar de cambiarse bajo una pantalla no verificada.
- Espaciado: sin cambios (`0/1.5/2/3/4/6/8` ya equivale a M3 `0,6,8,12,16,24,32`).
- Elevación: `boxShadow["m3-1"] = "0 1px 3px 1px #00000026, 0 1px 2px 0 #0000004D"` (`M3/Elevation Light/1`).

## Cambios de archivos

| Archivo | Acción | Descripción |
|---|---|---|
| `app/globals.css` | Modificar | `:root` M3 dark; alias por `var()`; sin `.dark` |
| `tailwind.config.ts` | Modificar | escala de fontSize, radio `2xl`, sombra `m3-1` |
| `app/layout.tsx` | Modificar | `Wix_Madefor_Text` reemplaza a `Inter` |
| `app/page.tsx` | **Eliminar** | colisión de ruta con `(app)/page.tsx` |
| `app/(app)/page.tsx` | Crear | `inicio` en `/` |
| `app/(app)/layout.tsx` | Modificar | reescritura del shell; `AuthGuard` envuelve el chrome |
| `components/organisms/AppSidebar.tsx` + `AppSidebarClient.tsx` | Crear | riel del shell, `tipo=inicio` |
| `components/organisms/AppTopBar.tsx` + `AppTopBarClient.tsx` | Crear | barra de 54px, identidad |
| `components/molecules/UserIdentityBlock.tsx` | Crear | puro `{name, roleLabel}` |
| `components/molecules/GreetingHeader.tsx`, `ModuleCardList.tsx` | Crear | contenido puro de inicio |
| `components/atoms/ModuleCard.tsx` | Crear | `1885:21495` |
| `components/ui/text-field.tsx` | Crear | primitivo, adopción diferida |
| `components/molecules/AppNav.tsx` | Modificar | `icon`, `orientation`; literales eliminados |
| `components/molecules/AppNavClient.tsx` | **Eliminar** | superado por el registro |
| `components/organisms/UserMenuClient.tsx` | Modificar | `getInitials`; `getDisplayName` extraído |
| `lib/navigation/modules.ts` | Crear | registro + `visibleModules` |
| `lib/auth/useCan.ts` | Modificar | `canDoAnywhere` / `useCanAnywhere` (reutiliza `canDo`) |
| `lib/auth/displayName.ts`, `lib/auth/roleLabel.ts` | Crear | derivaciones puras |
| `lib/auth/oidc.ts` | Modificar | `push("/chat")` → `push("/")` |
| 8 archivos de des-hardcodeo (30 ocurrencias) | Modificar | literal → clase de token, sin cambio de comportamiento |
| `openspec/config.yaml` | Modificar | agregar bloque `testing.frontend` |

## Interfaces / Contratos

```ts
// lib/navigation/modules.ts
export interface AppModule {
  id: "support-agent" | "project-assistant";
  label: string;            // sidebar + card title
  description: string;      // card body
  href: string;             // "/chat" in batch #1
  icon: LucideIcon;
  requires: Action;         // "READ" for both
}
export function visibleModules(registry: AppModule[], claims: Claims | null): AppModule[];

// lib/auth/useCan.ts — ADDITIVE, reuses the single ROLE_PERMISSIONS table
export function canDoAnywhere(action: Action, claims: Claims | null): boolean;
export function useCanAnywhere(action: Action): boolean;

// components/molecules/AppNav.tsx — both new fields optional, existing tests unaffected
export interface NavItem { href: string; label: string; icon?: React.ReactNode }
interface AppNavProps { items: NavItem[]; activePath: string; className?: string;
                        orientation?: "horizontal" | "vertical" }
```

## Estrategia de testing

Solo frontend — desde `apps/frontend`: `npm run test`, `npm run typecheck`, `npm run lint`,
`npm run test:e2e`. **No usar `uv run pytest`** (ese es el runner del backend).

| Capa | Qué testear | Enfoque / costura |
|---|---|---|
| Estático (unit) | valores de tokens, alias, sin valores claros, sin `.dark`, claves de radius/fontSize/shadow | extender `tests/unit/tokens.test.ts` (patrón existente de lectura de archivo) |
| Estático (unit) | **cada par on-color ≥4.5:1, `--input` ≥3:1** | nuevo `tests/unit/token-contrast.test.ts` — parsea el HSL de `globals.css`, computa ratios WCAG. Vuelve ejecutable el criterio de aceptación |
| Estático (unit) | cero literales de color hardcodeados | nuevo `tests/unit/no-hardcoded-colors.test.ts`, allowlist explícita que la WU-6 vacía |
| Estático (unit) | nada de CSS muerto / integridad del registro | nuevo `tests/unit/token-ledger.test.ts` — cada alias debe conservar ≥1 consumidor `.tsx` |
| Estático (unit) | cambio de fuente, `app/page.tsx` ausente | extender `tests/unit/root-layout.test.tsx` |
| Unit (puro) | tabla de verdad de `canDoAnywhere` por rol; `visibleModules` para 0/1/N membresías; `roleLabel` exhaustivo; prioridad de `displayName` | tests de funciones planas, sin React |
| Unit (RTL) | `AppNav` vertical + icono (+ los 8 tests existentes en verde); `AppSidebar` renderiza wordmark, `TUS MÓDULOS`, un link por módulo visible, `aria-current`; `AppTopBar` identidad + rol; interpolación de `GreetingHeader`; estado vacío de `ModuleCardList`; href/hover de `ModuleCard`; `TextField` label/`aria-describedby`/`aria-invalid`/ref | Testing Library, `authStore` mockeado |
| Unit | `handleCallback` hace push a `/` | actualizar `tests/unit/lib/auth/oidc.test.ts` |
| E2E | `/` autenticada muestra saludo + 2 cards + módulos del sidebar; **`/` no autenticada → `/login`** | Playwright, `tests/e2e/helpers/auth.ts` |

## Matriz de amenazas

El cambio toca **ruteo** (ruta raíz, redirect post-login, cobertura del guard) pero ningún shell,
subproceso, automatización de VCS/PR ni clasificación de archivos ejecutables.

| Frontera | Aplicabilidad | Respuesta de diseño | Tests RED planificados |
|---|---|---|---|
| Rutas tipo documentación | N/A — sin clasificación ni ejecución de archivos | — | — |
| Selección de repositorio Git | N/A — sin invocación de git | — | — |
| Estado de commit | N/A — sin automatización de VCS | — | — |
| Estado de push | N/A — sin automatización de VCS | — | — |
| Comandos de PR | N/A — sin automatización de PR | — | — |
| **Frontera de ruta/guard** (agregada — genuinamente aplicable) | **Aplicable**: `/` pasa de un `app/page.tsx` sin proteger a un `app/(app)/page.tsx` protegido; el shell renderiza la lista de módulos del usuario como chrome | `AuthGuard` envuelve todo el shell, no solo `<main>`, así que no renderiza ningún chrome derivado de claims para `status !== "authed"`; el guard sigue renderizando `null` mientras `authenticating` (sin cambio en `frontend-auth`) | `test_root_route_redirects_anonymous_to_login` (E2E); `test_shell_renders_nothing_when_not_authed` (unit); `test_handle_callback_redirects_to_home_on_success` (unit) |

## Migración / Rollout

Sin migración de datos, sin cambio de backend, sin tocar ningún contrato de API. Nueve unidades de trabajo, cada una con una
frontera de rollback independiente; el cambio completo se revierte con un solo revert de rama (el flip de tokens
son dos archivos y es atómico — sin estado de tema parcial).

| # | Unidad de trabajo | Frontera de rollback | Depende de |
|---|---|---|---|
| 1 | Fundación de tokens (`globals.css`, `tailwind.config.ts` + 3 tests estáticos) | 2 archivos → paleta clara restaurada en toda la aplicación | — |
| 2 | Cableado tipográfico (`app/layout.tsx`) | 1 archivo | 1 |
| 3 | Parche de des-hardcodeo (8 archivos, 30 ocurrencias) | 8 ediciones mecánicas de className | 1 |
| 4 | Registro de módulos + `canDoAnywhere` + `displayName` + `roleLabel` | 4 archivos nuevos + 1 export aditivo; sin consumidores todavía | — |
| 5 | Primitivo `TextField` | 1 archivo nuevo; cero consumidores → cero radio de impacto | 1 |
| 6 | Shell (layout, sidebar, topbar, generalización de `AppNav`, eliminar `AppNavClient`) | chrome de toda ruta autenticada; el revert restaura el header de 56px | 1, 4 |
| 7 | Inicio (`(app)/page.tsx`, eliminar `app/page.tsx`, saludo, cards) | eliminar los archivos nuevos, restaurar `app/page.tsx` | 6 |
| 8 | Aterrizaje post-login → `/` (`oidc.ts` + delta de `frontend-auth`) | 1 línea + 1 test + 1 delta | 7 |
| 9 | Smoke E2E + auditoría de CSS muerto (vaciar la allowlist) | solo tests | 6, 7, 8 |

Las unidades 1–3 y 4–5 son revisables de forma independiente del shell; 6–7 son una sola intención visual y no deberían
partirse por tamaño (este proyecto no tiene umbral de cantidad de líneas). Se espera que el total exceda el
presupuesto de review de 400 líneas — `sdd-tasks` es dueño del pronóstico de PRs encadenados.

## Preguntas abiertas

- [ ] **Reducción de alcance (Decisión 2)**: confirmar el diferimiento de los frames `1873:18817`, `1873:18821`,
      `1873:18841`, `1873:18802` y de los primitivos Toast/Tooltip a los lotes #2/#3. Esto acota la
      lista de frames en alcance del proposal y elimina la única dependencia nueva.
- [ ] **`card modulos - inicio` `Property 1=Variant2`** (`1885:21496`): se asume que es hover/focus.
      Requiere una lectura en Figma de los fills/efectos de la variante. Si en cambio es "seleccionada" o "compacta",
      `ModuleCard` gana una prop.
- [ ] **`Rol: Soporte técnico`**: no es uno de los cinco roles RBAC entregados. Confirmar que la cadena de Figma
      es copy placeholder para la etiqueta de display del rol, y no un pedido de un sexto rol.
- [ ] **Valores derivados de Error/Warning**: registrados como decisión de producto, no bloqueante; aprobación
      de diseño pendiente.
- [ ] **Color de relleno del avatar** (chip `MR` en `1868:2726`) no capturado; se asume `--accent` (Secondary
      `#9fcbf2` sobre On Secondary `#09293b`, 8.83:1).
- [ ] **Asset del wordmark del sidebar**: el render muestra el wordmark de Tekiio; si es un export SVG
      o el tratamiento de texto actual está sin verificar.
