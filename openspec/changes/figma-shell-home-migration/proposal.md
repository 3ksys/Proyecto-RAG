# Proposal: migración de shell + inicio desde Figma (lote #1 de 5)

> Espejo del topic de Engram `sdd/figma-shell-home-migration/proposal`.
> Fuente de verdad del diseño: Figma `7325bmdNoMfqj4s4vtkvyV`, sección `inicio` (`1873:17415`).
> Trazabilidad PRD: §1.3 Usuarios Objetivo, §3.1 Modelo RBAC (chrome consciente del rol), §2.1 Stack
> (Next.js 14 + Tailwind, atomic design). El PRD **no tiene sección de UI/design system** — Figma es
> la fuente visual normativa.

## Intención

El producto tiene un lenguaje visual oscuro diseñado y una pantalla de aterrizaje diseñada; la aplicación
no entrega ninguno de los dos. `apps/frontend` corre una paleta Tekiio solo clara, un header azul marino de 56px y una
ruta raíz que no es más que `redirect("/chat")` — los usuarios aterrizan a mitad del flujo de trabajo sin orientación, sin
panorama de módulos y sin punto de entrada de soporte. El PRD §1.3 lista cinco roles (PM, Analyst, QA, Org Admin,
Viewer) cuya primera necesidad es *visibilidad*; hoy el producto abre en una caja de chat.

Este lote establece el **sistema de tokens, el shell y los primitivos compartidos** que los lotes
#2–#5 (agente de soporte, asistente de proyecto, gestión de fuentes, usuarios+roles) heredan. Es el
lote fundacional: todo lo que viene después consume lo que se decide acá.

## Alcance

### En alcance

| # | Unidad de trabajo | Detalle |
|---|---|---|
| 1 | **Fundación de tokens** | Reemplazo completo de `:root` en `globals.css` (claro → M3 dark), global, sin scope `.dark`. `tailwind.config.ts` espeja. |
| 2 | **Radios + tipografía** | Entradas de radio nuevas para M3 `Large-increased` (20px) y `Full` (1000px/píldora). Fuente de cuerpo `Inter` → `Wix_Madefor_Text`; se conserva `Familjen_Grotesk` para display. |
| 3 | **Aliasing de tokens transitorios** | `--nav`, `--cta`, `--cta-hover` conservan consumidores vivos fuera de este lote — se los aliasa a sus sucesores M3 en lugar de eliminarlos. Baja programada por lote (ver *Registro de bajas*). |
| 4 | **Parche de des-hardcodeo de literales** | Reemplazar literales de color hardcodeados por clases de tokens existentes. **25 ocurrencias en 8 archivos** (ver *Radio de impacto*). Mecánico: sin cambio de comportamiento, sin rediseño. |
| 5 | **Primitivos** | `Toast` (frame `1873:18817`) — primitivo nuevo + host montado. `TextField` — el primitivo aterriza, **adopción diferida**. |
| 6 | **Shell** | Reemplazar por completo el header de `app/(app)/layout.tsx` por el navbar (`1873:17359`); reestructurar `AppNav`/`AppNavClient`; agregar `sidebar-consultas` (`1868:17121`). |
| 7 | **Inicio** | `/` renderiza `inicio` (`1868:2726`) con la grilla de cards de módulo (`1885:21495`) y la entrada de soporte. Eliminar el `redirect("/chat")`. |
| 8 | **Overlays** | Modal `compartir chat`, ambos estados (`1873:18821`, `1873:18841`) y `proyecto bloqueado` (`1873:18802`), sobre el `components/ui/dialog.tsx` existente. |
| 9 | **Auditoría de no-dead-CSS** | Grep className-first sobre todos los `.tsx` antes de dar de baja cualquier token o clase. |

### Fuera de alcance

- La sección `login` de Figma (`906:21519`) — asume credenciales propias de la aplicación, lo que contradice el
  flujo OIDC PKCE ya entregado (`openspec/specs/frontend-auth/spec.md`). **Excepción:** un reemplazo de
  literal en `app/(auth)/login/page.tsx:82` (ver unidad de trabajo 4). Eso es un arreglo de legibilidad, no
  un rediseño del login.
