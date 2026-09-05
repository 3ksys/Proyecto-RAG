/**
 * AppSidebar.tsx — Pure `sidebar-consultas` structural organism.
 *
 * Renders one of three variants, selected by the caller (`AppSidebarClient`, which
 * reads `usePathname()`):
 *
 *   - `tipo=inicio` (default, Figma `1868:17121`, 309x916): wordmark + "TUS MODULOS"
 *     section header + one `AppNav` (vertical) entry per module. Deliberately
 *     independent of the old /chat two-pane sidebar (`DocumentsSidebar`, deleted in
 *     Fase 8/WU-8 of `figma-support-agent-migration` — design.md Decision 5) — used
 *     only as a structural template, not extended in place.
 *
 *   - `tipo=agente-de-soporte` (Figma `1873:18636`/`1080:21062`, figma-conversation-
 *     chrome slice a, unit 7): an icon rail — the SAME module registry and `AppNav`
 *     active-match logic as `tipo=inicio`, just `iconOnly` — a vertical separator,
 *     and a panel ("AGENTE DE SOPORTE" section header, same treatment as "TUS
 *     MODULOS"; a "Nueva consulta" control linking to `/chat?new=1`; the
 *     conversation list). HISTORICAL NOTE (resolved by B.7,
 *     figma-migration-ledger.json batch B): until per-module routing landed, both
 *     batch-1 modules shared `href: "/chat"` (decisión zanjada 7), so on this route
 *     BOTH module icons carried the active visual style while neither carried
 *     `aria-current="page"` — a DECLARED deviation from Figma
 *     (chat-module-rail-double-highlight-declared-deviation). `project-assistant`
 *     now has its own route (`lib/navigation/modules.ts`), so the two hrefs no
 *     longer collide and the rail's own `AppNav` active-match logic (untouched)
 *     resolves unambiguously on both routes.
 *
 *   - `tipo=asistente-de-proyecto` (Figma `1868:17219`, figma-migration-ledger.json
 *     batch B, item B.6): the SAME rail/separator/panel structure as
 *     `agente-de-soporte`, with two differences confirmed by screenshot as real
 *     work, not a re-skin — an "ASISTENTE DE PROYECTO" section header, and each row
 *     carries a per-row project subtitle (`ProjectAssistantConversationItem`
 *     instead of `ConversationListItemClient`) — neither the `agente-de-soporte`
 *     sidebar nor `ConversationListItem` has that subtitle.
 *
 * Pure — module-visibility filtering (`visibleModules`) and the conversation list's
 * three load states (unresolved project / loading / resolved-and-empty) are computed
 * in `AppSidebarClient`, the same purity split `AppTopBar`/`AppTopBarClient` follow.
 *
 * Spec requirement: sidebar-consultas-shell,
 * sidebar-agente-de-soporte-variant-renders-conversation-list,
 * chat-module-rail-double-highlight-declared-deviation
 * Design: design.md Decision 3, Decision 5
 */

import Link from "next/link";
import { Plus } from "lucide-react";
import { TekiioWordmark } from "@/components/atoms/TekiioWordmark";
import { AppNav, type NavItem } from "@/components/molecules/AppNav";
import { ConversationListItemClient } from "@/components/molecules/ConversationListItemClient";
import { ProjectAssistantConversationItem } from "@/components/molecules/ProjectAssistantConversationItem";
import { SidebarPinnedProjects } from "@/components/molecules/SidebarPinnedProjects";
import { cn } from "@/lib/utils";
import type { Conversation, PersonalProject } from "@/types/api";

/**
 * B.6: a row for the `asistente-de-proyecto` variant's list. Distinct from the
 * domain `Conversation` type — `subtitle` (the row's project name) is a
 * presentation-only concern this batch keeps mocked at the container boundary
 * (`AppSidebarClient.tsx`), not a field the backend returns.
 */
export interface ProjectAssistantConversationRow {
  id: string;
  title: string;
  subtitle: string;
}

