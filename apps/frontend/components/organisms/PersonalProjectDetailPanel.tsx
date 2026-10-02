/**
 * PersonalProjectDetailPanel.tsx — the project DETAIL screen's client container
 * (PR6, Figma `2395:20846`).
 *
 * Reads ONE project (`usePersonalProject`) and ITS conversations
 * (`useProjectConversations`), and hands each row to the same
 * `ConversationListItemClient` the sidebar uses. Lives in `components/organisms`
 * so the route file stays thin, matching `PersonalProjectsPanel`.
 *
 * THE LISTING REQUEST IS SCOPED SERVER-SIDE, AND NOTHING HERE FILTERS
 * ---------------------------------------------------------------------------
 * There is no `.filter()` over a history in this file, and its absence is the
 * requirement: *"El conjunto de conversaciones de un proyecto MUST ser
 * obtenible en UNA peticion acotada por ese proyecto, y MUST NOT depender de
 * pedir el historial completo y filtrarlo en el cliente."* The listing caps at
 * 100 rows with no cursor pagination, so a client-side filter would start
 * dropping conversations SILENTLY past that ceiling while looking perfect on
 * every small account. `useProjectConversations` is the only conversation hook
 * this screen may call; reaching for `useConversations` here would compile,
 * typecheck, and render correctly in every test fixture small enough to fit.
 *
 * THE ROW IS `ConversationListItemClient`, REUSED RATHER THAN RE-CUT
 * -------------------------------------------------------------------
 * It already carries the whole row contract: the link to `/chat/{id}`, the
 * kebab, rename/delete/share, and "Quitar del proyecto" (UC-P3) offered only
 * when the row is grouped. Cutting a second conversation row for this screen
 * would give the two menus room to drift, and UC-P3 is precisely what this
 * screen exists to make reachable. `projectId` is passed from the ROW's own
 * `conversation.project_id`, never from the screen's `projectId` prop and never
 * from `collectionStore` — *"La UI MUST NOT derivar el proyecto de una
 * conversacion del 'proyecto activo' del cliente."* Reading it from the row is
 * not pedantry here: it is what makes the value the API's, so a row that the
 * server no longer groups stops offering the action after a refetch instead of
 * offering one that 404s.
 *
 * The rows sit on `bg-card` deliberately: that is the surface `AppSidebar`
 * paints its rail with, so the `text-nav-foreground/70` /
 * `bg-accent/20 text-foreground` pair those rows carry is the SAME composite
 * `token-contrast.test.ts` already measures. Putting them on any other surface
 * would introduce a contrast pair nobody has measured.
 *
 * `isSelected` is always `false`. This route is not `/chat/{id}`, so no row is
 * the active conversation, and passing anything else would paint a selected
 * state for a transcript that is not on screen.
 *
 * NO AREA LABEL, AND THE FRAME IS THE THING THAT IS WRONG
 * --------------------------------------------------------
 * Figma shows an area chip on every row and one reading `General`. The listing
 * projection is closed at exactly `id`, `title`, `updated_at`, `message_count`
 * and `project_id`; there is no area in it, no `scope_kind`, no `collection_id`.
 * Deriving one from `project_id` is explicitly forbidden — a personal project
 * CROSSES areas, so the two are different axes and the derived value would be a
 * lying row (`chat-query`
 * §sidebar-area-label-requires-a-contract-that-today-does-not-exist). Rendering
 * it needs the contract to grow, which is another change.
 *
 * "NUEVA CONSULTA PARA ESTE PROYECTO" BAR — BUILT BY
 * nueva-consulta-en-proyecto-personal, THE PREMISE BELOW NO LONGER HOLDS
 * -------------------------------------------------------------------------
 * This block used to say the bar was not buildable end to end because
 * `POST /query` carries `scope_kind`/`area_id`/`conversation_id` and NOTHING
 * that associates the new conversation with a personal project
 * (`api/schemas/query.py` — the old scalar `project_id` was REMOVED in PR3c
 * and meant a collection anyway). Every fact in that paragraph was true and
 * still is: `POST /query`'s body is UNCHANGED by this change, and personal
 * projects still only GROUP conversations — they filter neither generation
 * nor retrieval.
 *
 * What changed is the CONCLUSION drawn from those facts: the association was
 * assumed to need to travel INSIDE `/query`, and it does not. This bar
 * navigates to `/chat?new=1&attach_project_id={id}`; `chat/page.tsx` captures
 * `attach_project_id` into the `/query` mutation's own client-side variables
 * (mirroring `collection_id`, never sent in the request body) and, once the
 * answer resolves with a server-assigned `conversation_id`, calls the
 * ALREADY-EXISTING `PUT /personal-projects/{project_id}/conversations/
 * {conversation_id}` (`useAssignConversationToProject`) — the same endpoint
 * UC-P3's "Agregar al proyecto" menu action already uses. The grouping
 * happens AFTER the answer, idempotently, never inside `/query` itself.
 *
 * `router.push`, not a `<Link>`: a `<Link>` to a fixed href is exactly the
 * shape `SidebarPinnedProjects.tsx:23` documents as producing a same-URL
 * no-op, and this bar's whole job is to reliably start a NEW chat on every
 * activation, including a repeat one.
 *
 * Spec: personal-projects
 * §bar-de-nueva-consulta-en-el-detalle-de-proyecto-agrupa-la-conversacion-resultante,
 * chat-query §attach-project-id-se-captura-al-emitir-la-consulta-no-al-resolverla.
 *
 * NO RENAME CONTROL EITHER. `PATCH /personal-projects/{id}` accepts a name and
 * the Figma cross-read lists renaming as a missing control, but no requirement
 * authorizes it. Building UI no requirement asks for is the mirror image of the
 * dangling MUST this repo has now paid for six times.
 *
 * Spec: personal-projects §el-par-que-uc-p3-necesita-viaja-en-la-respuesta,
 * §quitar-o-eliminar-no-destruye-conversaciones.
 */

