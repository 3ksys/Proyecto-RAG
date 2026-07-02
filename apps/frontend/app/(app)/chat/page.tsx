/**
 * chat/page.tsx — Chat route (F2) — two-pane layout (T3-07).
 *
 * Client component: reads claims from authStore via useAuth hook,
 * manages activeProjectId via projectStore.
 *
 * Layout: DocumentsSidebar (left rail, ~280px) + ChatPanel (right) via ChatTwoPaneLayout.
 * contextSourceUrls: derived from the latest answer's sources, passed down to the sidebar
 * so it can highlight "EN CONTEXTO DE LA RESPUESTA" documents.
 *
 * Design §4 / T3-07: two-pane sources-first layout.
 * Spec: project-selector-populado-desde-claims
 * MUST NOT import lib/api/client or lib/auth/oidc directly (architectural boundary).
 */

"use client";

import { useAuth } from "@/lib/auth/useAuth";
import { projectStore, useActiveProjectId } from "@/stores/projectStore";
import { ProjectSelector } from "@/components/molecules/ProjectSelector";
import { ChatTwoPaneLayout } from "@/components/organisms/ChatTwoPaneLayout";
import { useProjects } from "@/lib/api/useProjects";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useRef, useEffect, useState } from "react";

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

  // Track the latest answer's source_urls for the sidebar context grouping (T3-07)
  const [contextSourceUrls, setContextSourceUrls] = useState<string[]>([]);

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

      {/* Two-pane layout: sidebar + chat */}
      {activeProjectId ? (
        <div className="flex-1 min-h-0">
          <ChatTwoPaneLayout
            projectId={activeProjectId}
            contextSourceUrls={contextSourceUrls}
            onContextChange={setContextSourceUrls}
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
