/**
 * chat/page.tsx — Chat route (F2) — single-column layout (Fase 8/WU-8).
 *
 * Client component: reads claims from authStore via useAuth hook,
 * manages activeCollectionId via collectionStore.
 *
 * Layout: a single column centered on the answer — `ChatPanel` renders directly, with
 * no two-pane wrapper. The old `ChatTwoPaneLayout` + `DocumentsSidebar` (left rail,
 * ~280px) is retired. What exists today (VER-007, RELI-002): full-project source
 * exploration at `/sources` (browsing only, no query-refinement controls of its own),
 * and the sources behind a given answer, reachable via `ChatPanel`'s `SourcesDrawer`
 * (design.md Decisión 3/4). `contextSourceUrls` — the state that fed the sidebar's "EN
 * CONTEXTO DE LA RESPUESTA" grouping — is retired with it; nothing downstream needs it
 * anymore.
 *
 * figma-conversation-chrome, slice a, unit 11 (conversation-route-intent-resolves-
 * panel-state): reads the `new` URL parameter. `?new=1` passes `conversationId={null}`
 * to `ChatPanel` — its existing detached-blank-composer state — instead of resolving
 * the latest conversation; bare `/chat` is unchanged (`undefined`, resume-latest, D2).
 *
 * PR6-C (areas-niveles-proyectos-mvp1): also reads `scope`/`area_id`. `HomeClient`'s
 * scope cards build `href="/chat?new=1&scope=general"` or
 * `href="/chat?new=1&scope=area&area_id=..."`, and until this change this page never
 * read either param — every query left this route as General regardless of which card
 * was clicked (the reported defect: an Area card was decorative). `resolveScopeFromUrl`
 * below validates the raw string against the only two scopes that exist
 * (`ConversationScope`, backend) rather than trusting it: an unrecognized or absent
 * `scope`, or `scope=area` with no `area_id`, both fall back to General — the same
 * conservative default `useQueryKnowledge` already documents for an undeclared scope.
 * A phantom `area_id` (one the caller cannot access) is NOT screened out here; it
 * reaches `/query` and comes back a 403, surfaced by `ChatPanel`'s existing generic
 * error toast (`error && !isPending && !is401(error)`) — this page does not swallow it.
 *
 * chat-url-canonicalization RETIRES that slice's decision D4 (the frozen URL). Once a
 * `?new=1` tab adopts its first server-assigned conversation, this page rewrites the
 * URL to `/chat/{id}`. D4's cost accounting was incomplete: it priced only "reloading
 * a `?new=1` tab shows a blank composer" and missed that the screen's primary control
 * dies. The sidebar's "Nueva consulta" is a FIXED `href="/chat?new=1"`, so a tab that
 * had answered was already on that URL — no prop change reached `ChatPanel`, its
 * render-phase guard compared `null !== null`, and the conversation stayed on screen.
 * Canonicalizing moves every case onto `/chat/{id}` -> `/chat?new=1`, a transition
 * across two page FILES that remounts the panel and always worked.
 *
 * This page owns ROUTING; `ChatPanel` owns conversation STATE and knows no route
 * shapes. Their seam is the panel's `onConversationAdopted` callback, handled below.
 *
 * Design §4 / Fase 8 (WU-8): single-column answer-first layout.
 *
 * A5 (las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada): this page used
 * to mount `ChatPanel` only inside `{activeCollectionId ? … : "Seleccioná un proyecto
 * para comenzar."}`. For a Member whose Level enables no folder, `GET /collections`
 * returns `[]` for ever, so `activeCollectionId` is `null` for ever and that message —
 * which names a control with NO options — was the whole screen. The gate is retired
 * WITHOUT REPLACEMENT, and no collection- or area-shaped precondition may take its
 * place: `general-query-scope` forbids the "Área de consulta" selector from offering
 * areas with no enabled folder, so gating by area closes the same screen on the same
 * person under a new name. The precondition of the chat routes is the SESSION — the
 * axis `AppSidebarClient.tsx` already applies to the person history
 * (`isPreconditionResolved={isAuthed}`); until now the sidebar LISTED a conversation
 * this page refused to open. Scope is these two chat routes only: `/sources` keeps its
 * own project prompt, because its content lives under `/collections/{collection_id}/sources`
 * — a route that is still nested and still gated by membership.
 *
 * Spec: selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat,
 *       las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada,
 *       chat-route-single-column-without-two-pane-layout,
 *       conversation-route-intent-resolves-panel-state,
 *       new-chat-url-is-canonicalized-after-first-answer, single-query-client-for-app
 * MUST NOT import lib/api/client or lib/auth/oidc directly (architectural boundary) —
 * the turns prefetch below goes through `lib/api/useConversationTurns`' own exported
 * query options, never through `apiClient`.
 */

