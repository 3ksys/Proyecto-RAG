/**
 * types/users.ts — Mock-only types for the "Modulo de usuarios" Figma migration
 * (ledger batch D, openspec/metrics/figma-migration-ledger.json — roadmap_batch 5).
 *
 * UNLIKE types/api.ts, this file is deliberately NOT a frozen backend contract:
 * there is no `users.py` router anywhere in `apps/backend/src/mobeats_kb/api/routers/`
 * (verified by listing that directory — no such file exists). Every container in
 * this module is a MOCK by explicit product decision (styles and navigation now,
 * integration later). These types describe the shape the mock data — and a future
 * real hook — are expected to expose; they are not derived from a Pydantic schema.
 * Do not fold these into `types/api.ts` until a real backend contract exists to mirror.
 */

/**
 * Mirrors ONLY the 5 keys `ROLE_LABELS` (`lib/auth/roleLabel.ts`) actually declares
 * — the same 5 roles RBAC / the RLS migration's `_ROLE_CHECK` constrain the DB to.
 *
 * The Figma frame for this screen (943:23503) shows 7 DIFFERENT role names (Admin,
 * Líder de área Loc, Líder de área Producto, Asesor comercial, Consultor, Líder
 * proyecto, PM) that have no counterpart in the implemented model at all — two of
 * them ("Líder de área Loc"/"Líder de área Producto") name a concept the system does
 * not have. Rendering one of those would be a UI promise the authorization layer
 * cannot keep, so the mock data below uses the IMPLEMENTED vocabulary instead. This
 * is a product decision (reconciling the two vocabularies belongs with the unbuilt
 * users backend), not a copy/rename of the design's labels.
 */
export type UserRole = "org_admin" | "project_manager" | "analyst" | "qa" | "viewer";

/**
 * "status usuario backoffice" (ledger D.2, frame 943:23536) — three variants
 * verified directly against the design context dump:
 *   - "active"   -> Activo    (M3 role Success / On-Success)
 *   - "inactive" -> Inactivo  (M3 role Surface Variant bg; see UserStatusPill.tsx
 *                    for why the text role deviates from the frame's literal
 *                    "Outline" choice — that pairing measures ~2.96:1, below even
 *                    the non-text 3:1 floor)
 *   - "pending"  -> Pendiente (M3 role Secondary / On-Secondary)
 */
export type UserStatus = "active" | "inactive" | "pending";

/**
 * One row of the "Usuarios" table (ledger D.1, frame 943:23503).
 *
 * `responsible` has NO backend concept anywhere (there is no users.py at all) — it
 * is a mock-only field standing in for "who is accountable for this backoffice
 * account", invented solely so the "Responsable" filter (verified 2-dropdown shape,
 * see UsersFilterBar.tsx) has more than one real option to switch between. Revisit
 * once a real users backend defines (or rejects) this concept.
 */
export interface UserRecord {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  status: UserStatus;
  responsible: string;
}
