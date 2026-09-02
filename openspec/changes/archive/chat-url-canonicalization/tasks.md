# Tasks: chat-url-canonicalization (frontend only)

> **Carril CHICO**, declarado antes de elegir fases: sin migración, sin capability de backend, sin
> auth/RLS/multitenancy. Spec delta de una página + tasks inline → apply en un batch → un lente.
> Ramificar desde `dev`. El backend queda intacto.
>
> **Paths relativos a `apps/frontend/`** salvo los prefijados `openspec/`.
>
> **Strict TDD: ON, honrado literalmente.** RED → correrlo → registrar el mensaje real de fallo →
> GREEN → MUTACIÓN AL FINAL. Un rojo por la razón equivocada no es evidencia.
>
> **La mutación va ÚLTIMA, contra el código que se shipea.** Si un gate obliga a tocar el código
> después de mutar, la evidencia de mutación vence y hay que repetirla.
>
> **Idioma de artefactos:** código, comentarios, docstrings y nombres de test en INGLÉS. Los dos
> archivos de spec (delta y live) en español, porque el archivo que modifican está en español.

## 1. RED — tests primero

- [x] 1.1 `tests/unit/useConversationTurns.test.ts`: agregar
      `test_conversation_turns_query_options_request_the_same_endpoint_as_the_hook` y
      `test_prefetching_with_the_query_options_warms_the_exact_entry_the_hook_reads`. El segundo es
      el que carga el peso: prueba por **identidad de caché** (no comparando dos literales) que la
      entrada que calienta el prefetch es la que lee el hook.
- [x] 1.2 `tests/unit/ChatPanel.test.tsx`: agregar
      `test_first_adopted_conversation_id_is_announced_to_the_parent`,
      `test_follow_up_turn_on_the_same_conversation_is_not_announced_again`,
      `test_an_already_pinned_conversation_never_announces_an_adoption`,
      `test_chat_panel_contains_no_chat_route_literal` y
      `test_new_conversation_intent_after_a_canonicalized_url_yields_a_clean_panel`.
- [x] 1.3 `tests/unit/ChatPage.test.tsx`: **retirar**
      `test_new_param_url_is_not_canonicalized_after_first_answer` y agregar
      `test_new_param_url_is_canonicalized_after_first_answer`,
      `test_turns_are_prefetched_before_the_canonicalizing_navigation`,
      `test_canonicalizing_navigation_still_happens_when_the_prefetch_rejects`,
      `test_bare_chat_does_not_canonicalize_after_first_answer` y
      `test_new_param_tab_renders_a_blank_composer_before_any_answer`.
- [x] 1.4 Confirmar RED y registrar los mensajes. **Resultado: 8 failed | 43 passed | 2 skipped.**
      Los 5 tests de frontera (alcance acotado, panel sin rutas, remontaje limpio) arrancan verdes a
      propósito: son guardas contra ensanchamiento, y su no-vacuidad la prueba la mutación de 4.1.

## 2. GREEN — implementación

- [x] 2.1 `lib/api/useConversationTurns.ts`: exportar `conversationTurnsQueryKey` y
      `conversationTurnsQueryOptions`, y reconstruir el hook **a partir de esa factory** (`...options`
      + `enabled`), de modo que clave y fetcher tengan UNA sola definición. Sin aserciones non-null y
      sin tipos que mientan: la factory acepta los ids nullable que el hook le pasa.
- [x] 2.2 `components/organisms/ChatPanel.tsx`: agregar la prop opcional
      `onConversationAdopted?: (conversationId: string) => void`, invocada desde el `onSuccess` de
      `useQueryKnowledge` justo después de `setActiveConversationId`, **solo si el id difiere del
      `activeConversationId` vigente**. Cero conocimiento de rutas: no importa `next/navigation`, no
      construye URLs.
