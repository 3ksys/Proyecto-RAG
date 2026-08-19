/**
 * AppSidebar.test.tsx — Strict TDD (RED first). Fase 6 (WU-6).
 *
 * `sidebar-consultas` structural organism: wordmark + "TUS MÓDULOS" header + one nav
 * entry per visible module (`AppNav` orientation="vertical" underneath). Pure —
 * module-visibility filtering itself is `visibleModules`'s job (already tested in
 * `tests/unit/lib/navigation/modules.test.ts`, Fase 4); this component just renders
 * whatever `items` it is given, exactly like `AppNav.test.tsx` tests the pure `AppNav`.
 *
 * Spec requirement: sidebar-consultas-shell
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { AppSidebar } from "@/components/organisms/AppSidebar";

const items = [
  { href: "/chat", label: "Agente de Soporte" },
  { href: "/proyectos", label: "Asistente de Proyecto" },
];

// Scenario: el sidebar renderiza la navegación de módulos "inicio"
// _Verificacion vitest:_ test_sidebar_consultas_renders_inicio_variant
describe("AppSidebar", () => {
  it("test_sidebar_consultas_renders_inicio_variant", () => {
    render(<AppSidebar items={items} activePath="/chat" />);

    // Wordmark
    expect(screen.getByText("TEKIIO")).toBeInTheDocument();

    // "TUS MÓDULOS" section header (Figma copy, literal)
    expect(screen.getByText("TUS MÓDULOS")).toBeInTheDocument();

    // One link per visible module
    const supportLink = screen.getByRole("link", {
      name: /Agente de Soporte/i,
    });
    const projectLink = screen.getByRole("link", {
      name: /Asistente de Proyecto/i,
    });
    expect(supportLink).toBeInTheDocument();
    expect(projectLink).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(2);

    // aria-current reflects the active module
    expect(supportLink).toHaveAttribute("aria-current", "page");
    expect(projectLink).not.toHaveAttribute("aria-current", "page");
  });

  it("renders zero nav links when given an empty module list (fail closed)", () => {
    render(<AppSidebar items={[]} activePath="/chat" />);

    expect(screen.getByText("TEKIIO")).toBeInTheDocument();
    expect(screen.queryAllByRole("link")).toHaveLength(0);
  });
});
