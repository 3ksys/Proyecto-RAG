/**
 * chat/page.tsx — Chat route (F2) — single-column layout (Fase 8/WU-8).
 *
 * Client component: reads claims from authStore via useAuth hook, and READS (never
 * writes) activeCollectionId from collectionStore — see `handleConversationAdopted`.
 *
 * hide-chat-collection-selector: the page no longer renders a "Colección" control, no
 * longer calls `GET /collections`, and no longer auto-selects the first collection.
 * `collection_id` never leaves the client, so the control looked like it narrowed
 * retrieval and did not; the auto-select only fed that control, and its one remaining
 * effect was harmful (a question issued while the selection was still `null` resolved
 * after the auto-select wrote an id, so the issuing-context check bailed and the
 * `?new=1` tab never canonicalized). Spec: chat-query
 * §el-chat-no-ofrece-ningun-control-de-coleccion.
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
 * consulta-multi-area-coleccion (design.md D13/D14): the URL carries only the ENTRY of a
 * new query (`scope`/`area_id`, P9); the selection the person builds from it — several
 * areas, loose folders — lives in `chatQueryDraftStore`, in memory. This page starts a
 * draft from the URL entry when it mounts or when that entry changes (reload, bookmark,
 * back/forward restore only the entry), and every new-query CONTROL starts one on click
 * (a `<Link>` to the URL already on screen changes no route). `ChatPanel` is keyed by
 * the draft id: a new intent remounts it, and a late first-turn answer is dropped by
 * comparing its `issuing_draft_id` with the CURRENT draft (panel and
 * `handleConversationAdopted`, on both sides of the prefetch `await`).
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
 * Spec: el-chat-no-ofrece-ningun-control-de-coleccion,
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
import { useActiveCollectionId } from "@/stores/collectionStore";
import { ChatPanel } from "@/components/organisms/ChatPanel";
import { ChatScopeBar } from "@/components/organisms/ChatScopeBar";
import { useAuth } from "@/lib/auth/useAuth";
import { isScopeSelectorDisabled, type ChatScope } from "@/lib/chat/scopeSelection";
import { chatQueryDraftStore, useChatQueryDraft } from "@/stores/chatQueryDraftStore";
import { conversationTurnsQueryOptions } from "@/lib/api/useConversationTurns";
import { useAssignConversationToProject } from "@/lib/api/useAssignConversationToProject";
import { toastStore } from "@/stores/toastStore";
import { useCallback, useEffect, useRef } from "react";

// ---------------------------------------------------------------------------
// Scope resolution (PR6-C) — see the header docblock.
// ---------------------------------------------------------------------------

/**
 * resolveScopeFromUrl — validates the raw `scope`/`area_id` URL params against
 * the only two `ConversationScope` classes the backend knows (`area`,
 * `general`), rather than trusting a URL string. Any other shape — an absent
 * `scope`, an unrecognized value, or `scope=area` with no `area_id` — falls
 * back to General, matching `useQueryKnowledge`'s own documented default for
 * an undeclared scope.
 */
function resolveScopeFromUrl(searchParams: URLSearchParams): ChatScope {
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

/** D14: `null` (no draft declared) is not a changed intent. */
function isIssuingDraftCurrent(issuingDraftId: string | null): boolean {
  return issuingDraftId === null || issuingDraftId === chatQueryDraftStore.getState().draftId;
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
  // consulta-multi-area-coleccion D13: the draft of the new query. Its id keys the
  // panel; its selection is what the first question carries.
  const draftId = useChatQueryDraft((state) => state.draftId);
  const draftSelection = useChatQueryDraft((state) => state.selection);
  // Mount, or a URL entry that changed under this page (reload, bookmark,
  // back/forward, or a same-file navigation such as `/chat` -> `/chat?new=1`): a new
  // draft from the URL entry, so anything added before is dropped (P9, declared). An
  // intent that already started the same draft on click costs one extra remount of an
  // empty panel, nothing else.
  useEffect(() => {
    chatQueryDraftStore
      .getState()
      .startNewQuery(
        scopeKind === "area" && areaId ? { scopeKind: "area", areaId } : { scopeKind: "general", areaId: null }
      );
  }, [isDetachedNewChat, scopeKind, areaId]);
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
    sensitivities: area.sensitivities,
  }));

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
   *     changes, so a query issued before a collection switch resolves after it, and
   *     dragging the URL onto a conversation the user issued under another context is
   *     the same yank the mounted check prevents.
   *
   *     (hide-chat-collection-selector: NO production path changes the active
   *     collection any more — the dropdown and the auto-select are gone and
   *     `collectionStore.clear()` has no caller — so this check cannot fire today. It
   *     is KEPT, not deleted, because it is a ratified MUST and is free while inert;
   *     the later area + multi-collection design decides its fate.)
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
      issuingAttachProjectId: string | null,
      issuingDraftId: string | null
    ) => {
      if (!isDetachedNewChat) return;
      if (!isMountedRef.current) return;
      // D14: the draft that issued the first turn must still be the CURRENT one —
      // read from the store now, never from a closure. "Nueva consulta" or a home
      // card in between means the person is on another intent: no grouping, no
      // navigation. Re-checked after the prefetch `await` below.
      if (!isIssuingDraftCurrent(issuingDraftId)) return;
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
        if (!isIssuingDraftCurrent(issuingDraftId)) return;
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
          // D13: one panel per new-query INTENT. A new draft (a "Nueva consulta" or a
          // home card, even onto this same URL) remounts it, so a late answer of the
          // previous intent lands in an instance that is gone.
          key={draftId}
          collectionId={activeCollectionId}
          conversationId={isDetachedNewChat ? null : undefined}
          onConversationAdopted={handleConversationAdopted}
          selection={draftSelection}
          draftId={draftId}
          attachProjectId={attachProjectId}
          // rebrand-tekiio-ui B7: the top row ("Área de consulta") replaces the old
          // "Chat" header row, fed by the panel's scope state. Editing it only edits
          // the draft: the URL keeps the entry area (P9).
          renderScopeControl={(state) => (
            <ChatScopeBar
              areas={scopeAreas}
              value={state.selection}
              readOnly={state.readOnly}
              entryNames={state.entryNames}
              unavailableAreaIds={state.unavailableAreaIds}
              disabled={isScopeSelectorDisabled(state)}
              onChange={(next) => chatQueryDraftStore.getState().setSelection(next)}
            />
          )}
        />
      </div>
    </div>
  );
}
