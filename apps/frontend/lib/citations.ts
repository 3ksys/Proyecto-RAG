/**
 * citations.ts — Pure citation helper functions.
 *
 * Tasks: T1-07 (implementation for T1-06 + T1-08 RED tests)
 * Spec: R-CT-01, R-CT-02, R-CT-03, R-CT-04, R-CT-05
 *
 * FROZEN contract: reads ONLY source_url + chunk_index from QuerySource.
 * Title derived client-side from URL basename — NEVER reads title/excerpt/page.
 * NO side effects, NO imports of hooks/stores/HTTP.
 */

import type { QuerySource } from "@/types/api";

/**
 * SourceGroup — result of grouping QuerySources by document.
 * index: 1-based, assigned by first appearance of source_url.
 * title: derived from source_url basename via deriveSourceTitle.
 * chunks: all QuerySource objects with this source_url, in original order.
 */
export interface SourceGroup {
  index: number;
  source_url: string;
  title: string;
  chunks: QuerySource[];
}

/**
 * deriveSourceTitle(url) — Extract a human-readable title from a source URL.
 *
 * Algorithm:
 * 1. Try to parse as URL. On success:
 *    a. Strip query/hash (use pathname only)
 *    b. Get basename (last path segment after decodeURIComponent)
 *    c. If basename is empty → fall back to hostname
 * 2. On parse failure → return url as-is (already a plain string)
 */
export function deriveSourceTitle(url: string): string {
  try {
    const parsed = new URL(url);
    // pathname includes leading slash; strip query (URL already does this)
    const pathname = parsed.pathname;
    const parts = pathname.split("/").filter(Boolean);
    if (parts.length === 0) {
      // Root path "/" or empty → use hostname
      return parsed.hostname || url;
    }
    const raw = parts[parts.length - 1];
    try {
      return decodeURIComponent(raw);
    } catch {
      return raw;
    }
  } catch {
    // Not a valid URL → return as-is
    return url;
  }
}

/**
 * groupSources(sources) — Deduplicate QuerySources by source_url.
 *
 * - Dedup: multiple chunks from the same document collapse into one SourceGroup.
 * - Ordering: groups sorted by first appearance of source_url in the input array.
 * - Index: 1-based, assigned by first appearance.
 * - Empty input → empty output.
 * - FROZEN contract: reads only source_url + chunk_index from each QuerySource.
 */
export function groupSources(sources: QuerySource[]): SourceGroup[] {
  if (sources.length === 0) return [];

  const seen = new Map<string, SourceGroup>();
  const order: string[] = [];

  for (const source of sources) {
    const url = source.source_url;
    if (!seen.has(url)) {
      const index = order.length + 1; // 1-based
      order.push(url);
      seen.set(url, {
        index,
        source_url: url,
        title: deriveSourceTitle(url),
        chunks: [],
      });
    }
    seen.get(url)!.chunks.push({ source_url: source.source_url, chunk_index: source.chunk_index });
  }

  return order.map((url) => seen.get(url)!);
}
