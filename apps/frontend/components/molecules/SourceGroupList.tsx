/**
 * SourceGroupList.tsx — Pure molecule component.
 *
 * Tasks: T1-10 (implementation for T1-09 RED tests)
 * Spec: R-CT-01, R-CT-02, R-CT-03, R-CT-04, R-CT-05
 *
 * Renders deduplicated source groups with 1-based index numbers and a
 * "Fuentes (N)" label. Uses groupSources() from lib/citations.ts.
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
 * Deduplicates sources by URL and renders numbered citation groups.
 * Empty sources → renders nothing (no label).
 */
export function SourceGroupList({ sources }: SourceGroupListProps) {
  const groups = groupSources(sources);

  if (groups.length === 0) return null;

  return (
    <div className="mt-2 flex flex-col gap-1">
      <span className="text-xs font-medium text-muted-foreground">
        Fuentes ({groups.length})
      </span>
      <div className="flex flex-wrap gap-2">
        {groups.map((group) => (
          <a
            key={group.source_url}
            data-testid="source-group"
            href={group.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 rounded-md bg-primary/10 px-2 py-0.5 text-xs text-primary hover:bg-primary/20 transition-colors"
          >
            <span className="font-mono font-medium">[{group.index}]</span>
            <span className="max-w-[200px] truncate">{group.title}</span>
          </a>
        ))}
      </div>
    </div>
  );
}
