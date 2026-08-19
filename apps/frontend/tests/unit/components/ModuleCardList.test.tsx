/**
 * ModuleCardList.test.tsx — Strict TDD (RED first). Fase 7 (WU-7), task 7.4.
 *
 * Pure molecule: renders one `ModuleCard` per module in `modules`. Module-visibility
 * filtering (`visibleModules`, role-scoped) is `HomeClient`'s job — this component
 * only renders whatever list it is given, the same purity boundary `AppSidebar`
 * already establishes for its own nav list (`tests/unit/AppSidebar.test.tsx`).
 *
 * Spec requirement: module-visibility-role-scoped (rendering half — the filtering
 * half is `tests/unit/lib/navigation/modules.test.ts`, Fase 4)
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
  // Scenario: viewer y org_admin ven las mismas dos cards de módulo
  // _Verificacion vitest:_ test_all_prd_roles_see_both_batch_one_module_cards
  it("test_all_prd_roles_see_both_batch_one_module_cards", () => {
    render(<ModuleCardList modules={BOTH_MODULES} />);

    expect(
      screen.getByRole("link", { name: /Agente de Soporte/i })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Asistente de Proyecto/i })
    ).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(2);
  });

  // Scenario: un rol ausente no ve ninguna card de módulo
  // _Verificacion vitest:_ test_missing_role_renders_zero_module_cards
  it("test_missing_role_renders_zero_module_cards", () => {
    render(<ModuleCardList modules={[]} />);

    expect(screen.queryAllByRole("link")).toHaveLength(0);
  });

  it("estado vacío: no lanza excepción y no deja ningún resto de card en el árbol", () => {
    expect(() => render(<ModuleCardList modules={[]} />)).not.toThrow();
    expect(screen.queryByText(/Agente de Soporte/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Asistente de Proyecto/i)).not.toBeInTheDocument();
  });
});
