/**
 * AppSidebar.test.tsx — PR6-C (Home V2) rewrite of the `tipo=inicio` variant.
 *
 * `sidebar-consultas` structural organism. Pure — the caller
 * (`AppSidebarClient`) resolves conversations/pinned projects; this component
 * renders whatever it is handed.
 *
 * RETIRED (this file, PR6-C): every test that asserted the OLD `tipo=inicio`
 * variant ("TUS MÓDULOS" + one `AppNav` entry per visible module) — that
 * variant is gone, replaced by `+ Nueva consulta` / `Proyectos` / PROYECTOS /
 * CONSULTAS (`sidebar-consultas-shell`, modificado por Bloque C). Also
 * retired: every `tipo=Asistente de Proyecto` test (frame `1868:17219`,
 * BORRADO in Figma V2 — C.4 of this same cluster removes the variant itself
 * from `AppSidebar.tsx`).
 *
 * KEPT UNCHANGED: `tipo=Agente de Soporte` is untouched by this delta (spec:
 * "El primero se toca sólo en lo que respecta al origen de la lista..."); its
 * own tests live in `tests/unit/components/AppSidebarClient.test.tsx` and are
 * not duplicated here.
 *
 * Spec requirement: sidebar-consultas-shell
 */

import { describe, it, expect } from "vitest";
import { screen } from "@testing-library/react";
// rebrand-tekiio-ui B8: rows/cards below read their copy through next-intl.
import { renderWithIntl as render } from "@/tests/unit/helpers/intl";
import { AppSidebar } from "@/components/organisms/AppSidebar";

