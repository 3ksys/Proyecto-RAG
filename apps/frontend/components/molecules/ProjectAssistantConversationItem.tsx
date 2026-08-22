/**
 * ProjectAssistantConversationItem.tsx — Pure molecule component.
 *
 * B.6 (figma-migration-ledger.json, batch B "Asistente de Proyecto"): the row for
 * the sidebar's `tipo=Asistente de Proyecto` variant (`AppSidebar.tsx`,
 * `1868:17219`). Mirrors `ConversationListItem.tsx`'s exact shape (link to the
 * conversation route, one-line truncated title, selected-state pair reusing
 * `AppNav`'s existing `bg-accent/20 text-foreground` composite already pinned by
 * `token-contrast.test.ts`) plus ONE addition confirmed by screenshot as real,
 * non-cosmetic work: a per-row project subtitle (e.g. "Ripio", "Tienda Nube") —
 * neither `ConversationListItem` nor the `tipo=Agente de Soporte` sidebar has this,
 * because that module's conversations are not each tied to a distinct project the
 * way this module's are.
 *
 * Pure — no hooks, no store reads, no HTTP calls; the caller supplies `isSelected`
 * and `subtitle` already resolved, matching `ConversationListItem`'s own purity
 * boundary. No new CSS token: every class below is an existing Tailwind utility
 * already backed by `app/globals.css` (token-ledger.test.ts).
 *
 * Spec: none yet — see this batch's apply-progress note on artifact availability.
 */

import Link from "next/link";
import { cn } from "@/lib/utils";

interface ProjectAssistantConversationItemProps {
  /** Conversation id — used both as the route target and the selection key. */
  id: string;
  /** Rendered verbatim, truncated to one line. */
  title: string;
  /** The project this conversation belongs to (e.g. "Ripio"). */
  subtitle: string;
  /** Whether this row's id matches the active route's conversation id. */
  isSelected: boolean;
}

export function ProjectAssistantConversationItem({
  id,
  title,
  subtitle,
  isSelected,
}: ProjectAssistantConversationItemProps) {
  return (
    <Link
      href={`/project-assistant/${id}`}
      aria-current={isSelected ? "page" : undefined}
      className={cn(
        "block w-full rounded-md px-3 py-2 text-left text-sm",
        isSelected
          ? "bg-accent/20 text-foreground font-semibold"
          : "text-nav-foreground/70 hover:text-foreground hover:bg-accent/10"
      )}
    >
      <span className="block truncate">{title}</span>
      <span className="block truncate text-xs text-muted-foreground">
        {subtitle}
      </span>
    </Link>
  );
}
