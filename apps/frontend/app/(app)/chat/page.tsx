/**
 * chat/page.tsx — Chat route (F2) — single-column layout (Fase 8/WU-8).
 *
 * Client component: reads claims from authStore via useAuth hook,
 * manages activeProjectId via projectStore.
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
 * Spec: project-selector-populado-desde-claims, chat-route-single-column-without-two-pane-layout,
 *       conversation-route-intent-resolves-panel-state,
 *       new-chat-url-is-canonicalized-after-first-answer, single-query-client-for-app
 * MUST NOT import lib/api/client or lib/auth/oidc directly (architectural boundary) —
 * the turns prefetch below goes through `lib/api/useConversationTurns`' own exported
 * query options, never through `apiClient`.
 */

"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { projectStore, useActiveProjectId } from "@/stores/projectStore";
import { ProjectSelector } from "@/components/molecules/ProjectSelector";
import { ChatPanel } from "@/components/organisms/ChatPanel";
import { useProjects } from "@/lib/api/useProjects";
import { conversationTurnsQueryOptions } from "@/lib/api/useConversationTurns";
import { useCallback, useEffect, useRef } from "react";

// Single-query-client-for-app: the app uses one TanStack Query cache, mounted in
// app/providers.tsx at the (app) root. This page used to mount its own second,
// nested cache instance (its `mutations: { retry: false }` default now lives on the
// root instance); a second cache meant a `["conversations"]` invalidation fired from
// ChatPanel could never reach the sidebar, which hangs off the root instance.
export default function ChatPage() {
  return <ChatPageContent />;
}

function ChatPageContent() {
  const activeProjectId = useActiveProjectId();
  const { data: projects } = useProjects();
  const searchParams = useSearchParams();
  const router = useRouter();
  // The ROOT client mounted by app/providers.tsx (single-query-client-for-app). Read,
  // never constructed: a second instance here is the defect that once stopped a
  // ["conversations"] invalidation from ever reaching the sidebar.
  const queryClient = useQueryClient();
  const isDetachedNewChat = searchParams.get("new") === "1";

  // PR2b: los ids salen de `GET /projects` —el conjunto RESUELTO en
  // Postgres— y no de `claims.project_ids`, que se retiro con
  // `role_grants`. Es la misma fuente de la que ya salian los NOMBRES en
  // este mismo componente, asi que desaparece la posibilidad de que la
  // lista de ids y la de nombres discrepen.
  const projectIds = (projects ?? []).map((project) => project.id);

  const projectNames: Record<string, string> = {};
  for (const p of projects ?? []) {
    projectNames[p.id] = p.name;
  }

  // Auto-select the first project when nothing is selected yet
  useEffect(() => {
    if (!activeProjectId && projectIds.length > 0) {
      projectStore.getState().setActiveProjectId(projectIds[0]);
    }
  }, [activeProjectId, projectIds]);

  function handleProjectSelect(id: string) {
    projectStore.getState().setActiveProjectId(id);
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
   *   - the project that issued the query is still the active one. `ChatPanel` is
   *     re-rendered, not remounted, when only `projectId` changes, so a query issued
   *     before a `ProjectSelector` switch resolves after it; without this check the
   *     page would prefetch `['conversation', <new project>, <old project's
   *     conversation>]` — a cross-project lookup whose failure `prefetchQuery`
   *     swallows — and then navigate into the wrong project's context.
   *
   * BAILING LOSES NOTHING the user needs, so do not "restore" the navigation thinking
   * something was dropped: the new conversation still reaches the sidebar through
   * `useQueryKnowledge`'s own `["conversations", projectId]` invalidation, which is
   * independent of this navigation. All that is skipped is a URL rewrite for a screen
   * nobody is looking at any more.
   */
  const handleConversationAdopted = useCallback(
    (conversationId: string, issuingProjectId: string) => {
      if (!isDetachedNewChat || !activeProjectId) return;
      // The panel reports the project the mutation was ISSUED with (its `variables`),
      // not its current prop — comparing here is therefore a real check, not a
      // tautology.
      if (issuingProjectId !== activeProjectId) return;
      if (!isMountedRef.current) return;
      void (async () => {
        try {
          await queryClient.prefetchQuery(
            conversationTurnsQueryOptions(issuingProjectId, conversationId)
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
    [isDetachedNewChat, activeProjectId, queryClient, router]
  );

  // Bounded to the shell's `<main>` (`h-full`), never to the viewport. `main` is
  // `flex-1 overflow-y-auto` inside a `h-screen` column, so its height is
  // `100vh - 70px`; the `min-h-screen` this replaces made the page unconditionally
  // taller than its own parent, forcing `main` to scroll ON TOP OF the inner
  // `overflow-y-auto` transcript container below — the reported two scrollbars.
  // Guarded by `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.
  return (
    <div className="flex h-full min-h-0 flex-col gap-4 p-4 md:p-6">
      {/* Header row: project selector */}
      <div className="flex items-center gap-4 shrink-0">
        <h1 className="text-lg font-bold text-foreground hidden md:block">Chat</h1>

        {/* Project selector — shown when multiple projects */}
        {projectIds.length > 1 && (
          <section aria-label="Selección de proyecto" className="flex items-center gap-2">
            <label className="text-sm font-medium text-muted-foreground whitespace-nowrap">
              Proyecto:
            </label>
            <ProjectSelector
              projectIds={projectIds}
              activeProjectId={activeProjectId}
              onSelect={handleProjectSelect}
              projectNames={projectNames}
            />
          </section>
        )}

        {/* Single project label */}
        {activeProjectId && projectIds.length === 1 && (
          <p className="text-sm text-muted-foreground">
            Proyecto:{" "}
            <span className="font-medium text-foreground">
              {projectNames[activeProjectId] ?? activeProjectId}
            </span>
          </p>
        )}
      </div>

      {/* Single column: ChatPanel directly, no two-pane wrapper (Fase 8/WU-8) */}
      {activeProjectId ? (
        <div className="flex-1 min-h-0 overflow-y-auto">
          <ChatPanel
            projectId={activeProjectId}
            conversationId={isDetachedNewChat ? null : undefined}
            onConversationAdopted={handleConversationAdopted}
          />
        </div>
      ) : (
        <div className="flex flex-1 items-center justify-center text-sm text-muted-foreground">
          Seleccioná un proyecto para comenzar.
        </div>
      )}
    </div>
  );
}
