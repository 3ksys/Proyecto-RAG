# Tasks — hide-chat-collection-selector

Carril **Chico** (sin migración, sin capability nueva, sin auth/RLS): spec delta + tasks inline +
apply en una pasada + 1 lente. Decisión del usuario, 2026-10-01: retirar el selector "Colección" del
chat (no filtra: `collection_id` nunca sale del cliente) y, opción (b), también el rótulo
"Proyecto: {nombre}" de `/project-assistant` (nombraba esa misma colección en una pantalla mock).

## Gate previo (paso 0)

- [x] 0.1 Consumidores de `activeCollectionId` alcanzables desde chat y sidebar. Único consumidor
  visible fuera del chat: `ProjectTitleClient` en `/project-assistant` → el usuario eligió (b).
  No bloquean: `roleLabel` lo ignora; `CreateSourceModal`/`CreateSourceForm` no tienen montaje de
  producción (fuera de alcance, sin tocar); historial y sidebar usan `GET /conversations`;
  `/sources` no importa `collectionStore`.

## Specs

- [x] 1.1 `specs/chat-query`: REMOVED `selector-de-coleccion-…`; ADDED
  `el-chat-no-ofrece-ningun-control-de-coleccion`; MODIFIED `new-chat-url-is-canonicalized-…`
  (bullet "Proyecto cambiado") y `e2e-flujo-chat-completo-analyst`.
- [x] 1.2 `specs/frontend-app-shell`: ADDED `la-barra-superior-del-asistente-de-proyecto-no-nombra-una-coleccion`;
  MODIFIED `el-chat-tiene-un-solo-scroller` (el encabezado ya no es "selector de colección").
- [x] 1.3 `specs/drive-sync-event-log`, `specs/frontend-design-system`, `specs/frontend-e2e`: MODIFIED
  los tres requirements que nombraban `CollectionSelector` o el selector del chat.

## Código (Strict TDD)

- [x] 2.1 RED: `test_chat_renders_no_collection_selector`,
  `test_chat_pages_never_write_the_active_collection` (`ChatPage.test.tsx`),
  `test_project_assistant_top_bar_renders_no_collection_label` (`AppTopBarClient.test.tsx`) —
  los tres fallaron por aserción.
- [x] 2.2 GREEN: `ChatScopeBar` sólo con "Área de consulta"; las dos páginas de chat sin
  `useCollections`, sin autoselección y sin `handleCollectionSelect` (siguen LEYENDO
  `activeCollectionId` para la guarda de canonicalización); `AppTopBarClient` sin
  `ProjectTitleClient`.
- [x] 2.3 Borrados sin consumidor: `CollectionSelector.tsx` + test, `ProjectTitleClient.tsx` + test.
- [x] 2.4 Tests ajustados: borrados `test_chat_collection_and_area_selectors_coexist_independently`,
  `test_chat_pages_populate_the_selector_from_the_projects_endpoint` y los dos tests B.8 de
  `AppTopBarClient`; `SHARED_SELECTOR_PAGES` (bitácora) de 5 a 2; pasos de combobox retirados de 4
  specs e2e; comentarios rancios actualizados.
- [x] 2.5 Mutación sobre las tres aserciones nuevas (backup `cp` + sha256 antes/después).

## Gates (de este apply)

- [x] 3.1 Set dirigido + guards transversales, `npm run typecheck`, `npm run lint`.
- [x] 3.2 Suite completa (una vez, en la fase de gates — no en apply). Corrida en verify:
  193/193 archivos verdes + `ConfidenceBadge.test.tsx` que no arrancó por timeout de worker
  (archivo no tocado; re-corrido aislado 13/13). Ver `verify-report.md` W1.
- [x] 3.3 `check-spec-citations` queda rojo con 8 citas a tests borrados hasta que el archivado
  aplique el bloque REMOVED de `chat-query`: archivar antes de push. Resuelto en el archivado:
  1618 citas tipadas, 44 no resueltas (= baseline), 0 nuevas.
- [ ] 3.4 (DIFERIDO, no completado; pendiente de correr con el stack arriba) E2E no corrido (requiere stack): los pasos de combobox retirados eran la causa del
  timeout registrado en `chat-query §e2e-regression-gate-against-pre-change-control`.

## Follow-ups (del lente `review-reliability`, ver `reviews/ledger.md`)

- [ ] RELIABILITY-001 (WARNING): el MUST "las dos rutas de chat MUST NOT llamar `GET /collections`"
  no tiene un verificador capaz de fallar: `useCollections` es un mock plano en
  `tests/unit/ChatPage.test.tsx:113-115` y `tests/unit/ChatConversationPage.test.tsx:61-62`.
  Convertirlo en `vi.fn()`, afirmar que nunca se llama, y mutar reintroduciendo la llamada.
- [ ] RELIABILITY-002 (SUGGESTION): comentarios rancios que describen al `CollectionSelector` borrado
  como escritor vivo: `stores/collectionStore.ts:4-5`, `components/organisms/ChatPanel.tsx:263`,
  `types/api.ts:1220`, `tests/unit/app/sources-page.test.tsx:8,16`,
  `tests/unit/components/SourcesFilterBar.test.tsx:6`.
