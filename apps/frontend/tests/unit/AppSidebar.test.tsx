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
import { render, screen } from "@testing-library/react";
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
    expect(screen.getByText("General")).toBeInTheDocument();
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
});
