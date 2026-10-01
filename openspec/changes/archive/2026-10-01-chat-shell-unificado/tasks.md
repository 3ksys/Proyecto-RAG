# Tasks — chat-shell-unificado

Carril **Chico** (sin migración, sin capability nueva, sin auth/RLS): spec delta + tasks inline +
apply en una pasada (4 unidades, un batch) + 1 lente. Origen: QA del deploy de dev, cuatro
decisiones del usuario del 2026-10-01.

## Specs

- [x] 0.1 `specs/frontend-app-shell`: MODIFIED `sidebar-consultas-shell` (rige en toda ruta y absorbe
  la lista de la variante retirada), MODIFIED `shell-contrato-visual-del-rebrand`, REMOVED
  `sidebar-agente-de-soporte-variant-renders-conversation-list` y
  `chat-module-rail-double-highlight-declared-deviation`.
- [x] 0.2 `specs/chat-query`: ADDED `la-pregunta-de-cada-turno-queda-fija-mientras-se-lee-su-respuesta`,
  MODIFIED `chat-contrato-visual-del-rebrand` (sin follow-ups) y `chat-composer-drops-new-chat-button`
  (referencia).
- [x] 0.3 `specs/frontend-design-system`: ADDED `los-controles-nativos-se-pintan-en-esquema-oscuro`.

## Código (Strict TDD)

- [x] 1 **Un solo sidebar.** RED `test_sidebar_renders_the_same_inicio_shell_under_chat_routes`
  (`it.each` `/chat`, `/chat/c-1`). GREEN: `AppSidebar.tsx` pierde la variante `agente-de-soporte`,
  el riel y las props sin lector (`variant`, `items`, `activePath`); `AppSidebarClient.tsx` pierde
  la rama `isChatRoute` y la lectura de `MODULE_REGISTRY`. Tests de la variante y del riel
  retirados; `app-layout.test.tsx` afirma `CONSULTAS` en vez de `AGENTE DE SOPORTE`.
- [x] 2 **Pregunta fijada por turno.** RED 7 tests en `ChatPanel.test.tsx` + e2e
  `tests/e2e/chat-pinned-question.spec.ts`. GREEN: `TranscriptTurn` (fila `sticky top-0 z-10
  bg-background`, centinela + `IntersectionObserver` con raíz en la transcripción, botón
  `Ir al inicio de esta consulta` con `line-clamp-2`), usado por los turnos respondidos, fallidos y
  en vuelo.
- [x] 3 **Sin chips de seguimiento fijos.** RED `test_an_answered_turn_renders_no_static_follow_up_chips`.
  GREEN: borrados `FOLLOW_UP_PROMPTS` y su render en `ChatPanel.tsx`. `FollowUpChips` se conserva
  (lo usa `EmptyQueryState`).
- [x] 4 **Controles nativos oscuros.** RED en `tokens.test.ts` y `root-layout.test.tsx`. GREEN:
  `:root { color-scheme: dark }` y `export const viewport = { colorScheme: "dark" }`.

## Corrección (RELIABILITY-001/002/003)

- [x] C1 **La pregunta fijada es una superposición.** RED: e2e
  `test_a_long_pinned_question_does_not_oscillate_when_the_scroller_rests_inside_the_clamp_band`
  (91 transiciones en 1500ms: recortar la burbuja del flujo disparaba el scroll anchoring), 8 unit
  rojos y 3 e2e de `chat-pinned-question.spec.ts` rojos. GREEN: la burbuja del flujo nunca cambia;
  una pista `absolute inset-0 z-10 pointer-events-none [overflow-anchor:none]` por turno contiene la
  barra `sticky top-0 bg-background` (sólo fijada) con el botón compacto `line-clamp-2`, nombrado
  `Ir al inicio de la consulta: {pregunta}`, que pinta la pregunta con `attr(data-question)`. El
  foco que está dentro de la barra pasa al turno antes de que se desmonte. Nuevo e2e
  `test_the_pinned_bar_is_pushed_away_by_the_end_of_its_own_turn`.

## Verificación

- [x] 5.1 Focalizados (35 archivos, incluidos los guards transversales) verdes; `typecheck`,
  `typecheck:e2e`, `lint` limpios.
- [x] 5.2 Mutaciones: quitar `sticky` (unit + e2e rojos), volver a renderizar follow-ups, volver a
  poner la rama de `/chat`, quitar `color-scheme` (CSS y viewport), y cuatro más sobre
  `TranscriptTurn`.
- [x] 5.3 e2e completo (26 tests tras la corrección C1) contra build real con mock backend.

## Follow-ups

- [ ] F1 `/project-assistant` quedó **sin ningún enlace**: el riel de `/chat` era su única entrada
  (`MODULE_REGISTRY` sólo lo leía el riel; ni el inicio ni el menú de usuario lo enlazan). La ruta
  sigue viva y alcanzable por URL. Decidir si se enlaza desde otro lugar o se retira.
- [ ] F2 `AppNav.tsx` y `lib/navigation/modules.ts` (`MODULE_REGISTRY`, `visibleModules`) quedaron
  **sin consumidor de producción**. No se borraron en este Chico porque su retiro arrastra
  requirements vivos: `app-nav-supports-icon-only-rendering` (`frontend-app-shell`),
  `aria-current-exclusivity` y el par compuesto del contraste de `AppNav` (`frontend-design-system`),
  los alias `--nav`/`--nav-foreground` del ledger de tokens y la propiedad fail-closed de
  `visibleModules` que citan `frontend-app-shell`/`frontend-home`. Hacerlo en un cambio propio,
  con el grep de referencias en el mismo commit.
- [ ] F3 `aria-current-exclusivity` cita un verificador que no existe
  (`test_sidebar_never_marks_more_than_one_item_current_when_hrefs_collide`, `AppSidebar.test.tsx`) y
  describe "hoy el caso en `/chat`". Deuda previa a este cambio, encontrada al grepear.
- [ ] F4 Generar follow-ups reales (backend): que `/query` devuelva sugerencias derivadas de la
  conversación y el chat las renderice sólo cuando vengan.
- [ ] F5 **SCOPED-001** (validador acotado, WARNING info): ningún test afirma que la barra fijada
  **pinta** el texto de la pregunta. Quitar `before:content-[attr(data-question)]` de `ChatPanel.tsx`
  deja todo verde: el unit (`ChatPanel.test.tsx`) sólo lee el atributo `data-question`, y el e2e de
  oscilación sólo exige que la burbuja compacta sea más baja que la del flujo (una vacía también lo
  es). Agregar un e2e que lea el `::before` computado (o el alto de dos líneas) de la burbuja compacta.
