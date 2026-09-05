/**
 * chat/[conversationId]/page.tsx — Conversation detail route.
 *
 * figma-conversation-chrome, slice a, unit 11 (conversation-route-intent-resolves-
 * panel-state, chat-route-single-column-without-two-pane-layout). `/chat/{id}` always
 * renders THAT conversation's transcript — never the most-recently-updated one
 * (`bare-chat-resumes-latest-conversation`, unmodified, belongs to bare `/chat` only).
 *
 * Client component: mirrors `chat/page.tsx`'s auth/project-selector shell verbatim
 * (same claims -> activeProjectId resolution, same single-QueryClient-for-app note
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
 * A5: mounts `ChatPanel` whether or not an `activeProjectId` exists — see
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

import { projectStore, useActiveProjectId } from "@/stores/projectStore";
import { ProjectSelector } from "@/components/molecules/ProjectSelector";
import { ChatPanel } from "@/components/organisms/ChatPanel";
import { useProjects } from "@/lib/api/useProjects";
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
  const activeProjectId = useActiveProjectId();
  const { data: projects } = useProjects();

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

  // Auto-select the first project when nothing is selected yet (mirrors chat/page.tsx)
  useEffect(() => {
    if (!activeProjectId && projectIds.length > 0) {
      projectStore.getState().setActiveProjectId(projectIds[0]);
    }
  }, [activeProjectId, projectIds]);

  function handleProjectSelect(id: string) {
    projectStore.getState().setActiveProjectId(id);
  }

  // Bounded to the shell's `<main>` (`h-full`), never to the viewport — same fix and
  // same reason as `chat/page.tsx` (which this route mirrors verbatim): `min-h-screen`
  // made the page taller than the `100vh - 70px` box it lives in, so `main` scrolled on
  // top of the inner transcript scroller. Guarded by
  // `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.
  return (
    <div className="flex h-full min-h-0 flex-col gap-4 p-4 md:p-6">
      {/* Header row: project selector — same shell as chat/page.tsx */}
      <div className="flex items-center gap-4 shrink-0">
        <h1 className="text-lg font-bold text-foreground hidden md:block">Chat</h1>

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

        {activeProjectId && projectIds.length === 1 && (
          <p className="text-sm text-muted-foreground">
            Proyecto:{" "}
            <span className="font-medium text-foreground">
              {projectNames[activeProjectId] ?? activeProjectId}
            </span>
          </p>
        )}
      </div>

      {/* Single column: ChatPanel directly, no two-pane wrapper — pinned to the
          route's own conversationId, never resume-latest.

          UNCONDITIONAL (A5, las-rutas-de-chat-no-se-gatean-con-una-coleccion-
          seleccionada). This route was the worse half of the defect: the sidebar
          LISTS the conversation (its precondition is the SESSION) and this page
          answered "Seleccioná un proyecto para comenzar." — one screen contradicting
          itself, with an instruction the empty-set titleholder cannot carry out. */}
      <div className="flex-1 min-h-0 overflow-y-auto">
        <ChatPanel projectId={activeProjectId} conversationId={conversationId} />
      </div>
    </div>
  );
}
