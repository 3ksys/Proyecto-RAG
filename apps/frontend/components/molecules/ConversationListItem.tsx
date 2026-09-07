/**
 * ConversationListItem.tsx — Pure molecule component.
 *
 * Renders a single conversation row for the sidebar's `tipo=Agente de Soporte`
 * variant (`AppSidebarClient.tsx`, figma-conversation-chrome slice a, unit 7): a
 * link to `/chat/{id}` showing the conversation's title truncated to exactly one
 * line, with a selected-state treatment for the row matching the active route's
 * conversation id. Pure — no hooks, no store reads, no HTTP calls; the caller
 * supplies `isSelected` already resolved (mirrors `AppNav`'s own purity boundary).
 *
 * Selected state reuses `AppNav`'s existing active pair (`bg-accent/20
 * text-foreground`, `AppNav.tsx`) composited over the sidebar's own `bg-card`
 * (`AppSidebar.tsx`) — the same composite already pinned by the live contrast
 * test (`frontend-design-system` spec,
 * `test_appnav_active_state_composited_pair_meets_contrast_ratio`,
 * `token-contrast.test.ts`). No new token, no new contrast case is introduced
 * here. Unlike `AppNav`, each row's id is unique, so there is no aria-current
 * exclusivity ambiguity to resolve — `isSelected` maps directly to
 * `aria-current="page"`.
 *
 * `title` renders VERBATIM, including the backend's literal fallback string
 * ("Untitled conversation", `conversation_title.py:57`, emitted when the first
 * question was blank or whitespace-only). This is a DECLARED DEVIATION
 * (conversation-title-fallback-renders-verbatim-english-declared-deviation), not
 * an oversight: this component cannot import a Python constant, so re-coining a
 * Spanish translation client-side (matching the exact string, then swapping in
 * Spanish copy) would look correct today and then fail silently the moment the
 * backend constant changes — a string-equality coupling no compiler or test
 * enforces. Rendering verbatim keeps one source of truth.
 *
 * Spec requirement: sidebar-agente-de-soporte-variant-renders-conversation-list,
 * conversation-title-fallback-renders-verbatim-english-declared-deviation
 *
 * F.25 (conversation chevron/kebab menu): `ConversationListItemClient.tsx` now
 * renders this component plus an absolutely-positioned kebab trigger overlaid on
 * its right edge, both siblings inside one shared `relative` wrapper — so the
 * Link's own full-width box and selected/hover treatment above stay UNCHANGED
 * (still asserted by `ConversationListItem.test.tsx` exactly as before). The
 * ONLY change for that consumer is `pr-8` below, reserving room so a long,
 * truncated title's ellipsis never sits under the overlaid button.
 *
 * B2 (`chat-query §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve`):
 * an area-label subtitle, rendered as a SIBLING of the `Link` rather than
 * nested inside it. Nesting it in the anchor would widen the link's accessible
 * name/`textContent` to include the subtitle, breaking every existing
 * `getByRole("link", { name: title })` assertion across this codebase — a
 * sibling keeps the Link's own name exactly `title`, unchanged.
 */

import Link from "next/link";
import { cn } from "@/lib/utils";

interface ConversationListItemProps {
  /** Conversation id — used both as the route target and the selection key. */
  id: string;
  /** Rendered verbatim, including the backend's literal fallback string. */
  title: string;
  /** Whether this row's id matches the active route's conversation id. */
  isSelected: boolean;
  /**
   * The row's own scope kind, straight from `Conversation.scope_kind`. Drives
   * the area-label render rule TOTALLY: `"general"` always renders the literal
   * `General` (never `Todas` — the Figma frame is outdated, §6.2 fixed the
   * name), `"area"` renders `areaName` verbatim. REQUIRED, not optional: the
   * rule has no "unknown" branch.
   */
  scopeKind: "general" | "area";
  /**
   * The row's resolved area name, straight from `Conversation.area_name`.
   * `string | null`, NEVER derived from `project_id` or from the client's
   * active project — that would be the lying row this requirement rejects.
   * Read ONLY when `scopeKind === "area"`; ignored for `"general"` (where the
   * label is always the literal `General`, even if this happened to be set).
   */
  areaName: string | null;
}

export function ConversationListItem({
  id,
  title,
  isSelected,
  scopeKind,
  areaName,
}: ConversationListItemProps) {
  const areaLabel = scopeKind === "general" ? "General" : areaName;
  return (
    <div className="w-full">
      <Link
        href={`/chat/${id}`}
        aria-current={isSelected ? "page" : undefined}
        className={cn(
          "block w-full truncate rounded-md px-3 py-2 pr-8 text-left text-sm",
          isSelected
            ? "bg-accent/20 text-foreground font-semibold"
            : "text-nav-foreground/70 hover:text-foreground hover:bg-accent/10"
        )}
      >
        {title}
      </Link>
      <p className="truncate px-3 text-xs text-nav-foreground/50">{areaLabel}</p>
    </div>
  );
}
