/**
 * AppSidebar.tsx — Pure `sidebar-consultas` structural organism.
 *
 * ONE sidebar for every route of the shell (Figma `1080:21062`, 309x916, the
 * `tipo=inicio` frame REDESIGNED by Bloque C of `areas-niveles-proyectos-mvp1`):
 * wordmark + `+ Nueva consulta` + a `Proyectos` link + a PROYECTOS section
 * (pinned personal projects) + a CONSULTAS section (the person-scoped
 * conversation history). Sin filtro de rol: ningún destino de backoffice vive
 * acá, sigue siendo responsabilidad del menú de usuario.
 *
 * RETIRED (chat-shell-unificado, decisión del usuario 2026-10-01):
 * `tipo=agente-de-soporte` — the `/chat` variant with an icon rail (one `AppNav`
 * icon per visible module), a vertical separator and an "AGENTE DE SOPORTE"
 * panel. Its conversation list was the SAME history, rendered by the SAME
 * `ConversationListItemClient` row with the SAME three-state gating, so `/chat`
 * loses nothing by rendering this shell: what the rail added was the module
 * icons, and the only destination they reached that this shell does not is
 * `/project-assistant` (recorded as a follow-up in the change's tasks.md).
 * With the variant gone, the `items`/`activePath`/`variant` props had no reader
 * and are removed with it.
 *
 * RETIRED earlier (Bloque C, C.4): `tipo=asistente-de-proyecto` (Figma
 * `1868:17219`), deleted in the Figma V2 file.
 *
 * Pure — the conversation list's three load states (unresolved session /
 * loading / resolved-and-empty) are computed in `AppSidebarClient`, the same
 * purity split `AppTopBar`/`AppTopBarClient` follow.
 *
 * Spec requirement: sidebar-consultas-shell, shell-contrato-visual-del-rebrand
 */

import Link from "next/link";
import { Plus } from "lucide-react";
import { TekiioWordmark } from "@/components/atoms/TekiioWordmark";
import { ConversationListItemClient } from "@/components/molecules/ConversationListItemClient";
import { SidebarPinnedProjects } from "@/components/molecules/SidebarPinnedProjects";
import { cn } from "@/lib/utils";
import { chatQueryDraftStore } from "@/stores/chatQueryDraftStore";
import { GENERAL_SCOPE } from "@/lib/chat/scopeSelection";
import type { Conversation, PersonalProject } from "@/types/api";

interface AppSidebarProps {
  className?: string;
  /**
   * The person-scoped conversation history, rendered by the CONSULTAS section.
   */
  conversations?: Conversation[];
  activeConversationId?: string | null;
  isConversationsLoading?: boolean;
  /**
   * Whether the precondition the conversation list depends on has RESOLVED — a
   * THIRD state, distinct from a resolved-and-empty conversation list.
   *
   * The list is the person's own history, so its precondition is the SESSION.
   * Naming it `isProjectResolved` — as it was before PR3c — would tell the next
   * reader to re-attach the history to the active project, which is exactly the
   * defect PR3c removed.
   */
  isPreconditionResolved?: boolean;
  /**
   * The caller's PINNED personal projects, already filtered and already
   * ordered — PR4, `personal-projects` §fijar-proyecto-es-personal-y-observable.
   *
   * `undefined` and `[]` are DIFFERENT states and neither is defaulted here:
   * `undefined` means the projects query has not resolved (render no section
   * at all — an unresolved list must not read as "nothing pinned"), while `[]`
   * means it resolved with nothing pinned. Same three-state discipline the
   * conversation lists above already follow.
   */
  pinnedProjects?: PersonalProject[];
}

/**
 * HomeWordmark — the brand lockup, and the app's home affordance.
 *
 * Kept as its own element from when three variants each rendered it; with one variant
 * left it still names the home affordance in one place.
 *
 * The accessible name sits on the `Link`, not on the wordmark's own `aria-label="Tekiio"`:
 * a link named only after the brand tells a screen-reader user what it IS, never where it
 * GOES. `/` is `app/(app)/page.tsx` (inicio), inside the authenticated shell — not the
 * pre-`(app)` bare redirect that route replaced.
 *
 * Focus ring mirrors `ModuleCard.tsx`, the repo's existing convention for an interactive
 * surface that is not a button.
 */
