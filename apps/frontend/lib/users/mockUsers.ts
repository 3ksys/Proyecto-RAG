/**
 * mockUsers.ts — fixed MOCK data for the "Usuarios" table (Figma migration
 * ledger D.1, frame 943:23503, openspec/metrics/figma-migration-ledger.json
 * batch D). No fetch, no mutation — mirrors `ProjectAssistantPanel.tsx`'s own
 * `MOCK_SOURCES` contract, standing in for a real users backend that does not
 * exist yet (no `users.py` router anywhere in the backend).
 *
 * 7 rows, matching the design frame's own row count. Two fields are
 * DELIBERATELY NOT copied verbatim from the design:
 *
 *   - `name`/`email`: the Figma frame repeats the IDENTICAL placeholder text
 *     ("Nombre Apellido" / "correo@tekiio.com") on every one of its 7 rows —
 *     that is Figma's own sampling filler, not real design content to
 *     preserve. Copying it verbatim would render 7 visually-identical rows,
 *     which is worse mock data than the varied, clearly-fictional names
 *     below (same "@tekiio.com" domain, kept faithful to the source).
 *   - `role`: uses the 5-role IMPLEMENTED vocabulary (`types/users.ts`
 *     `UserRole`, sourced from `ROLE_LABELS` in `lib/auth/roleLabel.ts`), NOT
 *     the design's 7 role names — see `types/users.ts`'s module docstring for
 *     why.
 *
 * `status` DOES preserve the verified design distribution exactly: 4 rows
 * Activo, 2 Inactivo, 1 Pendiente (ledger D.2's three variants, all
 * exercised by this fixture) — see `UserStatusPill.tsx`.
 *
 * `responsible` has no backend concept at all (see `types/users.ts`) — 3
 * distinct mock values, so the "Responsable" filter has more than one real
 * option. Deliberately DISJOINT from every `name` value above: an earlier
 * revision reused two of the 7 users' own names as `responsible` values for
 * OTHER rows, which rendered the exact same string twice (once as a table
 * row's name, once as a "Responsable" dropdown option) — `users-page.test.tsx`
 * caught the resulting "multiple elements" failure. Using distinct
 * supervisor-only names removes the ambiguity instead of scoping every query.
 */

import type { UserRecord } from "@/types/users";

export const MOCK_USERS: UserRecord[] = [
  {
    id: "user-1",
    name: "Sofía Ramírez",
    email: "sofia.ramirez@tekiio.com",
    role: "org_admin",
    status: "active",
    responsible: "Equipo Fundador",
  },
  {
    id: "user-2",
    name: "Martín Gómez",
    email: "martin.gomez@tekiio.com",
    role: "project_manager",
    status: "active",
    responsible: "Ana Belén Ríos",
  },
  {
    id: "user-3",
    name: "Lucía Fernández",
    email: "lucia.fernandez@tekiio.com",
    role: "analyst",
    status: "active",
    responsible: "Franco Medina",
  },
  {
    id: "user-4",
    name: "Diego Torres",
    email: "diego.torres@tekiio.com",
    role: "qa",
    status: "inactive",
    responsible: "Franco Medina",
  },
  {
    id: "user-5",
    name: "Valentina Ortiz",
    email: "valentina.ortiz@tekiio.com",
    role: "viewer",
    status: "active",
    responsible: "Ana Belén Ríos",
  },
  {
    id: "user-6",
    name: "Nicolás Herrera",
    email: "nicolas.herrera@tekiio.com",
    role: "org_admin",
    status: "inactive",
    responsible: "Equipo Fundador",
  },
  {
    id: "user-7",
    name: "Camila Sosa",
    email: "camila.sosa@tekiio.com",
    role: "project_manager",
    status: "pending",
    responsible: "Ana Belén Ríos",
  },
];

/** Deduplicated, sorted "Responsable" values — the filter dropdown's options. */
export const MOCK_RESPONSIBLE_OPTIONS: string[] = Array.from(
  new Set(MOCK_USERS.map((user) => user.responsible))
).sort();