- Rediseño de `/chat` y `/sources` — se re-tematizan por los tokens y se los vuelve *legibles*, no
  *rediseñados*. Sus frames pertenecen a los lotes #2–#4.
- Refactorizar los seis call sites artesanales de `<input>`/`<textarea>` sobre el nuevo `TextField`.
- `Switch`, `Select`, `Tooltip`, `Table/Cell`, `Paginador` — los construye el lote que primero los necesite.

## Capabilities

### Capabilities nuevas

- `frontend-design-system`: set de tokens M3 dark, escala de radios, cableado tipográfico, contrato de
  primitivos compartidos y el registro de bajas de no-dead-CSS heredado por los lotes #2–#5.
- `frontend-app-shell`: navbar, `sidebar-consultas`, host de toasts montado, molecules de overlay compartidas.
- `frontend-home`: pantalla de aterrizaje `/`, grilla de cards de módulo, entrada de soporte.

### Capabilities modificadas

- `frontend-auth`: **condicional a Q1.** La spec hoy exige `router.push('/chat')` después de
  un callback OIDC exitoso (`spec.md:153`, verificado por `test_handle_callback_redirects_to_chat_on_success`).
  Si el post-login debe aterrizar en `inicio`, esto requiere un delta.
- `frontend-e2e`: agrega escenarios de smoke de shell/inicio. Ningún escenario existente cambia — hoy ningún
  E2E verifica la ruta raíz.

## Enfoque

Reemplazo global de `:root` (Enfoque 1 de la exploración). El diseño es dark-only por decisión de producto;
un scope `.dark` requeriría inventar valores claros que nadie diseña, y esa dualidad es
en sí misma CSS muerto — violaría el propio criterio de aceptación de este cambio.

El flip de tokens es **atómico y a nivel de aplicación**: `/chat`, `/sources` y `/login` se re-tematizan en el instante en que
aterriza. Esa es la consecuencia deliberada de la decisión dark-only, y es la razón por la que la unidad de trabajo 4 es
obligatoria y no una limpieza.

## Radio de impacto — literales claros hardcodeados

La exploración señaló dos archivos. La evidencia directa de grep muestra **ocho**, y el mismo razonamiento
que volvió obligatorio el parche aplica a todos ellos:

| Archivo | Líneas | Ruta afectada |
|---|---|---|
| `components/atoms/SourceTypeSelector.tsx` | 57, 66 | `/sources` |
| `components/molecules/ProjectSelector.tsx` | 35, 43 | `/sources` |
| `components/molecules/SourceConfigFields.tsx` | 80, 90, 186, 195, 224, 232 | `/sources` |
| `components/organisms/CreateSourceForm.tsx` | 339, 348, 613, 640 | `/sources` |
| `app/(app)/sources/page.tsx` | 47, 51 | `/sources` |
| `components/organisms/ChatPanel.tsx` | 152, 154, 155, 156, 158 | `/chat` |
| `components/organisms/ChatComposer.tsx` | 63, 90, 91 | `/chat` |
| `app/(auth)/login/page.tsx` | 82 | `/login` |

Parchear solo los dos archivos nombrados originalmente igual entrega una burbuja de "pensando" blanca en `/chat`
(`ChatPanel.tsx:152`), labels de formulario grises sobre negro en todo `/sources`, y una cadena ilegible en
`/login`. **Las 25 ocurrencias están en alcance bajo una única regla acotada: literal → clase de token existente.**

## Registro de bajas (nada de CSS muerto)

`--nav`, `--cta`, `--cta-hover` *no* son bajas gratuitas en este lote — tienen consumidores vivos
fuera de él:

