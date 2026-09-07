/**
 * ModuleCard.test.tsx — Strict TDD (RED first). Fase 7 (WU-7), task 7.5.
 *
 * Pure molecule (MOVED from `components/atoms/`, lote 13 finding #14 — a link wrapper
 * + icon chip + label + description + trailing icon is several atoms combined, not a
 * single indivisible primitive): `1885:21495` `card modulos - inicio`. Renders a
 * link-card (icon chip + label + description) that navigates to `mod.href` (both
 * batch #1 modules point to `/chat`, decisión zanjada 7 — design.md Decision 4).
 *
 * `Property 1=Variant2` (`1885:21496`) is implemented as hover/focus (elevation
 * `m3-1` + outline emphasis) — an ASSUMPTION, not a confirmed Figma read (design.md
 * open question, tasks.md Riesgos). This test only asserts the token-driven classes
 * this assumption produces; it does NOT assert a specific fill/effect value that
 * hasn't been confirmed in Figma.
 *
 * Spec requirement: module-card-navigates-to-chat
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { Headset } from "lucide-react";
import { ModuleCard } from "@/components/molecules/ModuleCard";

describe("ModuleCard", () => {
  // Scenario: activar cualquiera de las cards de módulo navega a /chat
  // _Verificacion vitest:_ test_module_card_navigates_to_chat
  it("test_module_card_navigates_to_chat", () => {
    render(
      <ModuleCard
        label="Agente de Soporte"
        description="Consultá la documentación oficial de NetSuite"
        href="/chat"
        icon={<Headset aria-hidden="true" />}
      />
    );

    const link = screen.getByRole("link", { name: /Agente de Soporte/i });
    expect(link).toHaveAttribute("href", "/chat");
    expect(
      screen.getByText("Consultá la documentación oficial de NetSuite")
    ).toBeInTheDocument();
  });

  it("renders the passed icon", () => {
    render(
      <ModuleCard
        label="Asistente de Proyecto"
        description="Consultá la información específica de proyectos"
        href="/chat"
        icon={<Headset data-testid="module-icon" aria-hidden="true" />}
      />
    );

    expect(screen.getByTestId("module-icon")).toBeInTheDocument();
  });

  // Property 1=Variant2 — assumed hover/focus (elevation m3-1 + outline emphasis).
  // See file header: unverified in Figma, documented as an assumption.
  it("carries hover/focus emphasis classes (elevation m3-1 + outline), per the documented assumption", () => {
    render(
      <ModuleCard
        label="Agente de Soporte"
        description="Consultá la documentación oficial de NetSuite"
        href="/chat"
        icon={<Headset aria-hidden="true" />}
      />
    );

    const link = screen.getByRole("link", { name: /Agente de Soporte/i });
    expect(link.className).toMatch(/hover:shadow-m3-1/);
    expect(link.className).toMatch(/focus-visible:/);
  });

  // Lote 9 (visual-fidelity correction against Figma `1868:2726`): the card is missing
  // a bottom-of-card right-arrow affordance entirely in the prior build. This asserts
  // the element EXISTS — an observable structural fact, not a className string.
  it("renders a right-arrow affordance (Figma bottom-of-card affordance, absent before this batch)", () => {
    render(
      <ModuleCard
        label="Agente de Soporte"
        description="Consultá la documentación oficial de NetSuite"
        href="/chat"
        icon={<Headset aria-hidden="true" />}
      />
    );

    expect(screen.getByTestId("module-card-arrow")).toBeInTheDocument();
  });

  // PR6-C (Home V2): the "Tu área" badge, opt-in via `badge`. Absent by default —
  // every pre-existing caller/test above keeps rendering with no badge at all.
  it("test_module_card_renders_badge_when_provided", () => {
    render(
      <ModuleCard
        label="Tecnología"
        description="Consultá el contenido de Tecnología"
        href="/chat?new=1&scope=area&area_id=a-1"
        icon={<Headset aria-hidden="true" />}
        badge="Tu área"
      />
    );

    expect(screen.getByText("Tu área")).toBeInTheDocument();
  });

  it("test_module_card_renders_no_badge_when_omitted", () => {
    render(
      <ModuleCard
        label="General"
        description="Consultá el corpus general"
        href="/chat?new=1&scope=general"
        icon={<Headset aria-hidden="true" />}
      />
    );

    expect(screen.queryByText("Tu área")).not.toBeInTheDocument();
  });
});
