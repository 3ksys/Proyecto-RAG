# Exploración: figma-shell-home-migration

> Lote #1 de 5 de la migración Figma de "Plataforma Tekiio | On-boarding".
> Todo lo que viene después hereda el shell, el sistema de tokens y los primitivos que se deciden acá.
>
> **Nota de persistencia.** Este archivo es el espejo openspec del topic de Engram
> `sdd/figma-shell-home-migration/explore`. El ejecutor de exploración no tenía herramienta de
> escritura en el filesystem, así que el orquestador persistió esta copia. El contenido es
> equivalente al artefacto de Engram.

## Alcance

Migrar la sección `inicio` de Figma (`1873:17415`, file key `7325bmdNoMfqj4s4vtkvyV`) a
`apps/frontend`: el shell de la aplicación (navbar, sidebar) más la pantalla de inicio y sus
overlays de soporte.

**Explícitamente fuera de alcance:** la sección `login` de Figma (`906:21519`). Asume
credenciales propias de la aplicación, lo que contradice la autenticación OIDC PKCE ya entregada
(`openspec/specs/frontend-auth/spec.md`, `apps/frontend/app/(auth)/login/page.tsx`).
Este cambio no toca la autenticación.

## Frames en alcance

| Nodo | Nombre | Tamaño | Disposición |
|---|---|---|---|
| `1868:2726` | inicio - soporte | 1920x916 | NUEVO — no existe ruta equivalente |
| `1873:17359` | navbar | 1612x593 | Reutilización parcial — reestructuración estructural |
| `1868:17121` | sidebar-consultas | 1050x1022 | NUEVO — `DocumentsSidebar` es solo una plantilla estructural |
| `1873:18817` | toast compartido | 385x74 | NUEVO — no existe infraestructura de toasts |
| `1873:18821` | compartir chat - modal | 600x278 | Reutilizar `components/ui/dialog.tsx` + molecule de contenido nueva |
| `1873:18841` | compartir chat - modal | 600x278 | Segundo estado del mismo modal |
| `1873:18802` | proyecto bloqueado | 356x36 | Reutilizar `components/ui/dialog.tsx` + molecule de contenido nueva |
| `1885:21495` | card modulos - inicio | 440x474 | Atom/molecule nueva |

## Estado actual

`apps/frontend` — Next.js 14.2.35 App Router, Tailwind 3.4 con tokens de variables CSS al
estilo shadcn, Zustand 5, next-intl 4, Vitest 4.1.8 + Testing Library, Playwright 1.60.

### Sistema de tokens — solo claro, requiere reemplazo y no remapeo

`apps/frontend/app/globals.css` contiene un único bloque `:root` comentado explícitamente
*"Tekiio Design Tokens — light-only (no dark-mode block)"*: fondo blanco, `--nav` azul marino
(`#143b54`), `--primary` teal (`#0f7387`), `--cta` naranja (`#e5843c`). No hay clase `.dark`,
ni entrada `darkMode` en la config de Tailwind, ni `next-themes`.

`apps/frontend/tailwind.config.ts` espeja unas quince claves semánticas sobre esas variables.

Esto es un **reemplazo total de valores**, no un remapeo de una paleta oscura existente.

### Fuentes

`apps/frontend/app/layout.tsx` ya cablea `Familjen_Grotesk` — que coincide con la fuente
display de Figma — junto a `Inter` para el texto de cuerpo. El diseño especifica **Wix Madefor Text** para
cuerpo y labels, así que `Inter` es el objetivo del cambio.

Wix Madefor Text está en Google Fonts desde 2022 y es muy probable que sea importable mediante
`next/font/google` como `Wix_Madefor_Text`, pero esto **no fue verificado** contra el snapshot
de datos de fuentes que viene con el Next 14.2.35 instalado.

### Shell

`apps/frontend/app/(app)/layout.tsx` es el shell actual: un header azul marino hardcodeado que envuelve
`AppNavClient`, `UserMenuClient` y `AuthGuard`. Se reemplaza por completo.

El frame navbar de Figma es 1612x593, mucho más alto que la barra actual de 56px, lo que implica un
rediseño estructural y no un reskin.

### Inicio

El inicio no existe. `apps/frontend/app/page.tsx` es un `redirect("/chat")` pelado. La pantalla
`inicio` de Figma es greenfield.

Ningún test end-to-end verifica directamente el redirect de la raíz `/` — cada llamada a `page.goto`
apunta a `/chat`, `/sources` o `/login` —, así que el riesgo de acoplamiento al cambiar la ruta raíz
es menor de lo que se asumía inicialmente.

### Primitivos

`components/ui/` contiene únicamente `badge.tsx`, `dialog.tsx`, `hover-card.tsx`, `sheet.tsx` y
`skeleton.tsx`, todos basados en Radix.

## Tabla de remapeo de tokens

| Variable | Valor actual | Origen M3 | Estado |
|---|---|---|---|
| `--background` | blanco | Background `#0f0f0f` | directo |
| `--foreground` | `#18232e` | On Surface `#dee3e6` | directo |
| `--card` / `--popover` | blanco | Surface `#1e1f20` | directo |
| `--primary` | teal | Primary `#afe9ef` | **no se capturó ningún "On Primary" — HUECO** |
| `--secondary` (+ foreground) | — | Secondary `#9fcbf2` / On Secondary `#09293b` | directo |
| `--success` (+ foreground) | — | Success `#a2ecd8` / On Success `#0e5844` | directo |
| `--muted` / `--border` / `--input` | grises | Outline `#8a9296` / Outline Variant `#40484c` | requiere decisión de mapeo |
| `--destructive` / `--warning` / `--danger` | rojo / ámbar | **no se capturó ningún esquema Error o Warning** | **HUECO** |
| `--nav`, `--cta`, `--cta-hover` | azul marino / naranja | sin contraparte M3 | probablemente obsoletos — candidatos a baja |
| `--radius` | 8px | coincide con `Small`; `Large-increased` (20) y `Full` (1000) no tienen slot | requiere entradas nuevas en la config |
| espaciado | default de Tailwind | los `space-075`..`space-400` de M3 ya coinciden con `1.5/2/3/4/6/8` de Tailwind | no requiere cambios |