| Token | Consumidores que quedan después del lote #1 | Acción ahora |
|---|---|---|
| `--nav` / `--nav-foreground` | `ChatPanel.tsx:125,149` | Alias → M3 `Surface` / `On Surface`; baja en el lote #2 |
| `--cta` / `--cta-foreground` / `--cta-hover` | `ChatComposer.tsx:74`, `CreateSourceForm.tsx:731`, `login/page.tsx:102` | Alias → M3 `Primary` / `On Primary`; baja cuando migre el último consumidor |

El aliasing mantiene legible a cada consumidor con **cero ediciones de componente** y convierte la eventual remoción en
un renombre mecánico de clase. Un token con un consumidor vivo no es CSS muerto; darlo de baja acá
rompería tres pantallas, incluida `/login` que está fuera de alcance.

`--destructive`, `--warning`, `--danger` tienen **consumidores vivos** (`badge.tsx`, `ConfidenceBadge`,
`DeleteConfirmDialog`, `DocumentsSidebar`, `SourcesPanel`, `UserMenuClient`, `CreateSourceForm`,
`MessageBubble`) — deben recibir valores oscuros en este lote. Por lo tanto, el esquema M3 de Error/Warning faltante
es **bloqueante, no diferible**.

## Resuelto durante el proposal

| Hueco | Resolución | Evidencia |
|---|---|---|
| Disponibilidad de Wix Madefor Text | **Resuelto — disponible.** `Wix_Madefor_Text` está exportada por el Next 14.2.35 instalado: pesos 400/500/600/700/800 + `variable`, subsets incl. `latin`/`latin-ext`. **No hace falta fallback con `next/font/local`.** | `apps/frontend/node_modules/next/dist/compiled/@next/font/dist/google/index.d.ts:15890-15899` |
| Ruta raíz | `inicio` reemplaza `/`; se elimina `redirect("/chat")`. Ningún E2E lo verifica. | zanjado |
| Scope de tokens | `:root` global, sin `.dark`. | zanjado |

## Sin resolver — debe cerrarse en `sdd-design`

| Hueco | Resolución propuesta |
|---|---|
| **No hay valor de "On Primary"** | Re-consultar las variables de Figma en un frame que efectivamente renderice un botón primary (CTA de la card `1885:21495`, modal `1873:18821`). Solo si está ausente, derivarlo según las reglas de contraste M3 — un tono oscuro ≥4.5:1 sobre `#afe9ef`, consistente con la familia `On Secondary #09293b` / `On Success #0e5844`. Nunca caer en blanco por defecto. |
| **No hay esquema de Error/Warning** | La misma re-consulta primero (algún estado de error debe existir en alguna parte del archivo). Si genuinamente está ausente, definir pares oscuros de Error/Warning conformes a M3 y registrarlos como decisión de producto, no como import de Figma. Bloqueante — hay consumidores vivos. |
| **Mapeo de Outline** | Decidir `--muted` / `--border` / `--input` contra `Outline #8a9296` / `Outline Variant #40484c` / `Surface Variant #40484c`. |
| **Contenido de frames** | El ejecutor de exploración no tuvo acceso a herramientas de Figma; los frames son solo nombre+dimensiones. Re-verificar el contenido de `inicio - soporte` y `sidebar-consultas` antes de congelar los contratos de componente. |

## Recomendación sobre TextField

**Aterrizar el primitivo, diferir la adopción.** Construir `components/ui/text-field.tsx` y adoptarlo *solo* en
componentes creados por este lote. **No** refactorizar `ChatPanel`, `ChatComposer`, `CreateSourceForm`,
`SourceConfigFields`, `DocumentsSidebar`, `DocSearchInput` ahora.

Razonamiento: este lote tiene exactamente una intención revisable — *establecer el design system, el shell y el inicio*.
Refactorizar seis call sites suma seis superficies de test bajo Strict TDD y riesgo de regresión en dos pantallas
que no están verificadas al píxel hasta los lotes #2–#4. Sus literales claros ya se resuelven mecánicamente
por la unidad de trabajo 4, así que diferir la adopción no cuesta nada a nivel visual. Cada lote posterior adopta `TextField` para
los call sites de los que es dueño.

## Contrato establecido para los lotes #2–#5

