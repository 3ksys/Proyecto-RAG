"use client";

import { useRef } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useAuth } from "@/lib/auth/useAuth";
import { projectStore, useActiveProjectId } from "@/stores/projectStore";
import { ProjectSelector } from "@/components/molecules/ProjectSelector";
import { CreateSourceForm } from "@/components/organisms/CreateSourceForm";
import { SourcesPanel } from "@/components/organisms/SourcesPanel";

/**
 * Sources management page — F3.
 * Mirrors chat/page.tsx: renders ProjectSelector populated from claims.project_ids,
 * then renders CreateSourceForm scoped to the active project.
 * The form distinguishes "no project selected" (prompt) from "no WRITE permission" (RBAC).
 *
 * Design §5 (AD-B6-4, AD-B6-5)
 * Spec requirement: sources-management (B6.4), project-selector-populado-desde-claims
 */
export default function SourcesPage() {
  const queryClientRef = useRef<QueryClient | null>(null);
  if (!queryClientRef.current) {
    queryClientRef.current = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
  }

  return (
    <QueryClientProvider client={queryClientRef.current}>
      <SourcesPageContent />
    </QueryClientProvider>
  );
}

function SourcesPageContent() {
  const { claims } = useAuth();
  const activeProjectId = useActiveProjectId();

  const projectIds = claims?.project_ids ?? [];

  function handleProjectSelect(id: string) {
    projectStore.getState().setActiveProjectId(id);
  }

  return (
    <main className="flex min-h-screen flex-col p-8">
      <h1 className="mb-6 text-2xl font-bold text-foreground">Gestión de fuentes</h1>

      {/* Project selector — populated from JWT claims, mirrors chat/page.tsx */}
      <section aria-label="Selección de proyecto" className="mb-6">
        <label className="block text-sm font-medium text-foreground mb-1">
          Proyecto activo
        </label>
        <ProjectSelector
          projectIds={projectIds}
          activeProjectId={activeProjectId}
          onSelect={handleProjectSelect}
        />
      </section>

      {/* SourcesPanel — shows ingested sources for the active project, with
          a delete affordance gated by the DELETE permission tier */}
      <section aria-label="Documentos ingresados" className="mb-6">
        <h2 className="mb-3 text-lg font-semibold text-foreground">Documentos ingresados</h2>
        <SourcesPanel projectId={activeProjectId} />
      </section>

      <CreateSourceForm />
    </main>
  );
}