"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { collectionStore, useActiveCollectionId } from "@/stores/collectionStore";
import { ChatPanel, type ChatScopeControlState } from "@/components/organisms/ChatPanel";
import { ChatScopeBar } from "@/components/organisms/ChatScopeBar";
import { useAuth } from "@/lib/auth/useAuth";
import {
  isScopeSelectorDisabled,
  resolveScopeSelection,
  type ChatScope,
} from "@/lib/chat/scopeSelection";
import { useCollections } from "@/lib/api/useCollections";
import { conversationTurnsQueryOptions } from "@/lib/api/useConversationTurns";
import { useAssignConversationToProject } from "@/lib/api/useAssignConversationToProject";
import { toastStore } from "@/stores/toastStore";
import { useCallback, useEffect, useRef } from "react";

// ---------------------------------------------------------------------------
// Scope resolution (PR6-C) — see the header docblock.
// ---------------------------------------------------------------------------

interface ResolvedScope {
  scopeKind: "area" | "general";
  areaId: string | null;
}

/**
 * resolveScopeFromUrl — validates the raw `scope`/`area_id` URL params against
 * the only two `ConversationScope` classes the backend knows (`area`,
 * `general`), rather than trusting a URL string. Any other shape — an absent
 * `scope`, an unrecognized value, or `scope=area` with no `area_id` — falls
 * back to General, matching `useQueryKnowledge`'s own documented default for
 * an undeclared scope.
 */
function resolveScopeFromUrl(searchParams: URLSearchParams): ResolvedScope {
  if (searchParams.get("scope") === "area") {
    const areaId = searchParams.get("area_id");
    if (areaId) {
      return { scopeKind: "area", areaId };
    }
  }
  return { scopeKind: "general", areaId: null };
}

/**
 * resolveAttachProjectIdFromUrl — nueva-consulta-en-proyecto-personal
 * (chat-query §attach-project-id-se-captura-al-emitir-la-consulta-no-al-
 * resolverla). `attach_project_id` is set by the personal-project detail
 * screen's "Nueva consulta para este proyecto" bar; its absence (bare `/chat`,
 * a home-card `?new=1`, or `?new=1` with no project) is the ordinary path and
 * resolves to `null` — same "absent means no declared value" shape as
 * `resolveScopeFromUrl` above.
 */
function resolveAttachProjectIdFromUrl(searchParams: URLSearchParams): string | null {
  return searchParams.get("attach_project_id");
}

// Single-query-client-for-app: the app uses one TanStack Query cache, mounted in
// app/providers.tsx at the (app) root. This page used to mount its own second,
// nested cache instance (its `mutations: { retry: false }` default now lives on the
// root instance); a second cache meant a `["conversations"]` invalidation fired from
// ChatPanel could never reach the sidebar, which hangs off the root instance.
export default function ChatPage() {
  return <ChatPageContent />;
}