1. **Tokens**: el set M3 dark en `:root` es la única fuente de color. Nada de literales hardcodeados, nunca.
2. **Radios**: `Small` 8 / `Large-increased` 20 / `Full` 1000 son los pasos disponibles.
3. **Tipografía**: `Wix_Madefor_Text` para cuerpo/labels, `Familjen_Grotesk` para display.
4. **Shell**: el navbar + `sidebar-consultas` son propiedad de `frontend-app-shell`; los lotes posteriores renderizan
   *dentro* de él, no lo forkean.
5. **Primitivos**: `Toast` y `TextField` existen — los lotes posteriores los adoptan, no los reinventan.
6. **Registro de bajas**: cada lote da de baja los tokens transitorios cuyo último consumidor migra.
7. **Espaciado**: los defaults de Tailwind ya coinciden con M3 `space-075..400` — sin cambios de config, nunca.

## Áreas afectadas

| Área | Impacto | Descripción |
|---|---|---|
| `apps/frontend/app/globals.css` | Modificado | Reemplazo completo de `:root` |
| `apps/frontend/tailwind.config.ts` | Modificado | Espejos de color, escala de radios |
| `apps/frontend/app/layout.tsx` | Modificado | Cambio de fuente |
| `apps/frontend/app/(app)/layout.tsx` | Modificado | Header reemplazado por completo |
| `apps/frontend/app/page.tsx` | Modificado | Redirect → `inicio` |
| `apps/frontend/components/molecules/AppNav.tsx`, `AppNavClient.tsx` | Modificado | Reestructuración de nav; elimina el `text-white` hardcodeado |
| `apps/frontend/components/organisms/UserMenuClient.tsx` | Sin cambios | Ya está guiado por tokens — se re-tematiza gratis |
| `apps/frontend/components/ui/toast.tsx`, `text-field.tsx` | Nuevo | Primitivos |
| `apps/frontend/components/organisms/` (sidebar, inicio, card de módulo, modales) | Nuevo | Shell + inicio |
| 8 archivos listados en *Radio de impacto* | Modificado | Literal → token, mecánico |
| `openspec/config.yaml` | Modificado | Registrar los comandos de testing del frontend |

## Testing (OBLIGATORIO — no usar el runner del backend)

`openspec/config.yaml` registra `test_runner: "uv run pytest"`, que describe **solo el backend**.
Este cambio es **solo de frontend**. Desde `apps/frontend`:

| Comando | Propósito |
|---|---|
| `npm run test` | Vitest + Testing Library |
| `npm run typecheck` | `tsc --noEmit` |
| `npm run lint` | `next lint` |
| `npm run test:e2e` | Playwright |

Agregar un bloque `testing.frontend` a `openspec/config.yaml` para que ninguna fase posterior corra el runner equivocado.

## Riesgos

| Riesgo | Probabilidad | Mitigación |
|---|---|---|
| M3 Error/Warning ausente, pero hay consumidores vivos que necesitan valores | Alta | Gate bloqueante en `sdd-design`: re-consultar Figma, si no definir y registrar como decisión de producto |
| "On Primary" equivocado → botones primary ilegibles | Media | Nunca caer en blanco por defecto; contraste ≥4.5:1 como criterio de aceptación |
| Contenido de frames sin verificar (sin acceso a Figma durante la exploración) | Alta | `sdd-design` re-verifica los frames antes de congelar los contratos de componente |
| La baja de un token rompe una ruta no migrada | Media | Gate de grep className-first antes de cualquier baja; registro de bajas |
| Nueva dependencia `@radix-ui/react-toast` | Baja | Una sola dependencia bien acotada; ya es la familia Radix del proyecto |
| El lote se infla por los primitivos | Media | Solo `Toast` + `TextField`; todos los demás explícitamente diferidos |
| El post-login sigue aterrizando en `/chat`, el inicio nunca se ve | Media | Q1 — resolver antes de `sdd-spec` |

## Rollback

