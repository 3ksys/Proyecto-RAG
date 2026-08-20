/**
 * AppSidebar.test.tsx — Strict TDD (RED first). Fase 6 (WU-6).
 *
 * `sidebar-consultas` structural organism: wordmark + "TUS MÓDULOS" header + one nav
 * entry per visible module (`AppNav` orientation="vertical" underneath). Pure —
 * module-visibility filtering itself is `visibleModules`'s job (already tested in
 * `tests/unit/lib/navigation/modules.test.ts`, Fase 4); this component just renders
 * whatever `items` it is given, exactly like `AppNav.test.tsx` tests the pure `AppNav`.
 *
 * 4R follow-up correction (finding F2): the fixture used to use DISTINCT hrefs
 * (`/chat`, `/proyectos`), which contradicts production data — `MODULE_REGISTRY`
 * (`lib/navigation/modules.ts`) points BOTH batch-1 modules at `/chat` (decisión
 * zanjada 7). On the real `/chat` route both sidebar rows match `activePath`, so the
 * distinct-href fixture never exercised the resulting `aria-current="page"` collision.
 * The fixture below now mirrors the real registry shape.
 *
 * Test-file convention (lote 13, finding #11 of the 4R readability follow-up): the
 * pure organism's test lives at `tests/unit/{Name}.test.tsx` (this file); its client
 * adapter's test lives at `tests/unit/components/{Name}Client.test.tsx` — see
 * `tests/unit/components/AppSidebarClient.test.tsx`. `AppTopBar`/`AppTopBarClient`
 * follow the same split (`tests/unit/AppTopBar.test.tsx` /
 * `tests/unit/components/AppTopBarClient.test.tsx`) — previously `AppTopBar.test.tsx`
 * only ever rendered `AppTopBarClient`, the inverse of this file's old gap.
 *
 * Spec requirement: sidebar-consultas-shell
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { AppSidebar } from "@/components/organisms/AppSidebar";

// Mirrors MODULE_REGISTRY (lib/navigation/modules.ts): both batch-1 modules point to
// /chat until per-module routing lands (decisión zanjada 7) — NOT distinct hrefs.
const items = [
  { href: "/chat", label: "Agente de Soporte" },
  { href: "/chat", label: "Asistente de Proyecto" },
];

// Scenario: el sidebar renderiza la navegación de módulos "inicio"
// _Verificacion vitest:_ test_sidebar_consultas_renders_inicio_variant
describe("AppSidebar", () => {
  it("test_sidebar_consultas_renders_inicio_variant", () => {
    render(<AppSidebar items={items} activePath="/chat" />);

    // Wordmark
    expect(screen.getByRole("img", { name: "Tekiio" })).toBeInTheDocument();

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
  });

  it("test_sidebar_never_marks_more_than_one_item_current_when_hrefs_collide", () => {
    // aria-current="page" identifies THE current page. Both items share activePath
    // ("/chat"), so exactly zero elements may carry it here — never two (invalid ARIA),
    // and never "pick the first" either (that would falsely claim the user is in a
    // specific module they may not be in).
    const { container } = render(<AppSidebar items={items} activePath="/chat" />);

    const supportLink = screen.getByRole("link", { name: /Agente de Soporte/i });
    const projectLink = screen.getByRole("link", { name: /Asistente de Proyecto/i });
    expect(supportLink).not.toHaveAttribute("aria-current", "page");
    expect(projectLink).not.toHaveAttribute("aria-current", "page");
    expect(container.querySelectorAll('[aria-current="page"]')).toHaveLength(0);
  });

  it("renders zero nav links when given an empty module list (fail closed)", () => {
    render(<AppSidebar items={[]} activePath="/chat" />);

    expect(screen.getByRole("img", { name: "Tekiio" })).toBeInTheDocument();
    expect(screen.queryAllByRole("link")).toHaveLength(0);
  });
});
