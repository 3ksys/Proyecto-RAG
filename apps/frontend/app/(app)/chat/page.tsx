/**
 * chat/page.tsx — Chat route (F2) — single-column layout (Fase 8/WU-8).
 *
 * Client component: reads claims from authStore via useAuth hook,
 * manages activeProjectId via projectStore.
 *
 * Layout: a single column centered on the answer — `ChatPanel` renders directly, with
 * no two-pane wrapper. The old `ChatTwoPaneLayout` + `DocumentsSidebar` (left rail,
 * ~280px, with its own search/filter controls) is retired: full-project source
 * exploration lives at `/sources`, and the answer's own sources are now reachable via
 * `ChatPanel`'s `SourcesDrawer` (design.md Decisión 3/4). `contextSourceUrls` — the
 * state that fed the sidebar's "EN CONTEXTO DE LA RESPUESTA" grouping — is retired with
 * it; nothing downstream needs it anymore.
 *
 * Design §4 / Fase 8 (WU-8): single-column answer-first layout.
 * Spec: project-selector-populado-desde-claims, chat-route-single-column-without-two-pane-layout
 * MUST NOT import lib/api/client or lib/auth/oidc directly (architectural boundary).
 */

"use client";

import { useAuth } from "@/lib/auth/useAuth";
import { projectStore, useActiveProjectId } from "@/stores/projectStore";
import { ProjectSelector } from "@/components/molecules/ProjectSelector";
import { ChatPanel } from "@/components/organisms/ChatPanel";
import { useProjects } from "@/lib/api/useProjects";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useRef, useEffect } from "react";

export default function ChatPage() {
  // Each page gets its own QueryClient instance (server-rendered pages share nothing)
  const queryClientRef = useRef<QueryClient | null>(null);
  if (!queryClientRef.current) {
    queryClientRef.current = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
  }

  return (
    <QueryClientProvider client={queryClientRef.current}>
      <ChatPageContent />
    </QueryClientProvider>
  );
}

function ChatPageContent() {
  const { claims } = useAuth();
  const activeProjectId = useActiveProjectId();
  const { data: projects } = useProjects();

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

  return (
    <div className="flex min-h-screen flex-col gap-4 p-4 md:p-6">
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
          <ChatPanel projectId={activeProjectId} />
        </div>
      ) : (
        <div className="flex flex-1 items-center justify-center text-sm text-muted-foreground">
          Seleccioná un proyecto para comenzar.
        </div>
      )}
    </div>
  );
}
