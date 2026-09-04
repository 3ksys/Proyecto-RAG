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
import { render, screen, within } from "@testing-library/react";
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
  it("test_wordmark_links_to_home_in_every_variant", () => {
    // El logo es un afordance de inicio en las TRES variantes. Vive en un solo
    // elemento compartido: los tres bloques inline que reemplaza llevaban cada uno un
    // comentario pidiendole al proximo lector mantenerlos identicos a mano, y un solo
    // elemento vuelve eso estructural en vez de un pedido.
    //
    // El nombre accesible va en el Link y no se deja al "Tekiio" del propio wordmark:
    // un link llamado solo por la marca no le dice a un lector de pantalla adonde va.
    const variants = ["inicio", "agente-de-soporte", "asistente-de-proyecto"] as const;

    for (const variant of variants) {
      const { unmount } = render(
        <AppSidebar items={items} activePath="/chat" variant={variant} />
      );

      const home = screen.getByRole("link", { name: /inicio/i });
      expect(home).toHaveAttribute("href", "/");
      // El wordmark esta DENTRO del link, no al lado: clickear la marca navega.
      expect(home).toContainElement(screen.getByRole("img", { name: "Tekiio" }));

      unmount();
    }
  });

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
    // Acotado al landmark de navegacion: la intencion es "un link por modulo", no
    // "dos links en toda la pantalla". El logo tambien es un link (va al inicio) y
    // contarlo aca haria que la asercion dijera algo distinto de lo que quiere decir.
    const nav = screen.getByRole("navigation", { name: "Main navigation" });
    expect(within(nav).getAllByRole("link")).toHaveLength(2);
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
    // Acotado al landmark: el nombre de este test dice "zero NAV links", y eso es
    // exactamente lo que afirma ahora. `AppNav` rendea el <nav> incluso con items
    // vacio, asi que el landmark existe y el conteo es 0.
    const nav = screen.getByRole("navigation", { name: "Main navigation" });
    expect(within(nav).queryAllByRole("link")).toHaveLength(0);
    // El logo NO esta gateado por rol: fail-closed aplica a los modulos, no a la
    // salida hacia el inicio. Dejarlo afirmado evita que alguien lo "arregle" luego.
    expect(screen.getByRole("link", { name: /inicio/i })).toBeInTheDocument();
  });

  // -------------------------------------------------------------------------
  // B.6 (figma-migration-ledger.json, batch B "Asistente de Proyecto"):
  // `tipo=Asistente de Proyecto` variant (`1868:17219`) — new tests only, the
  // three tests above stay exactly as written.
  // -------------------------------------------------------------------------

  it("test_asistente_de_proyecto_variant_renders_its_own_section_header", () => {
    render(
      <AppSidebar
        variant="asistente-de-proyecto"
        items={items}
        activePath="/project-assistant"
      />
    );

    expect(screen.getByText("ASISTENTE DE PROYECTO")).toBeInTheDocument();
  });

  it("test_asistente_de_proyecto_variant_nueva_consulta_link_points_to_project_assistant_new", () => {
    render(
      <AppSidebar
        variant="asistente-de-proyecto"
        items={items}
        activePath="/project-assistant"
      />
    );

    expect(
      screen.getByRole("link", { name: /Nueva consulta/i })
    ).toHaveAttribute("href", "/project-assistant?new=1");
  });

  it("test_asistente_de_proyecto_variant_renders_rows_with_a_per_row_project_subtitle", () => {
    // Confirmed by screenshot: rows carry a project subtitle the
    // tipo=Agente de Soporte sidebar does not have.
    render(
      <AppSidebar
        variant="asistente-de-proyecto"
        items={items}
        activePath="/project-assistant"
        isPreconditionResolved
        projectConversations={[
          {
            id: "pc-1",
            title: "Localizaciones habilitadas en un depósito",
            subtitle: "Ripio",
          },
          {
            id: "pc-2",
            title: "Consultor asignado al proyecto",
            subtitle: "Tienda Nube",
          },
        ]}
      />
    );

    expect(
      screen.getByText("Localizaciones habilitadas en un depósito")
    ).toBeInTheDocument();
    expect(screen.getByText("Ripio")).toBeInTheDocument();
    expect(screen.getByText("Consultor asignado al proyecto")).toBeInTheDocument();
    expect(screen.getByText("Tienda Nube")).toBeInTheDocument();
  });

  it("test_asistente_de_proyecto_variant_renders_empty_state_when_resolved_and_empty", () => {
    render(
      <AppSidebar
        variant="asistente-de-proyecto"
        items={items}
        activePath="/project-assistant"
        isPreconditionResolved
        projectConversations={[]}
      />
    );

    expect(screen.getByText(/no tenes consultas|no tenés consultas/i)).toBeInTheDocument();
  });

  it("test_asistente_de_proyecto_variant_keeps_the_wordmark", () => {
    // Mirrors `test_sidebar_agente_de_soporte_variant_keeps_the_wordmark`
    // (AppSidebarClient.test.tsx): a variant switch that silently drops a shell
    // element is exactly the regression no typecheck would catch.
    render(
      <AppSidebar
        variant="asistente-de-proyecto"
        items={items}
        activePath="/project-assistant"
      />
    );

    expect(screen.getByRole("img", { name: "Tekiio" })).toBeInTheDocument();
  });
});
