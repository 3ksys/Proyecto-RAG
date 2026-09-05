/**
 * personalProjects.ts — the two pure selectors over a personal-project list.
 *
 * Pure and OUTSIDE the hook on purpose. Both properties they encode are
 * properties of the DATA, so they are testable without a query client, a
 * provider or a render — the same split `lib/sourcesSort.ts` and
 * `lib/pagination.ts` already follow in this repo.
 *
 * Spec requirement: personal-projects
 *   §el-orden-de-la-lista-viaja-en-la-respuesta
 *   §fijar-proyecto-es-personal-y-observable
 */

import type { PersonalProject } from "@/types/api";

/**
 * The list, most recently updated first.
 *
 * The server already returns this order (`ORDER BY updated_at DESC`), and
 * re-deriving it here is NOT redundancy — it is the requirement:
 *
 *   *"El campo que sostiene ese orden MUST viajar en la respuesta de la API.
 *   Un orden que el cliente no puede reproducir con los datos recibidos MUST
 *   NOT considerarse implementado."*
 *
 * A client that renders whatever sequence arrived cannot tell a correct order
 * from a lost one, which is exactly how this repo once shipped a list ordered
 * by a `created_at DESC` that never left the server. Reproducing it here makes
 * the payload's ordering field load-bearing: delete `updated_at` from the
 * projection and the client's own order changes.
 *
 * Non-mutating (`slice()` first): the caller's array is usually the query
 * cache's own object, and sorting it in place mutates cached state.
 */
export function byMostRecentlyUpdated(
  projects: readonly PersonalProject[]
): PersonalProject[] {
  return projects
    .slice()
    .sort(
      (a, b) =>
        new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
    );
}

/**
 * The pinned subset — a FILTER over the same list, never a second request.
 *
 * *"Un proyecto fijado MUST aparecer en el sidebar; uno no fijado MUST NOT."*
 *
 * One source for both surfaces. A dedicated "pinned" endpoint (or a second
 * query key) would give the sidebar and the projects screen two lists that can
 * disagree, and the visible symptom of the disagreement — a project pinned in
 * one place and not the other — would look like a backend bug.
 *
 * It deliberately does NOT sort. §7.4 puts the ordering criterion BETWEEN
 * pinned projects out of scope and forbids inventing one in apply, so the only
 * honest order is the caller's.
 */
export function pinnedOnly(
  projects: readonly PersonalProject[]
): PersonalProject[] {
  return projects.filter((project) => project.pinned);
}
