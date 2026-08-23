/**
 * sourcesFilter.ts — pure client-side filtering for the "Gestion de fuentes"
 * table (Figma migration ledger C.1).
 *
 * `GET /projects/{project_id}/sources` takes no query params beyond the
 * project id in the path (verified against sources.py) — there is no
 * server-side search or status filter to call. Both the name search box and
 * the "Estado" dropdown therefore filter the already-fetched list in memory.
 * The "Proyecto" dropdown is NOT handled here: it switches the ACTIVE
 * project (a real project_id change, refetching a whole new list), not a
 * filter over the current one — see SourcesFilterBar.tsx.
 */

import type { SourceSummary, SourceStatus } from "@/types/api";

export function filterSourcesBySearchAndStatus(
  sources: SourceSummary[],
  searchTerm: string,
  statusFilter: SourceStatus | "all"
): SourceSummary[] {
  const normalizedSearch = searchTerm.trim().toLowerCase();

  return sources.filter((source) => {
    const matchesSearch =
      normalizedSearch === "" || source.name.toLowerCase().includes(normalizedSearch);
    const matchesStatus = statusFilter === "all" || source.status === statusFilter;
    return matchesSearch && matchesStatus;
  });
}
