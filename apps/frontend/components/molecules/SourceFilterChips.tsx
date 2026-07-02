/**
 * SourceFilterChips.tsx — Pure molecule component.
 *
 * Tasks: T3-06
 * Spec: two-pane layout — type filter chips for DocumentsSidebar.
 *
 * PURE: no hooks, no store access, no HTTP calls.
 * Props:
 *   availableTypes: SourceType[]          — types present in the current source list
 *   activeType: SourceType | null         — currently active filter (null = "Todos")
 *   onSelect: (t: SourceType | null) => void — called when a chip is clicked
 *
 * Renders: "Todos" chip + one chip per SourceType in availableTypes.
 * "Todos" is active when activeType === null.
 */

import { cn } from "@/lib/utils";
import type { SourceType } from "@/types/api";

// ---------------------------------------------------------------------------
// Label map
// ---------------------------------------------------------------------------

const TYPE_LABELS: Record<SourceType, string> = {
  google_drive: "Google Drive",
  openproject: "OpenProject",
  transcript: "Transcript",
  video: "Video",
  manual: "Manual",
};

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------

interface SourceFilterChipsProps {
  availableTypes: SourceType[];
  activeType: SourceType | null;
  onSelect: (type: SourceType | null) => void;
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

/**
 * SourceFilterChips — pure molecule.
 * Renders "Todos" + one chip per available SourceType.
 */
export function SourceFilterChips({
  availableTypes,
  activeType,
  onSelect,
}: SourceFilterChipsProps) {
  const chipBase =
    "inline-flex items-center rounded-full px-3 py-1 text-xs font-medium transition-colors cursor-pointer border";

  const activeClasses = "bg-primary text-primary-foreground border-primary";
  const inactiveClasses =
    "bg-background text-muted-foreground border-border hover:border-primary/50 hover:text-primary";

  return (
    <div className="flex flex-wrap gap-1.5">
      {/* Todos chip */}
      <button
        type="button"
        aria-pressed={activeType === null}
        data-active={activeType === null ? "true" : "false"}
        onClick={() => onSelect(null)}
        className={cn(chipBase, activeType === null ? activeClasses : inactiveClasses)}
      >
        Todos
      </button>

      {/* One chip per SourceType present in availableTypes */}
      {availableTypes.map((type) => {
        const isActive = activeType === type;
        return (
          <button
            key={type}
            type="button"
            aria-pressed={isActive}
            data-active={isActive ? "true" : "false"}
            onClick={() => onSelect(type)}
            className={cn(chipBase, isActive ? activeClasses : inactiveClasses)}
          >
            {TYPE_LABELS[type]}
          </button>
        );
      })}
    </div>
  );
}
