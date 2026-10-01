/**
 * chat/[conversationId]/page.tsx — Conversation detail route.
 *
 * figma-conversation-chrome, slice a, unit 11 (conversation-route-intent-resolves-
 * panel-state, chat-route-single-column-without-two-pane-layout). `/chat/{id}` always
 * renders THAT conversation's transcript — never the most-recently-updated one
 * (`bare-chat-resumes-latest-conversation`, unmodified, belongs to bare `/chat` only).
 *
 * Client component: mirrors `chat/page.tsx`'s auth/project-selector shell verbatim
 * (same claims -> activeCollectionId resolution, same single-QueryClient-for-app note
 * below) so the two routes present identically — they differ ONLY in how each
 * resolves `ChatPanel.conversationId`: this one from the dynamic route segment, that
 * one from resume-latest or `?new=1`. Kept self-contained rather than factored into a
 * shared component so this unit's own rollback plan holds exactly (delete this file,
 * revert the one diff in `chat/page.tsx` — no orphaned shared module left behind).
 *
 * Single-column layout: no `ChatTwoPaneLayout`, no `DocumentsSidebar` — the same
 * invariant `chat/page.tsx` already honours (chat-route-single-column-without-two-
 * pane-layout, MODIFIED in this slice to name this route too).
 *
 * A5: mounts `ChatPanel` whether or not an `activeCollectionId` exists — see
 * `chat/page.tsx`'s header for the full argument, which this route mirrors verbatim
 * along with the rest of the shell.
 *
 * Spec: conversation-route-intent-resolves-panel-state,
 *       chat-route-single-column-without-two-pane-layout,
 *       las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada
 * MUST NOT import lib/api/client or lib/auth/oidc directly (architectural boundary,
 * mirrors chat/page.tsx's own header note).
 */

"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { collectionStore, useActiveCollectionId } from "@/stores/collectionStore";
import { ChatPanel, type ChatScopeControlState } from "@/components/organisms/ChatPanel";
import { ChatScopeBar } from "@/components/organisms/ChatScopeBar";
import { useCollections } from "@/lib/api/useCollections";
import { useAuth } from "@/lib/auth/useAuth";
import {
  isScopeSelectorDisabled,
  resolveScopeSelection,
  type ChatScope,
} from "@/lib/chat/scopeSelection";
import { useEffect } from "react";

interface ChatConversationPageProps {
  params: {
    conversationId: string;
  };
}

// Single-query-client-for-app: same note as chat/page.tsx — this route renders under
// the same app/providers.tsx root QueryClient, never a nested one of its own.
export default function ChatConversationPage({ params }: ChatConversationPageProps) {
  return <ChatConversationPageContent conversationId={params.conversationId} />;
}

function ChatConversationPageContent({ conversationId }: { conversationId: string }) {
  const activeCollectionId = useActiveCollectionId();
  const { data: collections } = useCollections();
  const router = useRouter();
  const searchParams = useSearchParams();
  // rebrand-tekiio-ui B7 — same options as chat/page.tsx: `claims.area_access` only.
  const { claims } = useAuth();
  const scopeAreas = (claims?.area_access ?? []).map((area) => ({
    areaId: area.area_id,
    areaName: area.area_name,
  }));

  // PR2b: los ids salen de `GET /collections` —el conjunto RESUELTO en
  // Postgres— y no de `claims.project_ids`, que se retiro con
  // `role_grants`. Es la misma fuente de la que ya salian los NOMBRES en
  // este mismo componente, asi que desaparece la posibilidad de que la
  // lista de ids y la de nombres discrepen.
  const collectionIds = (collections ?? []).map((collection) => collection.id);

  const collectionNames: Record<string, string> = {};
  for (const c of collections ?? []) {
    collectionNames[c.id] = c.name;
  }

  // Auto-select the first collection when nothing is selected yet (mirrors chat/page.tsx)
  useEffect(() => {
    if (!activeCollectionId && collectionIds.length > 0) {
      collectionStore.getState().setActiveCollectionId(collectionIds[0]);
    }
  }, [activeCollectionId, collectionIds]);

  function handleCollectionSelect(id: string) {
    collectionStore.getState().setActiveCollectionId(id);
  }

  // "Área de consulta" on an EXISTING conversation: a different area opens a new chat
  // (`push` to the home cards' URL contract) and never re-scopes this one; the same area
  // navigates nowhere. Rule and rationale: `lib/chat/scopeSelection.ts`.
  function handleScopeSelect(state: ChatScopeControlState, next: ChatScope) {
    const navigation = resolveScopeSelection(
      state.scope,
      next,
      { isDetachedNewChat: false, hasConversation: state.hasConversation },
      searchParams
    );
    if (navigation.kind === "replace") router.replace(navigation.href);
    else if (navigation.kind === "push") router.push(navigation.href);
  }

  // Bounded to the shell's `<main>` (`h-full`), never to the viewport — same fix and
  // same reason as `chat/page.tsx` (which this route mirrors verbatim): `min-h-screen`
  // made the page taller than the `100vh - 70px` box it lives in. Guarded by
  // `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.
  //
  // ONE scroller, ChatPanel's transcript — same layout and same reason as
  // `chat/page.tsx`: the wrapper bounds (`flex-1 min-h-0`) and does not scroll, and
  // the root is `overflow-hidden`.
  return (
    <div className="flex h-full min-h-0 flex-col gap-4 overflow-hidden py-4 md:py-6">
      {/* Single column: ChatPanel directly, no two-pane wrapper — pinned to the
          route's own conversationId, never resume-latest.

          UNCONDITIONAL (A5, las-rutas-de-chat-no-se-gatean-con-una-coleccion-
          seleccionada). This route was the worse half of the defect: the sidebar
          LISTS the conversation (its precondition is the SESSION) and this page
          answered "Seleccioná un proyecto para comenzar." — one screen contradicting
          itself, with an instruction the empty-set titleholder cannot carry out. */}
      <div className="flex-1 min-h-0">
        <ChatPanel
          collectionId={activeCollectionId}
          conversationId={conversationId}
          renderScopeControl={(state) => (
            <ChatScopeBar
              areas={scopeAreas}
              scope={state.scope}
              scopeTone="muted"
              scopeDisabled={isScopeSelectorDisabled({ ...state, isDetachedNewChat: false })}
              onScopeSelect={(next) => handleScopeSelect(state, next)}
              collectionIds={collectionIds}
              activeCollectionId={activeCollectionId}
              collectionNames={collectionNames}
              onCollectionSelect={handleCollectionSelect}
            />
          )}
        />
      </div>
    </div>
  );
}
