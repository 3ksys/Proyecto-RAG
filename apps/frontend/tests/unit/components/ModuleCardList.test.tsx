/**
 * ModuleCardList.test.tsx — Strict TDD (RED first). Fase 7 (WU-7), task 7.4.
 * Test names corrected in the sdd-verify corrective batch (see apply-progress.md,
 * Task D) — see note below.
 *
 * Pure molecule: renders one `ModuleCard` per module in `modules`. Module-visibility
 * filtering (`visibleModules`, role-scoped) is `HomeClient`'s job — this component
 * only renders whatever list it is given, the same purity boundary `AppSidebar`
 * already establishes for its own nav list (`tests/unit/AppSidebar.test.tsx`).
 *
 * These two tests exercise ONLY pure rendering of a fixed `modules` prop — no claims,
 * no session, no role. They do NOT verify `module-visibility-role-scoped` (that
 * requirement's role-filtering scenarios are verified by
 * `tests/unit/lib/navigation/modules.test.ts` and
 * `tests/unit/components/HomeClient.test.tsx`, per `specs/frontend-home/spec.md`).
 * They previously carried `test_*` names copied from that spec's scenarios, which
 * falsely implied role coverage this file never exercised — renamed here to describe
 * what the test bodies actually assert.
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { Headset, FileText } from "lucide-react";
import { ModuleCardList } from "@/components/molecules/ModuleCardList";
import type { AppModule } from "@/lib/navigation/modules";

const BOTH_MODULES: AppModule[] = [
  {
    id: "support-agent",
    label: "Agente de Soporte",
    description: "Consultá la documentación oficial de NetSuite",
    href: "/chat",
    icon: Headset,
    requires: "READ",
  },
  {
    id: "project-assistant",
    label: "Asistente de Proyecto",
    description: "Consultá la información específica de proyectos",
    href: "/chat",
    icon: FileText,
    requires: "READ",
  },
];

describe("ModuleCardList", () => {
  // Pure rendering: given a fixed 2-module list, renders one link card per module.
  // Renamed from `test_all_prd_roles_see_both_batch_one_module_cards` — that name
  // claimed role coverage this test never exercised (no claims, no session, a
  // hardcoded array). Role-scoped visibility is verified by `modules.test.ts` and
  // `HomeClient.test.tsx` instead.
  it("renders a link card for each module in the given list", () => {
    render(<ModuleCardList modules={BOTH_MODULES} />);

    expect(
      screen.getByRole("link", { name: /Agente de Soporte/i })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Asistente de Proyecto/i })
    ).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(2);
  });

  // Pure rendering: given an empty list, renders zero link cards. Renamed from
  // `test_missing_role_renders_zero_module_cards` — same reason as above, this test
  // passes `modules={[]}` directly and never touches a role.
  it("renders zero link cards when given an empty modules array", () => {
    render(<ModuleCardList modules={[]} />);

    expect(screen.queryAllByRole("link")).toHaveLength(0);
  });

  it("estado vacío: no lanza excepción y no deja ningún resto de card en el árbol", () => {
    expect(() => render(<ModuleCardList modules={[]} />)).not.toThrow();
    expect(screen.queryByText(/Agente de Soporte/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Asistente de Proyecto/i)).not.toBeInTheDocument();
  });

  // 4R correction transaction, finding C3: an empty `modules` array used to render
  // `null` — a session that decodes but has no visible module hit a completely silent
  // dead end (greeting says "pick a module", zero cards, nothing explaining why). This
  // asserts an explicit, discoverable empty state instead of a blank subtree.
  it("test_empty_module_list_renders_explicit_empty_state (C3): shows a discoverable message instead of nothing", () => {
    render(<ModuleCardList modules={[]} />);

    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/módulos/i);
  });

  // Lote 9 (visual-fidelity correction against Figma `1868:2726`): every rendered
  // card must carry the bottom-of-card arrow affordance, not just a single card in
  // isolation (complements `ModuleCard.test.tsx`'s single-card assertion).
  it("renders the arrow affordance in every card, one per module", () => {
    render(<ModuleCardList modules={BOTH_MODULES} />);

    expect(screen.getAllByTestId("module-card-arrow")).toHaveLength(2);
  });
});