"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Plus } from "lucide-react";
import { Spinner } from "@/components/atoms/Spinner";
import { LastUpdatedLabel } from "@/components/atoms/LastUpdatedLabel";
import { ConversationListItemClient } from "@/components/molecules/ConversationListItemClient";
import { usePersonalProject } from "@/lib/api/usePersonalProject";
import { useProjectConversations } from "@/lib/api/useProjectConversations";
import { chatQueryDraftStore } from "@/stores/chatQueryDraftStore";
import { GENERAL_SCOPE } from "@/lib/chat/scopeSelection";

export interface PersonalProjectDetailPanelProps {
  /** The personal project id, straight from the route segment. */
  projectId: string;
}

export function PersonalProjectDetailPanel({
  projectId,
}: PersonalProjectDetailPanelProps) {
  const router = useRouter();
  const projectQuery = usePersonalProject(projectId);
  const conversationsQuery = useProjectConversations(projectId);

  const conversations = conversationsQuery.data ?? [];

  /**
   * "Nueva consulta para este proyecto" — nueva-consulta-en-proyecto-personal.
   * `router.push`, deliberately NOT a `<Link>`: a `<Link>` to a fixed href is
   * exactly the shape `SidebarPinnedProjects.tsx:23` documents as producing a
   * same-URL no-op — the "Nueva consulta" defect this repo has reported twice.
   * `router.push` fires a real navigation trigger on every click, so repeated
   * activation always starts a new chat instead of silently doing nothing the
   * second time.
   */
  function handleNewQueryForProject() {
    // consulta-multi-area-coleccion D13: every activation is a NEW query draft, its
    // selection back to `Todas` — the project groups, it is never a scope.
    chatQueryDraftStore.getState().startNewQuery(GENERAL_SCOPE);
    router.push(`/chat?new=1&attach_project_id=${projectId}`);
  }

  return (
    <div className="flex flex-col gap-6">
      <Link
        href="/projects"
        className="inline-flex w-fit items-center gap-2 rounded-md text-sm text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Proyectos
      </Link>

      {projectQuery.isLoading && (
        <div className="flex items-center gap-2 rounded-lg border border-border bg-card p-4">
          <Spinner label="Cargando el proyecto..." />
          <span className="text-xs text-muted-foreground">Cargando…</span>
        </div>
      )}

      {/*
        The project read failing is TERMINAL for this screen, so nothing below
        renders. A 404 here means the project does not exist OR is not the
        caller's — the endpoint refuses to distinguish them so it cannot be used
        as an oracle for which ids are real — and either way naming a heading or
        showing an empty conversation list would assert something about a
        project this caller cannot see.
      */}
      {!projectQuery.isLoading && projectQuery.isError && (
        <p
          role="alert"
          className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive"
        >
          Ese proyecto no existe o no es tuyo.
        </p>
      )}

      {projectQuery.isSuccess && (
        <>
          <h1 className="text-2xl font-medium text-foreground">
            {projectQuery.data.name}
          </h1>

          {/* "Nueva consulta para este proyecto" (Figma 2400:26376, UC-P2) —
              nueva-consulta-en-proyecto-personal. See the header docblock's
              rewritten note below for what this bar does and does not do. */}
          <button
            type="button"
            onClick={handleNewQueryForProject}
            className="inline-flex w-fit items-center gap-2 rounded-md border border-input bg-card px-3 py-2 text-sm font-medium text-foreground hover:bg-accent/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Nueva consulta para este proyecto
          </button>

          <section className="flex flex-col gap-3">
            {/* E.2: renamed from "Conversaciones del proyecto" to "Consultas". */}
            <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
              Consultas
            </h2>

            {conversationsQuery.isLoading && (
              <div className="flex items-center gap-2 rounded-lg border border-border bg-card p-4">
                <Spinner label="Cargando conversaciones..." />
                <span className="text-xs text-muted-foreground">Cargando…</span>
              </div>
            )}

            {!conversationsQuery.isLoading && conversationsQuery.isError && (
              <p
                role="alert"
                className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive"
              >
                No pudimos cargar las conversaciones de este proyecto. Intentá de
                nuevo más tarde.
              </p>
            )}

            {!conversationsQuery.isLoading &&
              !conversationsQuery.isError &&
              conversations.length === 0 && (
                <p className="rounded-lg border border-border bg-card p-4 text-sm text-muted-foreground">
                  Todavía no hay conversaciones en este proyecto. Agregá una
                  desde el menú de una conversación de tu historial.
                </p>
              )}

            {conversations.length > 0 && (
              <ul
                aria-label="Conversaciones del proyecto"
                className="flex flex-col gap-1 rounded-lg border border-border bg-card p-2"
              >
                {conversations.map((conversation) => (
                  <li key={conversation.id} className="flex items-center gap-3">
                    {/*
                      `ConversationListItemClient` is left UNTOUCHED (it is
                      shared with the sidebar, which has no per-row date in
                      its own frame) — the date is a sibling this screen adds
                      around it, not a prop threaded through the shared row.
                    */}
                    <div className="min-w-0 flex-1">
                      <ConversationListItemClient
                        id={conversation.id}
                        title={conversation.title}
                        isSelected={false}
                        projectId={conversation.project_id}
                        scopeKind={conversation.scope_kind}
                        scopeEntries={conversation.scope_entries}
                        accessState={conversation.access_state}
                      />
                    </div>
                    <LastUpdatedLabel
                      updatedAt={conversation.updated_at}
                      className="shrink-0 text-xs text-muted-foreground"
                    />
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}
