/**
 * admin-screens-subject-gate.test.ts — textual guard: every admin page is wrapped in
 * `AdminSubjectGate`.
 *
 * `frontend-app-shell §las-pantallas-de-administracion-son-solo-del-admin`: the five
 * admin screens —eight page routes— MUST use ONE mechanism, the organism
 * `AdminSubjectGate`, and none of them may gate the route with `canDo(`. Two
 * mechanisms for the same rule diverge over time; this guard is what keeps it one.
 *
 * ANTI-VACUITY. The list is EXACT and every file MUST exist: a glob that matches
 * nothing passes forever, and a page moved or renamed would silently drop out of the
 * scan. A new admin page is added here by hand, on purpose.
 *
 * WHAT THIS PROVES, AND WHAT IT DOES NOT. It asserts the import and the JSX usage, not
 * that the gate wraps EVERY hook of the page — that is proven per page by the
 * "denies a member without requesting …" tests, which count requests.
 */

import { existsSync, readFileSync } from "fs";
import { resolve } from "path";
import { ROOT } from "@/tests/unit/helpers/tsxScan";
import { stripComments } from "@/tests/unit/helpers/stripComments";

const ADMIN_SCREEN_PAGES = [
  "app/(app)/areas/page.tsx",
  "app/(app)/areas/[areaId]/page.tsx",
  "app/(app)/users/page.tsx",
  "app/(app)/roles-permissions/page.tsx",
  "app/(app)/roles-permissions/admin/page.tsx",
  "app/(app)/roles-permissions/area/[areaId]/page.tsx",
  "app/(app)/sources/page.tsx",
  "app/(app)/drive-sync-log/page.tsx",
];

const GATE_IMPORT_RE =
  /import\s*\{[^}]*\bAdminSubjectGate\b[^}]*\}\s*from\s*["']@\/components\/organisms\/AdminSubjectGate["']/;
const GATE_JSX_RE = /<AdminSubjectGate\s*>/;
const CAN_DO_RE = /\bcanDo\s*\(/;

describe("admin screens — one route gate by subject shape", () => {
  it("test_every_admin_screen_page_is_wrapped_in_the_admin_subject_gate", () => {
    expect(ADMIN_SCREEN_PAGES).toHaveLength(8);

    const offenders: string[] = [];
    for (const rel of ADMIN_SCREEN_PAGES) {
      const abs = resolve(ROOT, rel);
      if (!existsSync(abs)) {
        offenders.push(`${rel}: missing (the list is exact; a moved page drops out of the scan)`);
        continue;
      }
      const code = stripComments(readFileSync(abs, "utf-8"));
      if (!GATE_IMPORT_RE.test(code)) {
        offenders.push(`${rel}: does not import AdminSubjectGate from @/components/organisms/AdminSubjectGate`);
      }
      if (!GATE_JSX_RE.test(code)) {
        offenders.push(`${rel}: does not render <AdminSubjectGate>`);
      }
      if (CAN_DO_RE.test(code)) {
        offenders.push(`${rel}: gates with canDo( — the route gate is the subject shape`);
      }
    }

    expect(offenders).toEqual([]);
  });
});
