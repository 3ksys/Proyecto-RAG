/**
 * SourceGroupList.tsx — Pure molecule component.
 *
 * Tasks: T1-10 (implementation), T3-03 (numbered card restyle), Fase 6 (WU-7a) task 6.3,
 *        fragmentos-en-panel-de-fuentes 1.12
 * Spec: R-CT-01, R-CT-02, R-CT-03, R-CT-04, R-CT-05,
 *       source-drawer-card-exposes-rest-and-hover-focus-states,
 *       el-panel-muestra-el-texto-de-cada-fragmento,
 *       panel-de-fuentes-contrato-visual-del-rebrand
 *
 * Renders deduplicated source groups as numbered cards:
 *   - Circular badge (data-testid="source-number"), `bg-on-secondary-container` /
 *     `text-accent-foreground` (design.md Decision 2 row 1 — Supuesto A: the exact
 *     badge colour is an unresolved reading of `1873:18782`, `On Secondary Container`
 *     #c7e1f1 vs `--accent` #9fcbf2 — this batch keeps the row-1 landed choice, does
 *     NOT re-resolve it)
 *   - Document title (deriveSourceTitle), clamped to 2 lines (`line-clamp-2`)
 *   - Metadata: "N fragmentos / 1 fragmento" (`text-label-sm`)
 *   - The text of each fragment, in order of appearance, clamped to 3 lines with an
 *     independent "Ver más"/"Ver menos" toggle (`aria-expanded`/`aria-controls`). A
 *     fragment without `text` (a turn persisted before the field existed) shows the
 *     fixed fallback copy and no toggle. The text is a React text node: never
 *     `dangerouslySetInnerHTML`, never markdown.
 *   - The card is NOT a link: `source_url` is a file name, not a navigable URL, so the
 *     old `<a target="_blank">` and its `ExternalLink` icon pointed nowhere and are gone.
 *   - "Fuentes (N)" label above the list — additive `showHeading` lets a caller that
 *     already shows its own "Fuentes" heading (`SourcesDrawer`, Fase 6) skip the
 *     duplicate text; every existing consumer keeps the label (default `true`)
 *   - data-testid="source-group" preserved on each card
 *
 * Rest / hover-focus pair (design.md Decision 4, Supuesto B — the Default/`Property
 * 1=Variant2` pair is read as reposo/hover-focus in this batch because #2a's drawer
 * always has complete, non-latent data: no model-driven state exists that could set a
 * third `dimmed` condition, and design.md explicitly REJECTED a `dimmed` prop for this
 * reason — it would have zero consumers, i.e. a dead prop. That reading stays an open
 * assumption, not resolved here; see apply-progress.md):
 *   - rest: visible border, dimmed text, no solid fill
 *   - hover/focus: solid `bg-card` fill, legible `text-foreground`
 * The card carries `data-source-index` and `tabIndex={-1}` so `SourcesDrawer` can scroll
 * to and focus the group a citation chip points at, without the card entering the tab
 * order (la-cita-inline-abre-el-panel-en-su-grupo).
 * Hover is JS-driven (`onMouseEnter`/`onMouseLeave`), not Tailwind's `hover:` pseudo-
 * class alone — jsdom has no layout engine and does not simulate `:hover` from pointer
 * events, so a CSS-only implementation would be untestable (tasks.md 6.1). Focus is
 * focus WITHIN the card (React's bubbling `onFocus`/`onBlur`): the card itself never
 * enters the tab order, its "Ver más" controls do.
 *
 * PURE: no hooks beyond local per-card hover/focus/expansion UI state, no store
 * access, no HTTP calls.
 */

import { useId, useState, type FocusEvent } from "react";
import { groupSources, type SourceGroup } from "@/lib/citations";
import type { QuerySource } from "@/types/api";
import { cn } from "@/lib/utils";

/** Shown for a fragment of a turn persisted before `text` existed (no backfill). */
export const LEGACY_FRAGMENT_COPY = "Texto no disponible para respuestas anteriores";