Un solo revert de la rama del cambio. El flip de tokens está contenido en `globals.css` + `tailwind.config.ts`
(dos archivos) y es atómico — revertir restaura la paleta Tekiio clara en todas las rutas
simultáneamente, sin estado de tema parcial. Las rutas/componentes nuevos son archivos aditivos; las únicas
ediciones destructivas son el header de `app/(app)/layout.tsx` y el redirect de `app/page.tsx`, y el
revert restaura ambos verbatim. Sin migración de datos, sin cambio de backend, sin tocar ningún contrato de API.

## Dependencias

- Acceso al archivo de Figma durante `sdd-design` para la re-verificación de frames y la re-consulta de variables M3.
- `@radix-ui/react-toast` (nueva).
- Sin dependencia de backend, API ni infraestructura. Nada bloquea a los lotes #2–#5.

## Criterios de éxito

- [ ] `:root` lleva el set M3 dark; no queda ningún valor claro; no existe bloque `.dark`.
- [ ] Cero literales de color hardcodeados alcanzables en cualquier ruta (verificado por grep sobre todos los `.tsx`).
- [ ] Nada de CSS muerto: cada token de `globals.css` tiene ≥1 consumidor vivo por className, probado por grep.
- [ ] `inicio` renderiza en `/`; el `redirect("/chat")` está eliminado, no comentado.
- [ ] El header viejo de `(app)/layout.tsx` está eliminado en el mismo commit que el nuevo navbar.
- [ ] Strict TDD respetado: un test que falla precede a cada unidad de implementación.
- [ ] `npm run test`, `npm run typecheck`, `npm run lint`, `npm run test:e2e` todos en verde desde `apps/frontend`.
- [ ] Cada par on-color cumple un contraste ≥4.5:1.
- [ ] Los tests colocados junto a los componentes superados se eliminan junto con ellos.
- [ ] El contrato del lote (los 7 ítems de arriba) queda registrado para los lotes #2–#5.

## Ronda de preguntas del proposal

El ejecutor no pudo preguntar de forma interactiva. Estas necesitan confirmación del usuario antes de `sdd-spec`:

1. **Aterrizaje post-login.** `frontend-auth` exige `router.push('/chat')` después del callback OIDC
   (`spec.md:153`, forzado por test). Si `inicio` es la pantalla de aterrizaje, ¿el login debería aterrizar en `/`?
   *Recomendado: sí* — de lo contrario el flujo de entrada principal nunca ve el nuevo inicio. Costo: un cambio
   de una línea, una actualización de test, un delta de `frontend-auth`.
2. **Parche de literales ampliado.** La decisión zanjada nombraba dos archivos; la evidencia muestra ocho (25 ocurrencias).
   Confirmar que la regla acotada aplica a todos ellos — incluida una línea en la página `/login`, que por lo demás
   está fuera de alcance. *Recomendado: sí* — de lo contrario `/chat` y `/sources` entregan regresiones visibles.
3. **Valores de Error/Warning.** Si Figma no tiene esquema de Error/Warning en ninguna parte, ¿acepta valores
   derivados de M3 definidos por este cambio como decisión de producto registrada, o el lote debe bloquearse?
4. **Punto de entrada de soporte.** `inicio - soporte` es greenfield. ¿"soporte" es un link a un canal
   externo, un formulario in-app, o la entrada al agente de soporte del lote #2? Esto determina si la pantalla
   de inicio necesita cableado de backend o es estática en este lote.
5. **Cards de módulo.** ¿Las cards de módulos todavía no construidos (lotes #2–#5) deberían renderizar como deshabilitadas/próximamente,
   o estar ocultas hasta que aterrice su lote? Esto también es una pregunta de visibilidad por rol (PRD §3.1).

**Supuestos si no se responden:** (1) el post-login sigue siendo `/chat`, sin delta de `frontend-auth`; (2) las 25
ocurrencias se parchean; (3) Error/Warning derivados de M3 se definen acá; (4) la entrada de soporte es un link estático,
sin cableado de backend; (5) las cards de módulos no construidos renderizan deshabilitadas con un affordance de "próximamente".
