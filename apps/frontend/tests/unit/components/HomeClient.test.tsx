/**
 * HomeClient.test.tsx — PR6-C (Home V2), full rewrite.
 *
 * `HomeClient` is the only place `authStore.claims -> ScopeCardList` are wired
 * together. Home V2 (Figma `1868:2726`) retires the role-scoped módulo grid
 * entirely: the row is now exactly one `General` card plus one card per
 * `claims.area_access` entry, badge "Tu área" on the subject's own área.
 *
 * PREVIOUS FILE (retired): tested `visibleModules(MODULE_REGISTRY, claims)` —
 * `module-visibility-role-scoped`, itself REMOVED by this same delta because it
 * derived visibility from the retired `Role` enum, and because the concept it
 * gated ("which módulo does each role see") does not exist on this screen
 * anymore. Its three tests (`renders both module cards...`, `renders BOTH
 * module cards for a session with no named permissions`, the C3 roleless
 * empty-state test) have NO destination here — see
 * `specs/frontend-home/spec.md`'s "Destino de cada test citado" table: all
 * three are RETIRADO, none REPLACED, because the axis they exercised (role) is
 * gone, not renamed.
 *
 * Spec requirement: home-cards-son-general-y-una-por-area,
 * area-card-navigates-to-chat-with-scope-preselected
 */

import { describe, it, expect, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { HomeClient } from "@/components/organisms/HomeClient";
import type { Claims } from "@/types/api";

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
});

function authenticate(claims: Claims): void {
  authStore.setState({ accessToken: `test-token-${claims.sub}`, status: "authed", claims });
}

const BASE_CLAIMS = {
  sub: "u-1",
  org_id: "org-1",
  jti: "jti-1",
  exp: 9999999999,
  name: "Ana",
};

describe("HomeClient — claims.area_access -> ScopeCardList integration", () => {
  // Scenario: la fila trae exactamente una tarjeta por área concedida, más General
  it("test_home_cards_exact_one_per_granted_area_plus_general", () => {
    authenticate({
      ...BASE_CLAIMS,
      area_access: [
        { area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"], is_own_area: true },
        { area_id: "a-2", area_name: "Marketing", sensitivities: ["publico_interno"], is_own_area: false },
      ],
    });

    render(<HomeClient />);

    expect(screen.getByRole("link", { name: /General/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Tecnología/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Marketing/i })).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(3);
  });

  // Scenario: un área sin acceso NO tiene tarjeta, aunque exista en la organización
  it("test_home_area_without_access_has_no_card", () => {
    authenticate({
      ...BASE_CLAIMS,
      area_access: [
        { area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"], is_own_area: true },
        { area_id: "a-2", area_name: "Marketing", sensitivities: ["publico_interno"], is_own_area: false },
      ],
    });

    render(<HomeClient />);

    // Otras 3 áreas de la organización, sin acceso concedido: no tienen tarjeta.
    expect(screen.queryByRole("link", { name: /Recursos Humanos/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Legales/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Finanzas/i })).not.toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(3);
  });

  // Scenario: la tarjeta del área propia lleva el badge "Tu área", y ninguna otra lo lleva
  it("test_home_own_area_card_has_tu_area_badge_and_only_that_one", () => {
    authenticate({
      ...BASE_CLAIMS,
      area_access: [
        { area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"], is_own_area: true },
        { area_id: "a-2", area_name: "Marketing", sensitivities: ["publico_interno"], is_own_area: false },
      ],
    });

    render(<HomeClient />);

    expect(screen.getAllByText("Tu área")).toHaveLength(1);
    const tecnologiaLink = screen.getByRole("link", { name: /Tecnología/i });
    expect(tecnologiaLink).toHaveTextContent("Tu área");
    const marketingLink = screen.getByRole("link", { name: /Marketing/i });
    expect(marketingLink).not.toHaveTextContent("Tu área");
    const generalLink = screen.getByRole("link", { name: /^General/i });
    expect(generalLink).not.toHaveTextContent("Tu área");
  });

  // Scenario: un sujeto sin ningún acceso todavía ve solo la tarjeta General
  it("test_home_with_empty_access_renders_only_the_general_card", () => {
    authenticate({ ...BASE_CLAIMS, area_access: [] });

    render(<HomeClient />);

    expect(screen.getAllByRole("link")).toHaveLength(1);
    expect(screen.getByRole("link", { name: /General/i })).toBeInTheDocument();
  });

  // Scenario: un Admin ve una tarjeta por cada área de la organización, sin ninguna badgeada
  it("test_home_admin_sees_org_wide_with_no_badge", () => {
    authenticate({
      ...BASE_CLAIMS,
      is_admin: true,
      area_access: [
        { area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"], is_own_area: false },
        { area_id: "a-2", area_name: "Marketing", sensitivities: ["publico_interno"], is_own_area: false },
        { area_id: "a-3", area_name: "Legales", sensitivities: ["confidencial"], is_own_area: false },
        { area_id: "a-4", area_name: "Finanzas", sensitivities: ["restringido"], is_own_area: false },
        { area_id: "a-5", area_name: "Recursos Humanos", sensitivities: ["publico_interno"], is_own_area: false },
      ],
    });

    render(<HomeClient />);

    expect(screen.getAllByRole("link")).toHaveLength(6);
    expect(screen.queryByText("Tu área")).not.toBeInTheDocument();
  });

  // Scenario: activar la tarjeta General navega con el scope general preseleccionado
  it("test_general_card_navigates_to_chat_with_scope_general", () => {
    authenticate({ ...BASE_CLAIMS, area_access: [] });

    render(<HomeClient />);

    expect(screen.getByRole("link", { name: /General/i })).toHaveAttribute(
      "href",
      "/chat?new=1&scope=general"
    );
  });

  // Scenario: activar una tarjeta de Área navega con esa área preseleccionada
  it("test_area_card_navigates_to_chat_with_its_area_preselected", () => {
    authenticate({
      ...BASE_CLAIMS,
      area_access: [
        { area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"], is_own_area: true },
      ],
    });

    render(<HomeClient />);

    expect(screen.getByRole("link", { name: /Tecnología/i })).toHaveAttribute(
      "href",
      "/chat?new=1&scope=area&area_id=a-1"
    );
  });

  // Cada card conserva la afordancia de flecha y el chip cuadrado — hereda de ModuleCard,
  // sin token nuevo.
  it("test_home_cards_carry_the_arrow_affordance", () => {
    authenticate({
      ...BASE_CLAIMS,
      area_access: [
        { area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"], is_own_area: true },
      ],
    });

    render(<HomeClient />);

    expect(screen.getAllByTestId("module-card-arrow")).toHaveLength(2);
  });
});