## Hueco de primitivos

Confirmados como faltantes, con cero archivos y cero dependencias: **Switch**, **Select** (con estilos),
**Toast**, **Tooltip**, **Table/Cell**, **Paginador**.

**TextField** también falta como primitivo compartido. Hoy hay seis archivos que arman a mano
elementos `<input>` / `<textarea>` crudos: `ChatPanel`, `ChatComposer`, `CreateSourceForm`,
`SourceConfigFields`, `DocumentsSidebar`, `DocSearchInput`.

## Deuda preexistente descubierta

`components/molecules/ProjectSelector.tsx:43` y `components/atoms/SourceTypeSelector.tsx:66`
son elementos `<select>` nativos hardcodeados con `bg-white`, `border-gray-300` y
`text-gray-700` literales. **No** consumen ningún token de variable CSS.

Se van a ver visiblemente rotos — un control blanco sobre fondo oscuro — en el momento en que los tokens
cambien, aun cuando ambos archivos quedan fuera del alcance de shell e inicio.

## Enfoques considerados

### 1. Reemplazo global de `:root`, sin scope `.dark`

- **A favor:** coincide con la decisión de producto confirmada de dark-only; una sola fuente de verdad; no
  inventa un fallback claro que nadie diseña.
- **En contra:** re-tematiza `/chat` y `/sources` de inmediato; los componentes sin tokens se ven rotos
  hasta que se los parchee.
- **Esfuerzo:** bajo.

### 2. Clase `.dark` acotada solo a las rutas migradas

- **A favor:** protege las rutas no migradas durante el rollout.
- **En contra:** contradice la decisión de dark-only, ya que no existen valores claros diseñados para dejar en
  `:root`; crea una dualidad temporal que es en sí misma CSS muerto para borrar después, en conflicto con
  la propia restricción de no-dead-CSS de este cambio.
- **Esfuerzo:** medio.

**Recomendación: Enfoque 1.**

## Restricciones que se arrastran a este cambio

1. **Strict TDD está activo** (`openspec/config.yaml: strict_tdd: true`). Los tests se escriben primero.
2. **Nada de CSS muerto.** Las clases sin uso deben eliminarse, incluidas las preexistentes que quedan
   huérfanas al reemplazar una pantalla. Esto es un criterio de aceptación, no una limpieza opcional.
3. **Comandos de test del frontend.** `openspec/config.yaml` registra `test_runner: "uv run pytest"`,
   que describe solo el **backend**. Este cambio es solo de frontend. Desde `apps/frontend`:
   `npm run test` (Vitest), `npm run typecheck` (`tsc --noEmit`), `npm run lint` (`next lint`),
   `npm run test:e2e` (Playwright). A las fases posteriores hay que decírselo explícitamente.

## Riesgos

| Riesgo | Impacto |
|---|---|
| El ejecutor de exploración no tenía herramientas MCP de Figma, así que el contenido de los frames más allá del nombre y las dimensiones no se re-verificó de forma independiente | Se requiere re-confirmación en tiempo de diseño antes de implementar |
| El flip global de tokens re-tematiza `/chat` y `/sources` de inmediato | Presión de scope-creep sobre las rutas no migradas |
| Los esquemas M3 de Error/Warning y el valor "On Primary" están ausentes del set de variables capturado | Bloquea un mapeo de tokens completo; requiere una decisión en tiempo de diseño |
| Los primitivos nuevos de la familia Radix (Toast, Select, Tooltip) suman dependencias más superficie de test bajo Strict TDD | Puede inflar el lote #1 si no se lo acota con firmeza |
| El export exacto y los pesos de Wix Madefor Text en `next/font/google` no están verificados contra Next 14.2.35 | El cambio de fuente puede necesitar un fallback local con `next/font/local` |
| La escala de radios necesita entradas nuevas de Tailwind para `Large-increased` y `Full` | Menor, pero bloquea la fidelidad de píxel hasta que se agreguen |
| El bloque de testing de `openspec/config.yaml` es solo de backend | Las fases posteriores podrían correr el runner equivocado bajo Strict TDD |

## Preguntas abiertas resueltas por el orquestador

1. **¿Se acepta que el flip global de tokens re-tematice `/chat` y `/sources` de inmediato?** — Sí.
   Enfoque 1. El diseño es dark-only por decisión explícita de producto; acotarlo a `.dark` crearía
   exactamente el CSS muerto que este cambio prohíbe.
2. **¿Entra en alcance un parche mínimo de consumo de tokens en `ProjectSelector` y `SourceTypeSelector`?**
   — Sí, obligatorio. Sin eso el lote #1 entrega una regresión visible en `/sources`.
   Acotado estrictamente a reemplazar literales de color hardcodeados por clases de tokens existentes; sin
   cambio de comportamiento, sin rediseño.
3. **¿`inicio` reemplaza `/` o vive en una ruta nueva `/inicio`?** — Reemplaza `/`. El
   `app/page.tsx` actual es solo un placeholder de redirect, el diseño presenta `inicio` como la
   pantalla de aterrizaje con cards de módulo, y ningún test end-to-end verifica el redirect de la raíz.

## Estado

Listo para proposal.