function HomeWordmark() {
  return (
    <div className="flex items-center px-6 py-5">
      <Link
        href="/"
        aria-label="Ir al inicio"
        className="inline-flex rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {/* 87x25 in the sidebar (brand-mark-tokenization-exception); the width
            follows from the lockup's aspect ratio. */}
        <TekiioWordmark height={25} className="select-none" />
      </Link>
    </div>
  );
}

export function AppSidebar({
  className,
  conversations = [],
  activeConversationId = null,
  isConversationsLoading = false,
  isPreconditionResolved = false,
  pinnedProjects,
}: AppSidebarProps) {
  // `sidebar-consultas-shell`: a resolved-and-empty list and an unresolved
  // session must not render identically (no project filter — the person's own
  // history).
  const showEmptyState =
    isPreconditionResolved && !isConversationsLoading && conversations.length === 0;
  const showConversations =
    isPreconditionResolved && !isConversationsLoading && conversations.length > 0;

  return (
    <aside
      className={cn(
        "flex h-full w-[309px] shrink-0 flex-col overflow-y-auto border-r border-border bg-card",
        className
      )}
    >
      <HomeWordmark />

      {/* consulta-multi-area-coleccion D13: the reset hangs off the INTENT. On
          `/chat?new=1` this `<Link>` changes no route, so its click starts the new
          draft (back to `Todas`) — the "Nueva consulta" defect reported twice. */}
      <Link
        href="/chat?new=1"
        onClick={() => chatQueryDraftStore.getState().startNewQuery(GENERAL_SCOPE)}
        className="mx-2 flex min-h-12 items-center gap-3 rounded-md px-4 py-2.5 text-label-lg text-foreground hover:bg-accent/10"
      >
        <Plus className="h-5 w-5" aria-hidden="true" />
        Nueva consulta
      </Link>

      <Link
        href="/projects"
        className="mx-2 mb-4 flex min-h-12 items-center rounded-md px-4 py-2.5 text-label-lg text-foreground hover:bg-accent/10"
      >
        Proyectos
      </Link>

      {/* PR4: the "PROYECTOS" section — a SECTION of this sidebar, never a
          third module (§6.3.5). Rendered only once the projects query has
          resolved: `undefined` is the unresolved state, distinct from an empty
          pinned set, and rendering the heading over a not-yet-known list would
          claim "nothing pinned" before knowing. */}
      {pinnedProjects !== undefined && (
        <SidebarPinnedProjects projects={pinnedProjects} />
      )}

      <div className="flex flex-1 flex-col overflow-hidden">
        <div className="px-6 pb-2 pt-5">
          <h2 className="text-label-md font-semibold uppercase text-input">
            CONSULTAS
          </h2>
        </div>

        <div className="flex flex-1 flex-col gap-1 overflow-y-auto px-3">
          {showEmptyState && (
            <p className="px-3 py-4 text-sm text-muted-foreground">
              Todavia no tenes consultas. Inicia una nueva para verla aca.
            </p>
          )}
          {showConversations &&
            conversations.map((conversation) => (
              // The contract carries the row's own scope axis — `scope_kind` +
              // `scope_entries` with area names resolved server-side — and its
              // `access_state` (`sidebar-area-label-se-lee-de-la-fila-y-general-no-se-
              // resuelve`, `chat-query` spec), so the row forwards them straight
              // through — never derived from `claims.area_access` or `project_id`.
              <ConversationListItemClient
                key={conversation.id}
                id={conversation.id}
                title={conversation.title}
                isSelected={conversation.id === activeConversationId}
                projectId={conversation.project_id}
                scopeKind={conversation.scope_kind}
                scopeEntries={conversation.scope_entries}
                accessState={conversation.access_state}
              />
            ))}
        </div>
      </div>
    </aside>
  );
}
