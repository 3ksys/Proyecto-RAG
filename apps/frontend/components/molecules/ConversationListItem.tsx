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
 * Spec requirement: sidebar-consultas-shell,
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
 *
 * rebrand-tekiio-ui B8: the General row reads `Todas` (user decision, 2026-10-01 —
 * the chat UI follows Figma, deliberately departing from the requirements doc §6.5.5),
 * through the SAME catalogue key as the "Área de consulta" selector
 * (`chat.scope.all`), so the history and the selector cannot name one scope two ways.
 * Reading the catalogue makes this the one hook the molecule calls; it still reads no
 * store and fetches nothing.
 *
 * consulta-multi-area-coleccion (P7, Q3): the row's scope is General or an ordered
 * selection of area entries, and the label comes from `scopeLabel` — the SAME pure
 * function the "Área de consulta" selector uses — over the row's own `scope_kind` +
 * `scope_entries` (area names resolved server-side; zero requests). Two or more entries
 * read `Primera + N`, and the meta line's `title` tooltip lists every entry, one per
 * line. A row with `access_state: "blocked"` keeps its ORIGINAL title and appends the
 * marker `(Conversación no disponible)`; the marker is presentation only — it never
 * travels, is never persisted, and the rename flow starts from the original title.
 */

import Link from "next/link";
import { chatNavigationIntentStore } from "@/stores/chatNavigationIntentStore";
import { useTranslations } from "next-intl";
import { cn } from "@/lib/utils";
import { labelScopeFromRow, scopeEntryLabels, scopeLabel } from "@/lib/chat/querySelection";
import { useScopeLabelCatalog } from "@/lib/chat/useScopeLabelCatalog";
import type { AccessState, ConversationScopeEntry, ScopeKind } from "@/types/api";

interface ConversationListItemProps {
  /** Conversation id — used both as the route target and the selection key. */
  id: string;
  /** Rendered verbatim, including the backend's literal fallback string. */
  title: string;
  /** Whether this row's id matches the active route's conversation id. */
  isSelected: boolean;
  /**
   * The row's own scope kind, straight from `Conversation.scope_kind`. Drives the
   * label TOTALLY: `"general"` always renders `Todas` (`chat.scope.all`; never
   * `General`). REQUIRED, not optional: the rule has no "unknown" branch.
   */
  scopeKind: ScopeKind;
  /**
   * The row's entries, straight from `Conversation.scope_entries`, in persisted
   * order, `[]` for General. NEVER derived from `project_id` or from the client's
   * active project — that would be the lying row this requirement rejects.
   */
  scopeEntries: ConversationScopeEntry[];
  /** `Conversation.access_state`; only `"blocked"` adds the marker. */
  accessState: AccessState;
}

export function ConversationListItem({
  id,
  title,
  isSelected,
  scopeKind,
  scopeEntries,
  accessState,
}: ConversationListItemProps) {
  const tHistory = useTranslations("chat.history");
  const labels = useScopeLabelCatalog();
  const scope = labelScopeFromRow(scopeKind, scopeEntries);
  const areaLabel = scopeLabel(scope, labels);
  // The full detail only when the label abbreviates it (`Primera + N`).
  const tooltip = scopeEntries.length > 1 ? scopeEntryLabels(scope, labels).join("\n") : undefined;
  const isBlocked = accessState === "blocked";
  return (
    <div className="w-full">
      <Link
        href={`/chat/${id}`}
        // streaming-e-hilo-de-conversacion: a click on the conversation already on
        // screen changes no route, so the intent is announced for the panel to abort
        // the answer still streaming (chat-query
        // §nueva-consulta-y-desmontaje-abortan-el-stream-en-vuelo).
        onClick={() => chatNavigationIntentStore.getState().reopen(id)}
        aria-current={isSelected ? "page" : undefined}
        className={cn(
          // rebrand-tekiio-ui: 14 Medium (label-lg) in On Surface Variant; the
          // selected pair is unchanged (AppNav's composited active pair).
          "block w-full truncate rounded-md px-3 py-2 pr-8 text-left text-label-lg",
          isSelected
            ? "bg-accent/20 text-foreground font-semibold"
            : "text-muted-foreground hover:text-foreground hover:bg-accent/10"
        )}
      >
        {isBlocked ? `${title} ${tHistory("blockedMarker")}` : title}
      </Link>
      {/* Meta line: 12 Regular (body-sm) in Outline. */}
      <p className="truncate px-3 text-body-sm text-input" title={tooltip}>
        {areaLabel}
      </p>
    </div>
  );
}
