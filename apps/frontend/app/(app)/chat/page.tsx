/**
 * chat/page.tsx — Chat route (F2).
 *
 * Client component: reads claims from authStore via useAuth hook,
 * manages activeProjectId via projectStore, renders ProjectSelector + ChatPanel.
 *
 * Design §4: "app/(app)/chat/page.tsx (client component): selector de proyecto
 * (de claims.project_ids vía projectStore), input de pregunta, lista de mensajes."
 *
 * Spec: project-selector-populado-desde-claims
 * MUST NOT import lib/api/client or lib/auth/oidc directly (architectural boundary).
 */

"use client";

import { useAuth } from "@/lib/auth/useAuth";
import { projectStore, useActiveProjectId } from "@/stores/projectStore";
import { ProjectSelector } from "@/components/molecules/ProjectSelector";
import { ChatPanel } from "@/components/organisms/ChatPanel";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useRef } from "react";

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

  const projectIds = claims?.project_ids ?? [];

  function handleProjectSelect(id: string) {
    projectStore.getState().setActiveProjectId(id);
  }

  return (
    <main className="flex min-h-screen flex-col p-8 gap-6 max-w-3xl mx-auto">
      <h1 className="text-2xl font-bold">Chat</h1>

      {/* Project selector — populated from JWT claims */}
      <section aria-label="Selección de proyecto">
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Proyecto activo
        </label>
        <ProjectSelector
          projectIds={projectIds}
          activeProjectId={activeProjectId}
          onSelect={handleProjectSelect}
        />
      </section>

      {/* Chat area — only enabled when a project is selected */}
      {activeProjectId ? (
        <ChatPanel projectId={activeProjectId} />
      ) : (
        projectIds.length > 0 && (
          <p className="text-sm text-gray-500 italic">
            Seleccioná un proyecto para comenzar.
          </p>
        )
      )}
    </main>
  );
}