function ChatPageContent() {
  const activeCollectionId = useActiveCollectionId();
  const { data: collections } = useCollections();
  const searchParams = useSearchParams();
  const router = useRouter();
  // The ROOT client mounted by app/providers.tsx (single-query-client-for-app). Read,
  // never constructed: a second instance here is the defect that once stopped a
  // ["conversations"] invalidation from ever reaching the sidebar.
  const queryClient = useQueryClient();
  const isDetachedNewChat = searchParams.get("new") === "1";
  // PR6-C: the scope a home card preselected, or General when none was declared
  // (bare `/chat`, or an unrecognized/incomplete `scope` param). See the header
  // docblock and `resolveScopeFromUrl` above.
  const { scopeKind, areaId } = resolveScopeFromUrl(searchParams);
  // nueva-consulta-en-proyecto-personal: the project the "Nueva consulta para
  // este proyecto" bar wants the resulting conversation grouped into, or
  // `null` on every other path (see the resolver's own doc above).
  const attachProjectId = resolveAttachProjectIdFromUrl(searchParams);
  const { mutate: assignConversationToProject } = useAssignConversationToProject();
  // rebrand-tekiio-ui B7: the "Área de consulta" options — `claims.area_access`, in the
  // home cards' order, and nothing else (never `GET /areas`, Admin-gated).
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

  // Auto-select the first collection when nothing is selected yet
  useEffect(() => {
    if (!activeCollectionId && collectionIds.length > 0) {
      collectionStore.getState().setActiveCollectionId(collectionIds[0]);
    }
  }, [activeCollectionId, collectionIds]);

  function handleCollectionSelect(id: string) {
    collectionStore.getState().setActiveCollectionId(id);
  }

  /**
   * "Área de consulta" changed (chat-query §selector-area-de-consulta-en-una-consulta-
   * nueva / -en-una-conversacion-existente). A blank `?new=1` chat rewrites its own URL
   * (`replace`: the URL stays the single source of the preselected scope, keeping `new=1`
   * and `attach_project_id`); a chat holding a conversation opens a NEW one (`push`) and
   * never re-scopes the conversation on screen. The rule is `resolveScopeSelection`'s.
   *
   * Nothing here can race a resolving `/query`: the selector is disabled while one is in
   * flight and on a `?new=1` tab that already adopted its conversation
   * (`isScopeSelectorDisabled`), so no navigation from this handler can be overtaken by
   * `handleConversationAdopted`'s canonicalizing replace, and no state of a previous
   * conversation is written to — this handler only navigates.
   */
  function handleScopeSelect(state: ChatScopeControlState, next: ChatScope) {
    const navigation = resolveScopeSelection(
      state.scope,
      next,
      { isDetachedNewChat, hasConversation: state.hasConversation },
      searchParams
    );
    if (navigation.kind === "replace") router.replace(navigation.href);
    else if (navigation.kind === "push") router.push(navigation.href);
  }

  // Is this page still on screen? Read by `handleConversationAdopted` below, which
  // runs when the `/query` mutation RESOLVES — an event that carries no proof the
  // page that issued the query is still mounted. The standard mount/unmount shape
  // (set true on mount, false on cleanup) rather than a bare `useRef(true)`: React
  // StrictMode mounts, unmounts and remounts, and a cleanup-only version would leave
  // the ref permanently `false` after that first simulated unmount.
  const isMountedRef = useRef(true);
  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  /**
   * Canonicalize `/chat?new=1` to `/chat/{id}` once the panel adopts its first
   * server-assigned conversation (new-chat-url-is-canonicalized-after-first-answer).
   *
   * SCOPE, deliberately narrow: ONLY the `?new=1` tab. Bare `/chat` is the
   * resume-latest intent (`bare-chat-resumes-latest-conversation`) and MUST keep its
   * URL — canonicalizing it would change a different ratified requirement's
   * observable behavior as a side effect, and its "Nueva consulta" already works
   * (`/chat` -> `/chat?new=1` is a same-page-file parameter change, the prop goes
   * `undefined` -> `null`, and the panel's render-phase guard fires). The explicit
   * no-op below is load-bearing, not defensive: on a project with no conversations
   * bare `/chat` ALSO adopts its first id from the mutation response, so the panel's
   * own "is this a new attachment" guard would let it through.
   *
   * PREFETCH BEFORE NAVIGATING. `/chat?new=1` and `/chat/{id}` are two different page
   * files, so `router.replace` UNMOUNTS this panel and remounts the one on the detail
   * route. That remount calls `useConversationTurns`; against a cold cache
   * `turnsQuery.isLoading` is true, which drives `isHistoryLoading` and would replace
   * the answer the user is reading with a loading state. That visible flash is
   * exactly the cost the retired D4 refused to pay, so the cache is warmed first and
   * the navigation waits for it.
   *
   * Prefetch, NOT `setQueryData` from the mutation response: seeding is impossible to
   * do faithfully. `ConversationTurn` requires `turn_index`/`created_at` and
   * `ConversationDetail` requires `title`/`updated_at` (`types/api.ts:126-144`), and
   * `QueryResponse` carries none of the four. Fabricating them would push an invented
   * title into the same cache the sidebar reads, while the server derives titles with
   * its own truncation rules. Prefetching keeps the server authoritative.
   *
   * A failed prefetch still navigates: the alternative is stranding the user on a URL
   * whose primary control is dead, which is the reported bug. Degrading to the
   * ordinary fetch costs a brief loading state. (TanStack's `prefetchQuery` is
   * `fetchQuery().then(noop).catch(noop)` and does not reject today; the `catch` keeps
   * the guarantee true for a future swap to `fetchQuery`, and stops an unhandled
   * rejection escaping this floating promise either way.)
   *
   * ABANDONMENT. This runs when the mutation RESOLVES, which proves nothing about the
   * context that issued it still being current — and `/query` runs an LLM pipeline, so
   * the window is seconds wide. The hook-level `onSuccess` TanStack forwards here is
   * awaited inside `Mutation.execute` with NO observer or listener check
   * (`mutation.js:123`), unlike the per-call flavour passed to `mutate(vars, {...})`,
   * which is gated on `hasListeners()` (`mutationObserver.js:77`). So it fires after
   * this page unmounts. Before canonicalization that abandoned resolution was a
   * harmless no-op `setState`; a `router.replace` instead YANKS the user back from
   * wherever they navigated to. Hence two guards, and the mounted one is checked on
   * BOTH sides of the `await` because the `await` is itself a suspension point the
   * user can leave during:
   *
   *   - still mounted (`isMountedRef`), and
   *   - IF a project is selected at all, the one that issued the query is still the
   *     active one. `ChatPanel` is re-rendered, not remounted, when only `collectionId`
   *     changes, so a query issued before a `CollectionSelector` switch resolves after
   *     it, and dragging the URL onto a conversation the user issued under another
   *     context is the same yank the mounted check prevents.
   *
   *     (Correction A5: this bullet used to justify itself by claiming the page would
   *     otherwise prefetch `['conversation', <new project>, <old project's
   *     conversation>]`. That key DOES NOT EXIST — A3 made it
   *     `['conversation', conversationId]`, with no collection axis, so the described
   *     cross-project lookup is unconstructible. The check is kept; the false reason
   *     is retired, because a false reason argues for putting the project back into
   *     the cache key.)
   *
   *     "No project selected" is NOT a changed context, and MUST NOT block
   *     canonicalization: the empty-set titleholder's `GET /collections` returns `[]`
   *     for ever, so a guard reading "there is a project AND it matches" strands
   *     exactly that user on `?new=1` for ever.
   *
   * BAILING LOSES NOTHING the user needs, so do not "restore" the navigation thinking
   * something was dropped: the new conversation still reaches the sidebar through
   * `useQueryKnowledge`'s own `["conversations"]` prefix invalidation, which is
   * independent of this navigation. All that is skipped is a URL rewrite for a screen
   * nobody is looking at any more.
   */
  const handleConversationAdopted = useCallback(
    (
      conversationId: string,
      issuingCollectionId: string | null,
      issuingAttachProjectId: string | null
    ) => {
      if (!isDetachedNewChat) return;
      if (!isMountedRef.current) return;
      // nueva-consulta-en-proyecto-personal (chat-query §attach-project-id-se-
      // captura-al-emitir-la-consulta-no-al-resolverla). `issuingAttachProjectId`
      // is the value the mutation was ISSUED with (ChatPanel's `variables`), never
      // re-read from `searchParams` here — by the time this fires, `searchParams`
      // may already name a DIFFERENT project (a second bar activated while this
      // question was in flight). Independent of the collection-match check below:
      // a personal project groups across collections/areas, so it has no
      // collection axis to compare against. The mounted check above is what makes
      // this silent-skip-on-unmount, matching the guard's own documented
      // degradation.
      if (issuingAttachProjectId) {
        // RELI correction (nueva-consulta-en-proyecto-personal): this mutation had
        // NO per-call callbacks, so a failed grouping PUT (project deleted in another
        // tab, network error, 500) left the conversation ungrouped with ZERO visible
        // indication -- no toast, no inline error, no retry. The hook's own docblock
        // (`useAssignConversationToProject.ts`) says a 404 is RELAYED because "the
        // caller must say so"; nothing here did.
        //
        // Per-call, not hook-level: this page fires this mutation AT MOST ONCE per
        // mounted instance -- `onConversationAdopted` above only announces the FIRST
        // adoption (see `ChatPanel`'s `isNewAttachment` guard, gated on
        // `data.conversation_id !== activeConversationId`), and this page never
        // re-issues the PUT for later turns of the same conversation. So there is no
        // second `mutate()` call in flight on this path to drop this one's per-call
        // callback -- the dropped-callback trap `ConversationProjectPickerFlow.tsx`
        // documents does not apply here.
        //
        // Error-only, unlike the picker's success+error pair: there the toast
        // confirms an EXPLICIT user action (picking a project from a menu). Here the
        // grouping is a side effect of asking a question -- a success toast on every
        // answer would be noise nobody asked for, while silence on failure is the
        // actual defect this correction closes.
        assignConversationToProject(
          { projectId: issuingAttachProjectId, conversationId },
          {
            onError: () => {
              toastStore
                .getState()
                .show("No se pudo agregar la conversación al proyecto.");
            },
          }
        );
      }
      // The panel reports the project the mutation was ISSUED with (its `variables`),
      // not its current prop — comparing here is therefore a real check, not a
      // tautology.
      //
      // A5: the issuing-context check does NOT apply when NO project is selected, and
      // "no project" was deliberately removed from the bail condition above (it used
      // to read `if (!isDetachedNewChat || !activeProjectId) return`). Having no
      // project is not an abandoned context — there is nothing that could have
      // changed. Written as "there IS a project and it matches", the empty-set
      // titleholder ends up on a `?new=1` tab that answers and NEVER canonicalizes:
      // the exact stale URL with a dead primary control that this requirement exists
      // to close, inflicted on the only user the mount gate was removed for.
      if (activeCollectionId !== null && issuingCollectionId !== activeCollectionId) return;
      void (async () => {
        try {
          await queryClient.prefetchQuery(
            conversationTurnsQueryOptions(conversationId)
          );
        } catch {
          // Fall through to the navigation — see the note above.
        }
        // Re-checked: the `await` above is a suspension point, so "mounted when the
        // answer landed" does not imply "mounted when the prefetch settles".
        if (!isMountedRef.current) return;
        router.replace(`/chat/${conversationId}`);
      })();
    },
    [isDetachedNewChat, activeCollectionId, queryClient, router, assignConversationToProject]
  );

  // Bounded to the shell's `<main>` (`h-full`), never to the viewport. `main` is
  // `flex-1 overflow-y-auto` inside a `h-screen` column, so its height is
  // `100vh - 70px`; the `min-h-screen` this replaced made the page taller than its
  // own parent. Guarded by `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.
  //
  // ONE scroller (frontend-app-shell §el-chat-tiene-un-solo-scroller): it is
  // ChatPanel's transcript. The wrapper below only BOUNDS the panel (`flex-1
  // min-h-0`, no `overflow-y-auto`: a scrolling wrapper put the composer inside
  // the scroll and let the composer's `sr-only` label stretch the document), and
  // the root is `overflow-hidden` so no in-flow content of this page can make `main`
  // scroll (an absolutely positioned one is contained by the transcript's `relative`).
  // Verified in a real browser by `tests/e2e/chat-single-scroller.spec.ts`.
  return (
    <div className="flex h-full min-h-0 flex-col gap-4 overflow-hidden py-4 md:py-6">
      {/* Single column: ChatPanel directly, no two-pane wrapper (Fase 8/WU-8).
          UNCONDITIONAL (A5, las-rutas-de-chat-no-se-gatean-con-una-coleccion-
          seleccionada): the precondition of the chat routes is the SESSION, the same
          axis the sidebar already applies one screen over. See the header docblock. */}
      <div className="flex-1 min-h-0">
        <ChatPanel
          collectionId={activeCollectionId}
          conversationId={isDetachedNewChat ? null : undefined}
          onConversationAdopted={handleConversationAdopted}
          scopeKind={scopeKind}
          areaId={areaId}
          attachProjectId={attachProjectId}
          // rebrand-tekiio-ui B7: the top row ("Área de consulta" + "Colección") replaces
          // the old "Chat" header row, fed by the panel's effective scope.
          renderScopeControl={(state) => (
            <ChatScopeBar
              areas={scopeAreas}
              scope={state.scope}
              scopeTone={state.hasConversation ? "muted" : "default"}
              scopeDisabled={isScopeSelectorDisabled({ ...state, isDetachedNewChat })}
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