describe("AppSidebar", () => {
  it("test_wordmark_links_to_home_in_every_variant", () => {
    const variants = ["inicio", "agente-de-soporte"] as const;

    for (const variant of variants) {
      const { unmount } = render(
        <AppSidebar items={[]} activePath="/chat" variant={variant} />
      );

      const home = screen.getByRole("link", { name: /inicio/i });
      expect(home).toHaveAttribute("href", "/");
      expect(home).toContainElement(screen.getByRole("img", { name: "Tekiio" }));

      unmount();
    }
  });

  // Scenario: fuera de /chat, el sidebar muestra Nueva consulta, Proyectos, y las dos secciones
  it("test_sidebar_consultas_renders_the_redesigned_inicio_variant", () => {
    render(<AppSidebar items={[]} activePath="/areas" />);

    expect(screen.getByRole("img", { name: "Tekiio" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Nueva consulta/i })).toHaveAttribute(
      "href",
      "/chat?new=1"
    );
    expect(screen.getByRole("link", { name: /^Proyectos$/i })).toHaveAttribute(
      "href",
      "/projects"
    );
    expect(screen.getByText("CONSULTAS")).toBeInTheDocument();
  });

  // Scenario: sigue sin haber ningún destino de backoffice en esta variante
  it("test_sidebar_inicio_shows_no_backoffice_destinations", () => {
    render(<AppSidebar items={[]} activePath="/areas" />);

    expect(
      screen.queryByRole("link", { name: /Fuentes|Usuarios|Roles y permisos/i })
    ).not.toBeInTheDocument();
  });

  // Retira "TUS MÓDULOS" — no queda ningún rastro del header viejo.
  it("test_sidebar_inicio_no_longer_renders_tus_modulos_or_a_module_nav", () => {
    render(<AppSidebar items={[]} activePath="/areas" />);

    expect(screen.queryByText("TUS MÓDULOS")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: /Agente de Soporte/i })
    ).not.toBeInTheDocument();
  });

  it("test_sidebar_inicio_renders_conversation_rows_when_resolved", () => {
    render(
      <AppSidebar
        items={[]}
        activePath="/areas"
        isPreconditionResolved
        conversations={[
          {
            id: "c-1",
            title: "Como configuro una nota de credito",
            updated_at: "2026-08-20T00:00:00Z",
            message_count: 2,
            project_id: null,
            scope_kind: "general",
            area_id: null,
            area_name: null,
          },
        ]}
      />
    );

    expect(
      screen.getByRole("link", { name: "Como configuro una nota de credito" })
    ).toBeInTheDocument();
  });

  // Scenario: cada fila de CONSULTAS lleva el subtítulo de área
  // (frontend-app-shell §sidebar-consultas-shell, ampliado por B2)
  it("test_sidebar_inicio_conversation_rows_show_area_subtitle", () => {
    render(
      <AppSidebar
        items={[]}
        activePath="/areas"
        isPreconditionResolved
        conversations={[
          {
            id: "c-area",
            title: "Consulta de Tecnologia",
            updated_at: "2026-08-20T00:00:00Z",
            message_count: 2,
            project_id: null,
            scope_kind: "area",
            area_id: "area-tec",
            area_name: "Tecnología",
          },
          {
            id: "c-general",
            title: "Consulta general",
            updated_at: "2026-08-19T00:00:00Z",
            message_count: 1,
            project_id: null,
            scope_kind: "general",
            area_id: null,
            area_name: null,
          },
        ]}
      />
    );

    expect(screen.getByText("Tecnología")).toBeInTheDocument();
    // rebrand-tekiio-ui B8: the General row reads `Todas` (user decision, 2026-10-01).
    expect(screen.getByText("Todas")).toBeInTheDocument();
    expect(screen.queryByText("General")).not.toBeInTheDocument();
  });

  it("test_sidebar_inicio_renders_empty_state_when_resolved_and_empty", () => {
    render(
      <AppSidebar items={[]} activePath="/areas" isPreconditionResolved conversations={[]} />
    );

    expect(screen.getByText(/no tenes consultas|no tenés consultas/i)).toBeInTheDocument();
  });

  it("renders zero conversation rows when the module list is empty (fail closed on the old shape, no crash)", () => {
    render(<AppSidebar items={[]} activePath="/areas" />);

    expect(screen.getByRole("img", { name: "Tekiio" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /inicio/i })).toBeInTheDocument();
  });

  // -------------------------------------------------------------------------
  // rebrand-tekiio-ui B1 — frontend-app-shell §sidebar-consultas-shell and
  // §shell-contrato-visual-del-rebrand. Class tokens are compared WHOLE: a
  // `/text-foreground/` regex also matches `hover:text-foreground`, which every
  // pre-rebrand row already carried, so it could not fail.
  // -------------------------------------------------------------------------

  // Scenario: Nueva consulta y Proyectos usan On Surface, no accent
  it("test_sidebar_primary_items_use_on_surface_not_accent", () => {
    render(<AppSidebar items={[]} activePath="/areas" />);

    for (const name of [/Nueva consulta/i, /^Proyectos$/i]) {
      const tokens = classTokens(screen.getByRole("link", { name }));
      expect(tokens).toContain("text-foreground");
      expect(tokens).toContain("text-label-lg");
      expect(tokens.filter((t) => /(^|:)text-accent/.test(t))).toEqual([]);
    }
  });

  // Scenario: los encabezados de sección usan el tratamiento Outline uppercase
  it("test_sidebar_section_headers_use_outline_uppercase_treatment", () => {
    const { unmount } = render(
      <AppSidebar items={[]} activePath="/areas" pinnedProjects={[]} />
    );
    for (const header of [screen.getByText("PROYECTOS"), screen.getByText("CONSULTAS")]) {
      expectOutlineSectionHeader(header);
    }
    unmount();

    render(<AppSidebar items={[]} activePath="/chat" variant="agente-de-soporte" />);
    expectOutlineSectionHeader(screen.getByText("AGENTE DE SOPORTE"));
  });

  // Scenario: el wordmark del sidebar mide 87×25
  it("test_sidebar_wordmark_renders_at_87_by_25", () => {
    for (const variant of ["inicio", "agente-de-soporte"] as const) {
      const { unmount } = render(
        <AppSidebar items={[]} activePath="/chat" variant={variant} />
      );
      const svg = screen.getByRole("img", { name: "Tekiio" });
      expect(svg).toHaveAttribute("width", "87");
      expect(svg).toHaveAttribute("height", "25");
      unmount();
    }
  });

  // §shell-contrato-visual-del-rebrand: project rows are 14 Medium On Surface Variant.
  it("test_sidebar_pinned_project_rows_use_label_lg_on_surface_variant", () => {
    render(
      <AppSidebar
        items={[]}
        activePath="/areas"
        pinnedProjects={[
          { id: "p-1", name: "Cierre contable", pinned: true, updated_at: "2026-09-01T00:00:00Z" },
        ]}
      />
    );

    const tokens = classTokens(screen.getByRole("link", { name: "Cierre contable" }));
    expect(tokens).toContain("text-label-lg");
    expect(tokens).toContain("text-muted-foreground");
    expect(tokens).not.toContain("text-nav-foreground");
  });
});

function classTokens(el: Element): string[] {
  return (el.getAttribute("class") ?? "").split(/\s+/).filter(Boolean);
}

function expectOutlineSectionHeader(header: Element) {
  const tokens = classTokens(header);
  expect(tokens).toContain("text-input");
  expect(tokens).toContain("uppercase");
  expect(tokens).toContain("text-label-md");
  expect(tokens).toContain("font-semibold");
  expect(tokens).not.toContain("text-muted-foreground");
}