interface AppSidebarProps {
  items: NavItem[];
  activePath: string;
  className?: string;
  /** Structural variant to render. Defaults to "inicio" — todays exact behavior. */
  variant?: "inicio" | "agente-de-soporte" | "asistente-de-proyecto";
  /** "agente-de-soporte" only — ignored (and defaulted) for other variants. */
  conversations?: Conversation[];
  /** "asistente-de-proyecto" only — ignored (and defaulted) for other variants. */
  projectConversations?: ProjectAssistantConversationRow[];
  activeConversationId?: string | null;
  isConversationsLoading?: boolean;
  /**
   * Whether the precondition this variant's list depends on has RESOLVED — a
   * THIRD state, distinct from a resolved-and-empty conversation list.
   *
   * The precondition differs per variant, which is why this prop does not name
   * one: `agente-de-soporte` lists the person's own history, so its
   * precondition is the SESSION; `asistente-de-proyecto` lists a project's
   * conversations, so its precondition is the active project id. Naming it
   * `isProjectResolved` — as it was before PR3c — would tell the next reader to
   * re-attach the support-agent history to the active project, which is exactly
   * the defect this change removes.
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
 * All three variants render this identically, so it lives here ONCE. The three inline
 * copies it replaces each carried a comment asking the next reader to keep them in sync
 * by hand; a single element makes that structural instead of a request.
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
        <TekiioWordmark height={28} className="select-none text-foreground" />
      </Link>
    </div>
  );
}

export function AppSidebar({
  items,
  activePath,
  className,
  variant = "inicio",
  conversations = [],
  projectConversations = [],
  activeConversationId = null,
  isConversationsLoading = false,
  isPreconditionResolved = false,
  pinnedProjects,
}: AppSidebarProps) {
  if (variant === "agente-de-soporte") {
    // Resolved-and-empty and unresolved-session are two DISTINCT states (spec: an
    // unresolved session must not render as if it were a resolved, empty list) —
    // neither the empty-state copy nor the list renders until the session is
    // resolved AND the query is done loading.
    const showEmptyState =
      isPreconditionResolved && !isConversationsLoading && conversations.length === 0;
    const showConversations =
      isPreconditionResolved && !isConversationsLoading && conversations.length > 0;

    return (
      <aside
        className={cn(
          "flex h-full w-[309px] shrink-0 flex-col border-r border-border bg-card",
          className
        )}
      >
        {/* The wordmark spans the FULL width above the rail/panel split, exactly as
            in `tipo=inicio`. Figma variant `1080:21062` shows it, and omitting it
            would make the logo vanish on entering /chat — a visible regression the
            variant switch must not introduce. */}
        <HomeWordmark />

        <div className="flex min-h-0 flex-1">
        <div className="flex flex-col items-center gap-2 px-2 py-5">
          <AppNav items={items} activePath={activePath} orientation="vertical" iconOnly />
        </div>

        <div
          role="separator"
          aria-orientation="vertical"
          className="w-px shrink-0 bg-border"
        />

        <div className="flex flex-1 flex-col overflow-hidden">
          <div className="px-4 pb-2 pt-5">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              AGENTE DE SOPORTE
            </h2>
          </div>

          <Link
            href="/chat?new=1"
            className="mx-2 mb-2 flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium text-accent hover:bg-accent/10"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Nueva consulta
          </Link>

          <div className="flex flex-1 flex-col gap-1 overflow-y-auto px-2">
            {showEmptyState && (
              <p className="px-3 py-4 text-sm text-muted-foreground">
                Todavia no tenes consultas. Inicia una nueva para verla aca.
              </p>
            )}
            {showConversations &&
              conversations.map((conversation) => (
                // F.25: each row's chevron/kebab menu (Renombrar/Eliminar) lives in
                // ConversationListItemClient — a like-for-like swap, same props, so
                // AppSidebar stays hook-free (it is not adding a hook, only
                // delegating to a richer child, exactly as it already does for
                // AppNav's module items).
                <ConversationListItemClient
                  key={conversation.id}
                  id={conversation.id}
                  title={conversation.title}
                  isSelected={conversation.id === activeConversationId}
                  // UC-P3: the row's OWN grouper, forwarded verbatim from the
                  // contract. Passing anything else here — the active project,
                  // a derived value — is the lying row the spec forbids, and
                  // `AppSidebar` stays pure by only forwarding it.
                  projectId={conversation.project_id}
                />
              ))}
          </div>
        </div>
        </div>
      </aside>
    );
  }

  if (variant === "asistente-de-proyecto") {
    // B.6 (figma-migration-ledger.json, batch B): same rail/panel structure as
    // "agente-de-soporte" (same three-state sequencing: unresolved project /
    // loading / resolved-and-empty), with two differences confirmed by
    // screenshot as real work — the "ASISTENTE DE PROYECTO" section header, and
    // each row carrying a per-row project subtitle via
    // `ProjectAssistantConversationItem` instead of `ConversationListItemClient`.
    const showEmptyState =
      isPreconditionResolved && !isConversationsLoading && projectConversations.length === 0;
    const showConversations =
      isPreconditionResolved && !isConversationsLoading && projectConversations.length > 0;

    return (
      <aside
        className={cn(
          "flex h-full w-[309px] shrink-0 flex-col border-r border-border bg-card",
          className
        )}
      >
        <HomeWordmark />

        <div className="flex min-h-0 flex-1">
          <div className="flex flex-col items-center gap-2 px-2 py-5">
            <AppNav items={items} activePath={activePath} orientation="vertical" iconOnly />
          </div>

          <div
            role="separator"
            aria-orientation="vertical"
            className="w-px shrink-0 bg-border"
          />

          <div className="flex flex-1 flex-col overflow-hidden">
            <div className="px-4 pb-2 pt-5">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                ASISTENTE DE PROYECTO
              </h2>
            </div>

            <Link
              href="/project-assistant?new=1"
              className="mx-2 mb-2 flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium text-accent hover:bg-accent/10"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nueva consulta
            </Link>

            <div className="flex flex-1 flex-col gap-1 overflow-y-auto px-2">
              {showEmptyState && (
                <p className="px-3 py-4 text-sm text-muted-foreground">
                  Todavia no tenes consultas. Inicia una nueva para verla aca.
                </p>
              )}
              {showConversations &&
                projectConversations.map((row) => (
                  <ProjectAssistantConversationItem
                    key={row.id}
                    id={row.id}
                    title={row.title}
                    subtitle={row.subtitle}
                    isSelected={row.id === activeConversationId}
                  />
                ))}
            </div>
          </div>
        </div>
      </aside>
    );
  }

  return (
    <aside
      className={cn(
        "flex h-full w-[309px] shrink-0 flex-col border-r border-border bg-card",
        className
      )}
    >
      <HomeWordmark />

      <div className="px-6 pb-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          TUS MÓDULOS
        </h2>
      </div>

      <AppNav
        items={items}
        activePath={activePath}
        orientation="vertical"
        className="px-3"
      />

      {/* PR4: the "PROYECTOS" section — a SECTION of this sidebar, never a
          third module (§6.3.5). Rendered only once the projects query has
          resolved: `undefined` is the unresolved state, distinct from an empty
          pinned set, and rendering the heading over a not-yet-known list would
          claim "nothing pinned" before knowing. */}
      {pinnedProjects !== undefined && (
        <SidebarPinnedProjects projects={pinnedProjects} />
      )}
    </aside>
  );
}
