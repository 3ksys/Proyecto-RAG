/**
 * AppSidebarClient.tsx — Thin client adapter for AppSidebar.
 *
 * Thin client adapter for `AppSidebar`: injects everything the pure organism cannot
 * read itself — `usePathname()`, the users visible modules (`claims` ->
 * `visibleModules`, design.md Decision 4), the active project id, and the
 * conversation list for the `agente-de-soporte` variant. Keeps `AppSidebar` free of
 * hooks/store reads (purity boundary) — the same split `AppTopBar`/`AppTopBarClient`
 * follow (see that pair for another live, still-open example of this convention).
 *
 * History (4R correction, finding C2): a NOW-DELETED `AppNavClient.tsx` used to carry
 * the only unconditional `{ href: "/sources", label: "Fuentes" }` entry in the repo
 * (git history only — that file no longer exists, superseded by the module registry);
 * the invariant it protected was restored here, unconditionally, after the
 * role-scoped module items.
 *
 * Lote 10 (product decision D1): the Figma frame with the user menu OPEN shows
 * "Gestion de fuentes" as a MENU entry (`UserMenuClient.tsx`), not a sidebar entry —
 * the sidebar in Figma contains ONLY the two modules. The unconditional `/sources`
 * link is REMOVED from here; the sidebar now renders exclusively `visibleModules(...)`.
 * The C2 invariant is NOT deleted with it — it is RELOCATED to `UserMenuClient.tsx`
 * (`test_user_menu_renders_gestion_de_fuentes_link`, `UserMenuClient.test.tsx`), and
 * since admin-acceso-completo-y-shell it reads "the shell always has a live route to
 * `/sources` FOR THE ADMIN SUBJECT": a Área+Nivel member no longer sees that entry,
 * deliberately, because `/sources` is only the Admin's.
 *
 * Dedicated test file: `tests/unit/components/AppSidebarClient.test.tsx` (see that
 * file's header for the relocation note).
 *
 * Lote 9 (visual-fidelity correction against Figma `1868:2726`, no behaviour change):
 * module icons bump from `h-4 w-4` to `h-5 w-5` — the prompt's "larger icons" note is
 * scoped to "sidebar module items" specifically.
 *
 * figma-conversation-chrome, slice a, unit 7 (sidebar-consultas-shell re-scoped,
 * sidebar-agente-de-soporte-variant-renders-conversation-list): variant selection now
 * happens here, by pathname. Under `/chat` (and any `/chat/*` sub-route), this renders
 * `AppSidebar`'s `agente-de-soporte` variant: `useConversations()` supplies the
 * list — the person's OWN history, called with NO arguments (PR3c). It is the
 * *historial general del usuario* UC-P3/UC-P4 name as the place a conversation
 * RETURNS to when it leaves a project, it spans every area and General mode, and
 * it MUST NOT be filtered by the active project: `/query` creates every
 * conversation without a collection, so a collection-filtered listing could not
 * contain the row the user just created. The third state gated below is therefore
 * the SESSION, not the active project id; the active conversation id is read directly from the pathname's
 * `/chat/{id}` segment (a pure string match — this does NOT require the
 * `chat/[conversationId]` route file to exist yet, so it is safe to land ahead of that
 * route's own slice). The rails `activePath` is normalized to the bare "/chat" for
 * every route under it, so the module icon stays highlighted while a specific
 * conversation is open, not just on the bare `/chat` route.
 *
 * PR6-C (Bloque C, C.4): the `tipo=asistente-de-proyecto` branch that used to
 * render under `/project-assistant` is RETIRED — that Figma frame (`1868:17219`)
 * is DELETED in the V2 file. `/project-assistant` now falls through to the SAME
 * redesigned `inicio` shell every other non-`/chat` route gets (`+ Nueva
 * consulta` / `Proyectos` / PROYECTOS / CONSULTAS), including the person-scoped
 * conversation history — the same `useConversations()` call the
 * `agente-de-soporte` branch already used, now shared by the default branch too.
 * B.7's per-module href for `project-assistant` (`lib/navigation/modules.ts`)
 * still matters for the ICON RAIL under `/chat`
 * (`chat-module-rail-double-highlight-declared-deviation`) — that part is
 * untouched.
 *
 * Spec requirement: sidebar-consultas-shell,
 * sidebar-agente-de-soporte-variant-renders-conversation-list
 */

"use client";

import { usePathname } from "next/navigation";
import { AppSidebar } from "@/components/organisms/AppSidebar";
import type { NavItem } from "@/components/molecules/AppNav";
import { useAuth } from "@/lib/auth/useAuth";
import { useConversations } from "@/lib/api/useConversations";
import { usePersonalProjects } from "@/lib/api/usePersonalProjects";
import { pinnedOnly } from "@/lib/personalProjects";
import { MODULE_REGISTRY, visibleModules } from "@/lib/navigation/modules";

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
  const { claims, isAuthed } = useAuth();

  const isChatRoute = pathname.startsWith("/chat");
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

  const items: NavItem[] = visibleModules(MODULE_REGISTRY, claims).map(
    (mod) => {
      const Icon = mod.icon;
      return {
        href: mod.href,
        label: mod.label,
        icon: <Icon className="h-5 w-5" aria-hidden="true" />,
      };
    }
  );

  if (isChatRoute) {
    return (
      <AppSidebar
        variant="agente-de-soporte"
        items={items}
        // Normalized so the rail stays highlighted for every /chat/* sub-route, not
        // only the exact bare "/chat" path — AppNav's own match logic is untouched.
        activePath="/chat"
        conversations={conversationsQuery.data ?? []}
        activeConversationId={conversationIdFromPathname(pathname)}
        isConversationsLoading={conversationsQuery.isLoading}
        // The person history's precondition is the SESSION. An unresolved
        // session is a third state, distinct from a resolved-and-empty list.
        isPreconditionResolved={isAuthed}
      />
    );
  }

  return (
    <AppSidebar
      items={items}
      activePath={pathname}
      pinnedProjects={pinnedProjects}
      // PR6-C: the redesigned `inicio` variant's CONSULTAS section is the SAME
      // person-scoped history the `agente-de-soporte` branch above already
      // fetches — same origin, same three-state gating (session, not project).
      conversations={conversationsQuery.data ?? []}
      activeConversationId={conversationIdFromPathname(pathname)}
      isConversationsLoading={conversationsQuery.isLoading}
      isPreconditionResolved={isAuthed}
    />
  );
}
