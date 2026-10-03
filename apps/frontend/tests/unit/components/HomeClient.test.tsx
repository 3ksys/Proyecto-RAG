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
import { fireEvent, render as rtlRender, screen } from "@testing-library/react";
import { chatQueryDraftStore } from "@/stores/chatQueryDraftStore";
import type { ReactElement } from "react";
import { IntlProvider } from "@/tests/unit/helpers/intl";

// rebrand-tekiio-ui B8: the "Tu área" chip copy comes from messages/{es,en}.json.
function render(ui: ReactElement, locale: "es" | "en" = "es") {
  return rtlRender(ui, {
    wrapper: ({ children }) => <IntlProvider locale={locale}>{children}</IntlProvider>,
  });
}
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
  // rebrand-tekiio-ui B8: the chip copy is catalogue copy, so the en locale reads it in
  // English — a literal left in HomeClient would still say "Tu área" here.
  it("test_own_area_chip_copy_comes_from_the_catalogue", () => {
    authenticate({
      ...BASE_CLAIMS,
      area_access: [
        { area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"], is_own_area: true },
      ],
    });
    render(<HomeClient />, "en");
    expect(screen.getByRole("link", { name: /Tecnología/i })).toHaveTextContent("Your area");
    expect(screen.queryByText("Tu área")).not.toBeInTheDocument();
  });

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

  // Scenario: una tarjeta de área sobre la misma URL reinicia a su área (chat-query
  // §la-seleccion-de-una-consulta-nueva-se-reinicia-por-intencion-de-navegacion). The
  // card is a `<Link>`: activating it on its own URL changes no route, so the click
  // itself starts the draft on the card's scope.
  it("test_home_card_activation_starts_a_draft_on_its_own_scope", () => {
    authenticate({
      ...BASE_CLAIMS,
      area_access: [
        { area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"], is_own_area: true },
      ],
    });
    chatQueryDraftStore.getState().setSelection({
      kind: "selection",
      entries: [{ areaId: "a-2", sensitivities: "all" }],
    });
    render(<HomeClient />);

    const before = chatQueryDraftStore.getState().draftId;
    fireEvent.click(screen.getByRole("link", { name: /Tecnología/i }));
    const area = chatQueryDraftStore.getState();
    expect(area.draftId).not.toBe(before);
    expect(area.selection).toEqual({
      kind: "selection",
      entries: [{ areaId: "a-1", sensitivities: "all" }],
    });
    expect(area.origin).toEqual({ scopeKind: "area", areaId: "a-1" });

    fireEvent.click(screen.getByRole("link", { name: /General/i }));
    const general = chatQueryDraftStore.getState();
    expect(general.draftId).not.toBe(area.draftId);
    expect(general.selection).toEqual({ kind: "general" });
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

// ---------------------------------------------------------------------------
// rebrand-tekiio-ui B3 — frontend-home §home-contrato-visual-del-rebrand and
// §area-card-navigates-to-chat-with-scope-preselected. Class tokens compared whole.
// ---------------------------------------------------------------------------

function classTokens(el: Element | null): string[] {
  return (el?.getAttribute("class") ?? "").split(/\s+/).filter(Boolean);
}

const TWO_AREAS = [
  { area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"], is_own_area: true },
  { area_id: "a-2", area_name: "Marketing", sensitivities: ["publico_interno"], is_own_area: false },
];

describe("HomeClient — rebrand visual contract", () => {
  // Scenario: General ocupa la fila completa
  it("test_general_card_spans_the_full_grid_row", () => {
    authenticate({ ...BASE_CLAIMS, area_access: TWO_AREAS });
    render(<HomeClient />);

    const general = screen.getByRole("link", { name: /^General/ });
    expect(classTokens(general)).toContain("col-span-full");
    expect(classTokens(general.parentElement)).toContain("grid");
    expect(classTokens(general.parentElement)).toContain("lg:grid-cols-3");
    for (const name of [/Tecnología/, /Marketing/]) {
      expect(classTokens(screen.getByRole("link", { name }))).not.toContain("col-span-full");
    }
    // General: On Secondary Fixed fill, 1.5px On Primary border, title-lg + title-md copy.
    expect(classTokens(general)).toEqual(
      expect.arrayContaining(["bg-on-secondary-fixed", "border-[1.5px]", "border-primary-foreground"])
    );
    expect(classTokens(screen.getByText("General"))).toContain("text-title-lg");
    expect(classTokens(screen.getByText("Consultá el corpus general de la organización"))).toContain(
      "text-title-md"
    );
  });

  // Scenario: la tarjeta del área propia lleva borde y chip On Primary Container
  it("test_own_area_card_has_on_primary_container_border_and_tu_area_chip", () => {
    authenticate({ ...BASE_CLAIMS, area_access: TWO_AREAS });
    const { container } = render(<HomeClient />);

    const own = classTokens(screen.getByRole("link", { name: /Tecnología/ }));
    const other = classTokens(screen.getByRole("link", { name: /Marketing/ }));
    expect(own).toContain("border-on-primary-container");
    expect(other).not.toContain("border-on-primary-container");
    expect(other).toEqual(expect.arrayContaining(["bg-card", "border-accent-foreground"]));

    const chip = screen.getByText("Tu área");
    expect(chip.textContent).toBe("Tu área");
    expect(classTokens(chip)).toEqual(
      expect.arrayContaining(["bg-on-primary-container/16", "text-on-primary-container", "text-label-md"])
    );
    expect(container.textContent).not.toContain("Tú area");
  });

  // Scenario: toda card lleva la flecha trailing y solo General lleva el chip
  it("test_scope_cards_have_trailing_arrow_and_only_general_has_icon_tile", () => {
    authenticate({ ...BASE_CLAIMS, area_access: TWO_AREAS });
    render(<HomeClient />);

    const links = screen.getAllByRole("link");
    expect(links).toHaveLength(3);
    for (const link of links) {
      expect(link.lastElementChild).toHaveAttribute("data-testid", "module-card-arrow");
    }
    const tiles = screen.getAllByTestId("scope-card-icon-tile");
    expect(tiles).toHaveLength(1);
    expect(screen.getByRole("link", { name: /^General/ })).toContainElement(tiles[0]);
    expect(classTokens(tiles[0])).toEqual(expect.arrayContaining(["bg-accent/16", "rounded-xl"]));
    // The retired chip pair must not come back on any card.
    for (const link of links) {
      expect(link.querySelector(".bg-secondary")).toBeNull();
    }
  });
});
