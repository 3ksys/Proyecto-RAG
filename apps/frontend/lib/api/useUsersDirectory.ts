/**
 * useUsersDirectory.ts — TanStack Query hook for `GET /users/directory`
 * (identity-authz-and-areas, design.md §7 S3b, R10, task 5.9).
 *
 * The recipient picker's data source (`RecipientPickerList.tsx`,
 * `ShareConversationModal.tsx`). Authenticated-only on the backend — no
 * admin permission — so any signed-in caller can resolve share recipients.
 * Response is `{id, display_name, email}` per row, by construction
 * (`UserDirectoryEntry`, `types/api.ts`) — never `role`/`status`/`idp_subject`.
 *
 * `?purpose=share_recipients` IS NOT OPTIONAL, AND OMITTING IT IS A SILENT
 * SECURITY REGRESSION (PR5)
 * ---------------------------------------------------------------------------
 * `conversation-sharing-area-level §el-buscador-de-destinatarios-filtra-server-side`:
 * the recipient search MUST be filtered by the caller's own Area and Nivel IN
 * THE SERVER, and the list of users from other areas and levels MUST NOT travel
 * to the browser — "ni siquiera marcado como no elegible".
 *
 * The backend defaults to the UNFILTERED listing, deliberately: the delta writes
 * the filter as conditional on the recipient-picker use, and two pre-existing
 * scenarios depend on the plain listing still being plain. So the mode has to be
 * ASKED FOR, and this hook is the only caller that asks. Drop the query string
 * and nothing breaks visibly — the picker still shows the right people, because
 * the server would return everybody and the modal would render them; what
 * changes is that the whole org's directory starts arriving in the browser.
 * That is why the assertion on the URL lives in this hook's own test rather than
 * being left to a component test that could not see the difference.
 *
 * NO CLIENT-SIDE ELIGIBILITY FILTER HERE, and that is the other half of the
 * requirement: `response.users` is returned verbatim. A filter here would be a
 * SECOND implementation of "who may receive" — the one that drifts silently,
 * because it keeps the UI looking correct while the payload no longer is.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ListUsersDirectoryResponse, UserDirectoryEntry } from "@/types/api";

/** The server-side recipient filter: `Área = X AND Nivel = Y`, both taken from the caller. */
const SHARE_RECIPIENTS_PATH = "/users/directory?purpose=share_recipients";

export function useUsersDirectory() {
  return useQuery<UserDirectoryEntry[], Error>({
    // The key names the MODE, not just the resource: a plain `["users",
    // "directory"]` would let a future unfiltered reader of the same endpoint
    // hit this cache entry and receive the narrowed list — or the reverse, which
    // is the direction that leaks.
    queryKey: ["users", "directory", "share_recipients"],
    queryFn: async () => {
      const response = await apiClient<ListUsersDirectoryResponse>(SHARE_RECIPIENTS_PATH);
      return response.users;
    },
    staleTime: 60 * 1000,
  });
}
