/**
 * useSupportedFormats — TanStack Query hook for
 * GET /projects/{project_id}/sources/formats.
 *
 * Mirrors useSources/useProjects exactly:
 *   - queryKey: ['supported-formats', projectId] — scoped per project
 *   - enabled: !!projectId — disabled when no project selected
 *   - staleTime: 5 minutes — the registry rarely changes
 *
 * This is the ONLY source of truth for the manual-upload content_type
 * selector — never hardcode a MIME list in frontend source (frozen decision
 * 4; spec text-parsers §registry-enumeration-is-the-single-source-of-truth).
 *
 * Architectural boundary: components MUST NOT import lib/api/client.ts
 * directly — they use this hook via its React interface. This hook MUST NOT
 * import lib/auth/ directly (token is attached by client.ts).
 *
 * Spec requirement: use-supported-formats-query
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { SupportedFormatsResponse } from "@/types/api";

/**
 * useSupportedFormats — fetches the registry-backed list of supported upload
 * formats plus the size cap for a project.
 *
 * @param projectId - The project UUID to query. Pass null/undefined to disable.
 * @returns TanStack Query result with data typed as SupportedFormatsResponse.
 */
export function useSupportedFormats(projectId: string | null | undefined) {
  return useQuery<SupportedFormatsResponse, Error>({
    queryKey: ["supported-formats", projectId],
    queryFn: () =>
      apiClient<SupportedFormatsResponse>(`/projects/${projectId}/sources/formats`),
    enabled: !!projectId,
    staleTime: 5 * 60 * 1000,
  });
}
