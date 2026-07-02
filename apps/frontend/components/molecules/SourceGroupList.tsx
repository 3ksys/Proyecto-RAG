/**
 * SourceGroupList.tsx — Pure molecule component.
 *
 * Tasks: T1-10 (implementation), T3-03 (numbered card restyle)
 * Spec: R-CT-01, R-CT-02, R-CT-03, R-CT-04, R-CT-05
 *
 * Renders deduplicated source groups as numbered cards:
 *   - Teal [n] square badge (data-testid="source-number")
 *   - Document title (deriveSourceTitle)
 *   - Metadata: "N fragmentos / 1 fragmento"
 *   - "Fuentes (N)" label above the list
 *   - data-testid="source-group" preserved on each card
 *
 * PURE: no hooks, no store access, no HTTP calls.
 * FROZEN contract: reads only source_url + chunk_index from QuerySource.
 */

import { groupSources } from "@/lib/citations";
import type { QuerySource } from "@/types/api";

interface SourceGroupListProps {
  sources: QuerySource[];
}

/**
 * SourceGroupList — pure molecule.
 * Deduplicates sources by URL and renders numbered citation cards.
 * Empty sources → renders nothing (no label).
 */
export function SourceGroupList({ sources }: SourceGroupListProps) {
  const groups = groupSources(sources);

  if (groups.length === 0) return null;

  return (
    <div className="mt-2 flex flex-col gap-2">
      <span className="text-xs font-medium text-muted-foreground">
        Fuentes ({groups.length})
      </span>
      <div className="flex flex-col gap-2">
        {groups.map((group) => {
          const chunkCount = group.chunks.length;
          const fragmentLabel =
            chunkCount === 1
              ? "1 fragmento"
              : `${chunkCount} fragmentos`;

          return (
            <a
              key={group.source_url}
              data-testid="source-group"
              href={group.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-start gap-3 rounded-lg border border-border bg-card p-3 hover:bg-muted/50 transition-colors"
            >
              {/* Teal numbered badge */}
              <span
                data-testid="source-number"
                className="flex h-6 w-6 shrink-0 items-center justify-center rounded bg-primary text-[11px] font-bold text-primary-foreground"
              >
                {group.index}
              </span>

              {/* Card content */}
              <div className="flex min-w-0 flex-col">
                <span className="truncate text-sm font-medium text-foreground">
                  {group.title}
                </span>
                <span className="mt-0.5 text-xs text-muted-foreground">
                  {fragmentLabel}
                </span>
              </div>
            </a>
          );
        })}
      </div>
    </div>
  );
}
