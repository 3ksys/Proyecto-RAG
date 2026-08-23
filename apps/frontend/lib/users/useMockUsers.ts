/**
 * useMockUsers.ts — MOCK container hook for the "Usuarios" page (Figma
 * migration ledger D.1).
 *
 * Deliberately shaped like a real data hook (e.g. `lib/api/useSources.ts`)
 * even though it does no fetching today — returning `{ users }` now means
 * swapping this for a real `useUsers()` later is a ONE-LINE change at the
 * page's call site, not a page rewrite. `isLoading`/`error` are intentionally
 * NOT modeled: there is no fetch that could be loading or fail, and inventing
 * a permanently-`false`/permanently-`null` loading/error state would be dead
 * branches with no way to ever exercise them (the same "no dead code" reason
 * `lib/pagination.ts`'s functions stay total instead of throwing on inputs
 * they can already handle).
 */

import { MOCK_USERS } from "@/lib/users/mockUsers";
import type { UserRecord } from "@/types/users";

export function useMockUsers(): { users: UserRecord[] } {
  return { users: MOCK_USERS };
}
