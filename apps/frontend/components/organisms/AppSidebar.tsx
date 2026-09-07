/**
 * AppSidebar.tsx — Pure `sidebar-consultas` structural organism.
 *
 * Renders one of two variants, selected by the caller (`AppSidebarClient`, which
 * reads `usePathname()`):
 *
 *   - `tipo=inicio` (default, Figma `1080:21062`, 309x916, REDESIGNED by Bloque C
 *     of `areas-niveles-proyectos-mvp1`): wordmark + `+ Nueva consulta` + a
 *     `Proyectos` link + a PROYECTOS section (pinned personal projects) + a
 *     CONSULTAS section (the person-scoped conversation history, same origin as
 *     `agente-de-soporte`'s list). Retires the OLD `tipo=inicio` entirely — a
 *     "TUS MÓDULOS" header + one `AppNav` entry per visible module — which the
 *     Figma V2 replaced (`sidebar-consultas-shell`, modificado por Bloque C). Sin
 *     filtro de rol: ningún destino de backoffice vive acá, sigue siendo
 *     responsabilidad del menú de usuario.
 *
 *   - `tipo=agente-de-soporte` (Figma `1873:18636`/`1080:21062`, figma-conversation-
 *     chrome slice a, unit 7, UNTOUCHED by Bloque C): an icon rail — the SAME
 *     module registry and `AppNav` active-match logic — a vertical separator, and
 *     a panel ("AGENTE DE SOPORTE" section header; a "Nueva consulta" control
 *     linking to `/chat?new=1`; the conversation list). `project-assistant` has
 *     its own route (`lib/navigation/modules.ts`), so the rail's two icons never
 *     collide on `aria-current` (chat-module-rail-double-highlight-declared-
 *     deviation, resolved by B.7).
 *
 * RETIRED (Bloque C, C.4): `tipo=asistente-de-proyecto` (Figma `1868:17219`,
 * figma-migration-ledger.json batch B, item B.6) — that frame is DELETED in the
 * Figma V2 file. `/project-assistant` now renders the SAME redesigned `inicio`
 * shell as every other non-`/chat` route; `ProjectAssistantConversationItem.tsx`
 * (its only consumer besides its own test) is deleted alongside it.
 *
 * Pure — module-visibility filtering (`visibleModules`, `agente-de-soporte` only)
 * and the conversation list's three load states (unresolved session / loading /
 * resolved-and-empty) are computed in `AppSidebarClient`, the same purity split
 * `AppTopBar`/`AppTopBarClient` follow.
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
import { SidebarPinnedProjects } from "@/components/molecules/SidebarPinnedProjects";
import { cn } from "@/lib/utils";
import type { Conversation, PersonalProject } from "@/types/api";

interface AppSidebarProps {
  items: NavItem[];
  activePath: string;
  className?: string;
  /** Structural variant to render. Defaults to "inicio" — todays exact behavior. */
  variant?: "inicio" | "agente-de-soporte";
  /**
   * The person-scoped conversation history. Consumed by BOTH `inicio` (CONSULTAS
   * section) and `agente-de-soporte` (its own panel) — same origin, same three-
   * state gating, since Bloque C.
   */
  conversations?: Conversation[];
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

  // Default variant: "inicio" — REDESIGNED (Bloque C, `sidebar-consultas-shell`).
  // Same three-state gating as `agente-de-soporte`'s CONSULTAS panel (same list,
  // same origin, no project filter): a resolved-and-empty list and an unresolved
  // session must not render identically.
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

      <Link
        href="/chat?new=1"
        className="mx-4 mb-2 flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium text-accent hover:bg-accent/10"
      >
        <Plus className="h-4 w-4" aria-hidden="true" />
        Nueva consulta
      </Link>

      <Link
        href="/projects"
        className="mx-4 mb-4 flex items-center rounded-md px-3 py-2 text-sm font-medium text-nav-foreground hover:bg-accent/10 hover:text-foreground"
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
          <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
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
              // NOTE (PR6-C, gap declared and reported, not resolved silently): the
              // Figma V2 CONSULTAS row carries an area-subtitle per row
              // (`sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve`,
              // `chat-query` spec). That requirement's own data contract does not
              // exist yet on EITHER side of the wire — `Conversation`
              // (`types/api.ts`) has no `scope_kind`/`area_id`/`area_name`, and
              // `ListConversationsResponse` (`api/schemas/conversations.py`) does not
              // project `area_name` either (verified by grep, both empty). This was
              // already declared as undelivered debt in tasks.md ("Fase 4f — lo que
              // quedo ESPECIFICADO y SIN IMPLEMENTAR") before this cluster started.
              // Rendering the row WITHOUT a subtitle here is the honest placeholder;
              // inventing one from `claims.area_access` would violate the
              // requirement's own MUST ("la etiqueta MUST derivarse de los campos de
              // la propia fila").
              <ConversationListItemClient
                key={conversation.id}
                id={conversation.id}
                title={conversation.title}
                isSelected={conversation.id === activeConversationId}
                projectId={conversation.project_id}
              />
            ))}
        </div>
      </div>
    </aside>
  );
}
