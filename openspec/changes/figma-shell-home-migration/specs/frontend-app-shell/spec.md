# Especificación frontend-app-shell

## Purpose

Define el chrome de aplicación compartido por toda ruta autenticada: el
navbar y el `sidebar-consultas`. Consumido por `frontend-home` y heredado por los
lotes #2-#5. Depende del set de tokens de `frontend-design-system`.

**Alcance diferido (decisión del usuario).** El host de toasts, el modal de compartir
chat y el tooltip de proyecto bloqueado quedan FUERA de este lote. Sus frames
(`1873:18817`, `1873:18821`, `1873:18841`, `1873:18802`) sólo se disparan desde
contextos de conversación y de proyecto que ninguna pantalla de este lote presenta:
la pantalla de inicio es un lanzador de módulos, sin lista de conversaciones ni
proyecto activo. Construirlos acá produciría un host de toasts sin emisor, un modal
de compartir sin conversación y un tooltip sin proyecto, además de sumar
`@radix-ui/react-toast`. Se especifican en el lote que primero los necesite —
previsiblemente el #2 (agente de soporte). Con este diferimiento el lote #1 no agrega
ninguna dependencia npm.

## Requirements

### Requirement: navbar-replaces-legacy-header

El header azul marino de 56px hardcodeado en `app/(app)/layout.tsx` MUST eliminarse en
el mismo commit que aterriza el nuevo navbar, estructurado según el Figma `1873:17359`.
El navbar MUST renderizar un bloque de identidad que muestre el nombre del usuario
autenticado y una línea `Rol: <role>`, usando el vocabulario de roles ya expuesto por
`authStore.claims.roles`/`useCan` (`org_admin`, `project_manager`, `analyst`,
`qa`, `viewer` — PRD §3.1); no se introduce ningún vocabulario de roles nuevo. MUST usarse
únicamente clases basadas en tokens — ningún literal de color.

#### Scenario: el header legacy se elimina junto con el nuevo navbar en un solo commit

- GIVEN el diff que introduce el nuevo navbar
- WHEN se lo inspecciona
- THEN el componente de header hardcodeado antiguo y sus tests colocados junto a él se eliminan
  en ese mismo commit

#### Scenario: el navbar renderiza el literal de rol existente del usuario autenticado

- GIVEN `authStore.claims.roles` resuelve a `analyst` para el proyecto activo
- WHEN el navbar renderiza
- THEN muestra `Rol: analyst` (o su etiqueta de display), nunca un rol inventado
- _Verificacion vitest:_ `test_navbar_renders_existing_role_literal`

### Requirement: sidebar-consultas-shell

Un nuevo componente estructural `sidebar-consultas` MUST renderizar la variante "inicio"
del Figma `1868:17121` (309x916) dentro del layout de inicio, reutilizando
`DocumentsSidebar` solo como plantilla estructural — no extendido en su lugar.

#### Scenario: el sidebar renderiza la navegación de módulos "inicio"

- GIVEN el layout de inicio
- WHEN renderiza
- THEN `sidebar-consultas` muestra las entradas de navegación de módulos según la
  variante "inicio"
- _Verificacion vitest:_ `test_sidebar_consultas_renders_inicio_variant`