- [x] 2.3 `app/(app)/chat/page.tsx`: `useRouter()` + `useQueryClient()`; handler
      `handleConversationAdopted` que retorna temprano si no es `isDetachedNewChat` (o falta
      `activeProjectId`), hace `await queryClient.prefetchQuery(conversationTurnsQueryOptions(...))`
      dentro de `try/catch`, y **después** `router.replace(\`/chat/${id}\`)`. La promesa flotante va
      envuelta en `void (async () => ...)()` para que ningún rechazo escape.
- [x] 2.4 Correr el set dirigido extendido (todo archivo de test que mockee los símbolos cambiados)
      más los guards transversales.

## 3. Documentación y spec — retirar el MUST colgado

- [x] 3.1 `openspec/specs/chat-query/spec.md` (**live**): `MODIFIED`
      `conversation-route-intent-resolves-panel-state` — reemplazar el párrafo de no-canonicalización
      y su escenario de recarga; `ADDED`
      `new-chat-url-is-canonicalized-after-first-answer` con sus 9 escenarios.
- [x] 3.2 `openspec/changes/chat-url-canonicalization/specs/chat-query/spec.md`: la delta con los
      mismos dos bloques, para que el merge al archivar sea idéntico al live.
- [x] 3.3 Docstrings que afirmaban lo contrario: `app/(app)/chat/page.tsx` ("Deliberately NOT
      canonicalized afterward"), `components/organisms/ChatPanel.tsx` (adopción solo en memoria) y
      `components/organisms/ConversationTitleClient.tsx` (el KNOWN GAP, que este cambio cierra sin
      tocar su lógica).
- [x] 3.4 Barrido `grep -rn "canonicaliz"` sobre `openspec/specs` y `apps/frontend`: cero
      afirmaciones de no-canonicalización fuera de `openspec/changes/archive/` (que es historia y
      MUST quedar intacta).

## 4. Mutación — obligatoria, y ÚLTIMA

- [x] 4.1 Mutar la **garantía de orden**: mover `router.replace` antes del `await` del prefetch en
      `app/(app)/chat/page.tsx`. Confirmar que
      `test_turns_are_prefetched_before_the_canonicalizing_navigation` pasa a RED, registrar el
      mensaje EXACTO, y revertir con `cp` desde un backup previo (**nunca**
      `git checkout --`: el árbol tiene trabajo sin commitear). Verificar el revert por hash.

## 5. Gates

- [x] 5.1 Dirigidos: `ChatPage`, `ChatPanel`, `ChatConversationPage`, `ConversationTitleClient`,
      `AppSidebar*`, `useConversationTurns`, `providers`, más los transversales SIEMPRE:
      `token-ledger`, `no-light-mode-tokens`, `no-hardcoded-colors`, `token-contrast`, `text-field`,
      `no-viewport-height-in-app-shell-pages`.
- [x] 5.2 Una vez al final: `npm run typecheck`, `npm run lint`, `npm run test:coverage`.

## 6. Corrección acotada — contrato de abandono (RELI-001, RELI-002)

> Dos hallazgos confirmados del review, con UNA causa raíz compartida: `handleConversationAdopted`
> actuaba sobre estado leído en el momento en que `/query` RESUELVE, sin verificar que el contexto
> que emitió la consulta siguiera vigente. Se corrige verificando al resolver. **No** se toca el
> orden prefetch→navegar, ni la guarda `isDetachedNewChat`, ni la guarda de fase de render del panel,
> ni se cambia `prefetchQuery` por `fetchQuery` — los cuatro quedaron revisados y aprobados.

- [x] 6.1 RED primero. `tests/unit/ChatPage.test.tsx`:
      `test_no_canonicalizing_navigation_after_the_page_unmounts_before_the_answer` (el CRITICAL),
      `test_no_canonicalizing_navigation_when_the_page_unmounts_during_the_prefetch` y
      `test_no_canonicalizing_navigation_when_the_project_changed_mid_query`.
      `tests/unit/ChatPanel.test.tsx`: `test_adoption_announces_the_project_the_mutation_was_issued_with`.
      `tests/unit/lib/api/useQueryKnowledge.test.ts`:
      `test_caller_on_success_receives_the_variables_the_mutation_was_issued_with` — el ancla contra
      la librería REAL de las dos mitades del mecanismo. **Resultado RED: 6 failed | 54 passed |
      2 skipped**, cada uno por la razón correcta.
- [x] 6.2 `app/(app)/chat/page.tsx`: `isMountedRef` con la forma estándar
      (`useRef(true)` + `useEffect` que setea `true` al montar y `false` en el cleanup, para que el
      montaje doble de StrictMode lo deje en `true`), chequeado a AMBOS lados del `await` del
      prefetch, más el bail por proyecto emisor distinto del `activeProjectId` vigente.
- [x] 6.3 `components/organisms/ChatPanel.tsx`: `onConversationAdopted` pasa a
      `(conversationId, projectId)`, donde el segundo argumento es `variables.project_id` de la
      mutación —**no** la prop `projectId` vigente. Ver 6.6: la prop no sirve.
- [x] 6.4 `lib/api/useQueryKnowledge.ts`: reenviar `variables` al `onSuccess` del caller. Cambio de
      tipo retrocompatible (los callers que ignoran el segundo argumento siguen compilando). Los
      mocks de `useQueryKnowledge` en los tests pasan a reenviar `variables` también, porque la
      librería real lo hace y un mock que lo omitiera dejaría pasar exactamente el defecto RELI-002.
- [x] 6.5 Spec: el contrato de abandono en el live y en la delta, más la firma de la prop corregida
      en los dos (era un MUST colgado: ambos declaraban la firma de un argumento).
- [x] 6.6 **Desvío declarado respecto de la forma pedida en el review.** El pedido decía pasar la
      prop `projectId` de `ChatPanel` porque "por definición es el proyecto con el que se emitió la
      mutación". No lo es: `useMutation` empuja las opciones de CADA render al observer
      (`useMutation.js:20-21`) y, mientras la mutación está pendiente, el observer las reenvía a la
      mutación en curso (`mutationObserver.js:34-35`), que después ejecuta
      `this.options.onSuccess` (`mutation.js:123`). El `onSuccess` que corre es el del ÚLTIMO render,
      así que después de un switch de proyecto la prop ya es el proyecto NUEVO y la comparación de la
      página habría sido una tautología (`nuevo !== nuevo` → falso → navega igual). Las `variables`
      sí son inmunes: `Mutation.execute(variables)` se llama una vez
      (`mutationObserver.js:61`) y pasa ese mismo objeto a `onSuccess`. Se conserva la FORMA pedida
      (el callback transporta el proyecto emisor y la página compara en vez de adivinar) y se corrige
      solo la fuente del valor.

- [x] 6.7 Mutación (última, contra el código que se shipea) — una por guarda, por separado.

## Fuera de alcance, declarado

- **No** se canonicaliza `/chat` sin parámetro. Cambiaría el comportamiento observable de
  `bare-chat-resumes-latest-conversation` como efecto colateral, y hay cuatro aserciones e2e
  (`analyst-flow.spec.ts:48,110,143,177`) que afirman `toHaveURL("/chat")`.
- **No** se toca `AppSidebar.tsx:140`. El `href="/chat?new=1"` fijo pasa a ser correcto en todos los
  casos una vez que el URL se canonicaliza; el defecto nunca fue el href.
- **No** se agrega un test nuevo a `ConversationTitleClient.test.tsx`. El gap que cierra este cambio
  queda cubierto por la composición de dos tests que ya existen (pathname → título, y respuesta →
  pathname); un tercero sería una copia del primero.
- Los dos `it.skip` preexistentes de `ChatPanel.test.tsx` quedan intactos: no los toca este cambio.