interface SourceGroupListProps {
  sources: QuerySource[];
  /**
   * Set to `false` when the caller already renders its own "Fuentes" heading
   * (`SourcesDrawer`'s `SheetTitle`) to avoid repeating the count label right below it.
   * Real consumer: `SourcesDrawer` (Fase 6/WU-7a). Default `true` keeps every other
   * consumer's DOM unchanged.
   */
  showHeading?: boolean;
}

function FragmentText({ id, text }: { id: string; text: string }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="flex flex-col items-start gap-0.5">
      <p
        id={id}
        data-testid="source-fragment-text"
        className={cn(
          "whitespace-pre-line break-words text-body-sm",
          !expanded && "line-clamp-3"
        )}
      >
        {text}
      </p>
      <button
        type="button"
        aria-expanded={expanded}
        aria-controls={id}
        onClick={() => setExpanded((value) => !value)}
        className="rounded-sm text-label-sm text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {expanded ? "Ver menos" : "Ver más"}
      </button>
    </div>
  );
}

function SourceCard({ group }: { group: SourceGroup }) {
  const [isHovered, setIsHovered] = useState(false);
  const [isFocused, setIsFocused] = useState(false);
  const isActive = isHovered || isFocused;
  const fragmentIdPrefix = useId();

  const chunkCount = group.chunks.length;
  const fragmentLabel =
    chunkCount === 1 ? "1 fragmento" : `${chunkCount} fragmentos`;

  // Focus moving between two controls of the SAME card must not flash it to rest.
  const handleBlur = (event: FocusEvent<HTMLDivElement>) => {
    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
      setIsFocused(false);
    }
  };

  return (
    <div
      data-testid="source-group"
      // The drawer's `focusGroup` finds a group by this index (the badge number) and
      // focuses it programmatically; -1 keeps the card itself out of the tab order.
      data-source-index={group.index}
      tabIndex={-1}
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
      onFocus={() => setIsFocused(true)}
      onBlur={handleBlur}
      className={cn(
        "flex items-start gap-2.5 rounded-lg border py-2 pl-2 pr-4 transition-colors",
        isActive
          ? "border-transparent bg-card text-foreground"
          : "border-input bg-transparent text-muted-foreground"
      )}
    >
      {/* Numbered badge — always visible in both states (see Supuesto B above) */}
      <span
        data-testid="source-number"
        className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-on-secondary-container text-[11px] font-bold text-accent-foreground"
      >
        {group.index}
      </span>

      {/* Card content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <span
          className={cn(
            "line-clamp-2 text-body-md",
            isActive ? "text-foreground" : "text-muted-foreground"
          )}
        >
          {group.title}
        </span>
        <span className="mt-0.5 text-body-sm text-muted-foreground">
          {fragmentLabel}
        </span>

        {/* divs, not ul/li: the bubble's markdown owns every list element in it */}
        <div className="mt-2 flex flex-col gap-2">
          {group.chunks.map((chunk, position) =>
            typeof chunk.text === "string" ? (
              <FragmentText
                key={position}
                id={`${fragmentIdPrefix}-fragment-${position}`}
                text={chunk.text}
              />
            ) : (
              <p key={position} className="text-body-sm italic text-muted-foreground">
                {LEGACY_FRAGMENT_COPY}
              </p>
            )
          )}
        </div>
      </div>
    </div>
  );
}

/**
 * SourceGroupList — pure molecule.
 * Deduplicates sources by URL and renders numbered citation cards.
 * Empty sources → renders nothing (no label).
 */
export function SourceGroupList({ sources, showHeading = true }: SourceGroupListProps) {
  const groups = groupSources(sources);

  if (groups.length === 0) return null;

  return (
    <div className="mt-2 flex flex-col gap-2">
      {showHeading && (
        <span className="text-xs font-medium text-muted-foreground">
          Fuentes ({groups.length})
        </span>
      )}
      <div className="flex flex-col gap-2">
        {groups.map((group) => (
          <SourceCard key={group.source_url} group={group} />
        ))}
      </div>
    </div>
  );
}
