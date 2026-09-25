# Ledger congelado — bitacora-nombres-y-scroll-del-chat

- Operación: `review/start(origin/dev..HEAD)` sobre 15 commits, 34 archivos fuera de `openspec/`.
- Tier: **Medio**. Una lente (`review-reliability`), una pasada, Opus 5.5, effort `high`.
- No es un receipt: los lineages de este repo nunca pasan de la génesis.

## Resultado

**0 BLOCKER, 0 CRITICAL.** Sin refuter ni transacción de corrección. Las 4 filas son `info`.

| id | severidad | ubicación | claim | evidencia |
|---|---|---|---|---|
| RELIABILITY-001 | WARNING | `apps/backend/tests/integration/test_drive_sync_event_log_listing.py:866-892` | El test de "gana el `last_seen_at` más reciente" siembra primero la fila esperada: el mutante sin `last_seen_at DESC` probablemente sobrevive | inferential |
| RELIABILITY-002 | WARNING | `apps/backend/tests/unit/test_drive_sync_event_emission.py:94-111,259-284` | Los fixtures dan al estado y a Drive el mismo nombre: salvo en 3 códigos, una sede que pierde `file` pasa todos los tests (p. ej. `lifted`) | deterministic |
| RELIABILITY-003 | WARNING | `apps/frontend/tests/unit/ChatPanel.test.tsx:1924-1944` | Las aserciones de scroll de `test_chat_panel_does_not_scroll_after_unmount` no pueden fallar: React no corre efectos de un componente desmontado; y `:1914` compara contra un `scrollHeight` que en jsdom es 0 | deterministic |
| RELIABILITY-004 | SUGGESTION | `apps/frontend/app/(app)/chat/[conversationId]/page.tsx:88,125`; `app/(app)/layout.tsx:57`; `tests/unit/no-app-shell-page-gutter.test.ts:26` | `/chat/[conversationId]` sin test de estructura; dos comentarios dicen todavía "el `<main>` es el único scroller" | inferential |

## Costo

| lente | min | tokens | tools |
|---|---|---|---|
| reliability | 7,2 | 199.688 | 81 |
