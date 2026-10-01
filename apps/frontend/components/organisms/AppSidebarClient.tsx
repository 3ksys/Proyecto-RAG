/**
 * AppSidebarClient.tsx — Thin client adapter for AppSidebar.
 *
 * Injects everything the pure organism cannot read itself — the active
 * conversation id (from `usePathname()`), the session state, the person's
 * conversation history and the pinned personal projects. Keeps `AppSidebar` free
 * of hooks/store reads (purity boundary) — the same split
 * `AppTopBar`/`AppTopBarClient` follow.
 *
 * chat-shell-unificado (decisión del usuario, 2026-10-01): there is ONE sidebar.
 * Under `/chat` this used to switch to `AppSidebar`'s `agente-de-soporte` variant
 * (icon rail + "AGENTE DE SOPORTE" panel); now every route, `/chat` and
 * `/chat/{id}` included, renders the same shell. With the rail gone, nothing here
 * reads the module registry any more (`visibleModules(MODULE_REGISTRY, claims)`
 * fed only the rail's icons) — the sidebar never carried a backoffice destination
 * either way; `/sources` lives in the user menu (`UserMenuClient.tsx`,
 * `test_user_menu_renders_gestion_de_fuentes_link`).
 *
 * The CONSULTAS list is the person's OWN history, `useConversations()` called with
 * NO arguments (PR3c): the *historial general del usuario* UC-P3/UC-P4 name as the
 * place a conversation RETURNS to when it leaves a project; it spans every area and
 * General mode, and it MUST NOT be filtered by the active project. Its third state
 * is gated on the SESSION. The active conversation id is read from the pathname's
 * `/chat/{id}` segment (a pure string match), so the open conversation stays
 * highlighted.
 *
 * Dedicated test file: `tests/unit/components/AppSidebarClient.test.tsx`.
 *
 * Spec requirement: sidebar-consultas-shell
 */

"use client";

import { usePathname } from "next/navigation";
import { AppSidebar } from "@/components/organisms/AppSidebar";
import { useAuth } from "@/lib/auth/useAuth";
import { useConversations } from "@/lib/api/useConversations";
import { usePersonalProjects } from "@/lib/api/usePersonalProjects";
import { pinnedOnly } from "@/lib/personalProjects";

/**
 * Reads the conversation id out of a `/chat/{id}` pathname. `usePathname()` never
 * includes a query string, so this needs no special-casing for `?new=1`. Returns
 * null for the bare `/chat` route and for every other pathname.
 */
function conversationIdFromPathname(pathname: string): string | null {
  const match = pathname.match(/^\/chat\/([^/]+)$/);
  return match ? match[1] : null;
}

export function AppSidebarClient() {
  const pathname = usePathname();
  const { isAuthed } = useAuth();

  const conversationsQuery = useConversations();
  // PR4 — the "PROYECTOS" section. The pinned set is a FILTER over the SAME
  // list the projects screen renders, never a second endpoint: two sources for
  // the same rows can disagree, and the visible symptom (pinned here, unpinned
  // there) would read as a backend bug. `undefined` while unresolved, so
  // `AppSidebar` can tell "not known yet" from "nothing pinned".
  const projectsQuery = usePersonalProjects();
  const pinnedProjects = projectsQuery.data
    ? pinnedOnly(projectsQuery.data)
    : undefined;

  return (
    <AppSidebar
      pinnedProjects={pinnedProjects}
      conversations={conversationsQuery.data ?? []}
      activeConversationId={conversationIdFromPathname(pathname)}
      isConversationsLoading={conversationsQuery.isLoading}
      isPreconditionResolved={isAuthed}
    />
  );
}
