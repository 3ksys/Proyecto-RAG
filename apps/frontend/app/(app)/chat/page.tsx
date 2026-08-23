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
 * Deliberately NOT canonicalized afterward: this file performs no client-side URL
 * rewrite of the adopted conversation, ever — `ChatPanel` keeps it in memory only
 * (`ChatPanel.tsx:269`), so a reload of a `?new=1` tab shows a blank composer again on
 * purpose.
 *
 * Design §4 / Fase 8 (WU-8): single-column answer-first layout.
 * Spec: project-selector-populado-desde-claims, chat-route-single-column-without-two-pane-layout,
 *       conversation-route-intent-resolves-panel-state
 * MUST NOT import lib/api/client or lib/auth/oidc directly (architectural boundary).
 */

"use client";

import { useSearchParams } from "next/navigation";
import { useAuth } from "@/lib/auth/useAuth";
import { projectStore, useActiveProjectId } from "@/stores/projectStore";
import { ProjectSelector } from "@/components/molecules/ProjectSelector";
import { ChatPanel } from "@/components/organisms/ChatPanel";
import { useProjects } from "@/lib/api/useProjects";
import { useEffect } from "react";

// Single-query-client-for-app: the app uses one TanStack Query cache, mounted in
// app/providers.tsx at the (app) root. This page used to mount its own second,
// nested cache instance (its `mutations: { retry: false }` default now lives on the
// root instance); a second cache meant a `["conversations"]` invalidation fired from
// ChatPanel could never reach the sidebar, which hangs off the root instance.
export default function ChatPage() {
  return <ChatPageContent />;
}

function ChatPageContent() {
  const { claims } = useAuth();
  const activeProjectId = useActiveProjectId();
  const { data: projects } = useProjects();
  const searchParams = useSearchParams();
  const isDetachedNewChat = searchParams.get("new") === "1";

  const projectIds = claims?.project_ids ?? [];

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
