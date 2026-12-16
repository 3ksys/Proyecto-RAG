/**
 * AppNav.test.tsx — Strict TDD (RED first)
 *
 * Spec: T1-18/T1-19 — AppNav pure molecule
 *
 * Tests:
 *   test_appnav_renders_link_to_chat
 *   test_appnav_renders_link_to_sources
 *   test_appnav_active_link_has_aria_current_page
 *   test_appnav_inactive_link_has_no_aria_current
 *   test_appnav_is_pure_no_react_query_import
 *   test_appnav_is_pure_no_zustand_import
 *   test_appnav_is_pure_no_lib_api_import
 *   test_appnav_renders_without_any_provider
 *   test_app_nav_never_marks_more_than_one_item_current_when_hrefs_collide
 *   test_app_nav_marks_the_single_match_current_when_hrefs_do_not_collide
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";

// --- T1-18 RED: import AppNav before it exists (this will fail until created) ---
import { AppNav } from "@/components/molecules/AppNav";

const defaultItems = [
  { href: "/chat", label: "Chat" },
  { href: "/sources", label: "Fuentes" },
];

describe("AppNav", () => {
  it("test_appnav_renders_link_to_chat", () => {
    render(<AppNav items={defaultItems} activePath="/chat" />);
    const chatLink = screen.getByRole("link", { name: /Chat/i });
    expect(chatLink).toBeInTheDocument();
    expect(chatLink).toHaveAttribute("href", "/chat");
  });

  it("test_appnav_renders_link_to_sources", () => {
    render(<AppNav items={defaultItems} activePath="/chat" />);
    const sourcesLink = screen.getByRole("link", { name: /Fuentes/i });
    expect(sourcesLink).toBeInTheDocument();
    expect(sourcesLink).toHaveAttribute("href", "/sources");
  });

  it("test_appnav_active_link_has_aria_current_page", () => {
    render(<AppNav items={defaultItems} activePath="/chat" />);
    const chatLink = screen.getByRole("link", { name: /Chat/i });
    expect(chatLink).toHaveAttribute("aria-current", "page");
  });

  it("test_appnav_inactive_link_has_no_aria_current", () => {
    render(<AppNav items={defaultItems} activePath="/chat" />);
    const sourcesLink = screen.getByRole("link", { name: /Fuentes/i });
    // inactive: aria-current must be absent or not "page"
    const ariaCurrent = sourcesLink.getAttribute("aria-current");
    expect(ariaCurrent).not.toBe("page");
  });

  it("test_appnav_active_path_sources", () => {
    render(<AppNav items={defaultItems} activePath="/sources" />);
    const sourcesLink = screen.getByRole("link", { name: /Fuentes/i });
    expect(sourcesLink).toHaveAttribute("aria-current", "page");
    const chatLink = screen.getByRole("link", { name: /Chat/i });
    expect(chatLink).not.toHaveAttribute("aria-current", "page");
  });

  it("test_appnav_renders_without_any_provider", () => {
    // Must render without any store/QueryClient/Auth provider
    expect(() =>
      render(<AppNav items={defaultItems} activePath="/chat" />)
    ).not.toThrow();
    expect(screen.getByRole("link", { name: /Chat/i })).toBeInTheDocument();
  });

  it("test_appnav_is_pure_no_react_query_import", () => {
    // Purity check: AppNav must render without QueryClient/QueryClientProvider.
    // If it imported react-query hooks, this would throw "No QueryClient set".
    expect(() =>
      render(<AppNav items={defaultItems} activePath="/chat" />)
    ).not.toThrow();
    // Both links present — proves it fully rendered
    expect(screen.getAllByRole("link")).toHaveLength(2);
  });

  it("test_appnav_is_pure_no_zustand_import", () => {
    // Purity check: AppNav must render without any Zustand store/provider.
    // If it imported a zustand store, it would either error or need a provider.
    expect(() =>
      render(<AppNav items={defaultItems} activePath="/sources" />)
    ).not.toThrow();
    // Active path correctly reflected without store — pure prop-driven
    const sourcesLink = screen.getByRole("link", { name: /Fuentes/i });
    expect(sourcesLink).toHaveAttribute("aria-current", "page");
  });

  // -------------------------------------------------------------------------
  // Fase 6 (WU-6): generalization — `icon` and `orientation` are both OPTIONAL,
  // default behavior (no icon, horizontal) must stay exactly as tested above.
  // -------------------------------------------------------------------------

  it("test_appnav_renders_optional_icon_per_item", () => {
    const itemsWithIcons = [
      {
        href: "/chat",
        label: "Chat",
        icon: <span data-testid="chat-icon">i</span>,
      },
      { href: "/sources", label: "Fuentes" },
    ];
    render(<AppNav items={itemsWithIcons} activePath="/chat" />);

    expect(screen.getByTestId("chat-icon")).toBeInTheDocument();
    // The item without an icon prop still renders fine — icon is optional
    expect(
      screen.getByRole("link", { name: /Fuentes/i })
    ).toBeInTheDocument();
  });

  it("test_appnav_defaults_to_horizontal_orientation_when_omitted", () => {
    const { container } = render(
      <AppNav items={defaultItems} activePath="/chat" />
    );
    const nav = container.querySelector("nav");
    expect(nav?.className).toMatch(/flex-row|items-center/);
    expect(nav?.className).not.toMatch(/flex-col/);
  });

  it("test_appnav_renders_vertical_orientation_when_requested", () => {
    const { container } = render(
      <AppNav
        items={defaultItems}
        activePath="/chat"
        orientation="vertical"
      />
    );
    const nav = container.querySelector("nav");
    expect(nav?.className).toMatch(/flex-col/);
    // Both links still render regardless of orientation
    expect(screen.getAllByRole("link")).toHaveLength(2);
  });

  it("test_appnav_no_longer_uses_hardcoded_text_white_literal", () => {
    render(<AppNav items={defaultItems} activePath="/chat" />);
    const chatLink = screen.getByRole("link", { name: /Chat/i });
    const sourcesLink = screen.getByRole("link", { name: /Fuentes/i });
    expect(chatLink.className).not.toMatch(/text-white/);
    expect(sourcesLink.className).not.toMatch(/text-white/);
  });

  // -------------------------------------------------------------------------
  // figma-conversation-chrome, slice a, unit 5: app-nav-supports-icon-only-
  // rendering. Optional `iconOnly`, defaulting to `false` — today's exact
  // behaviour, following the same precedent as `icon`/`orientation` above.
  // -------------------------------------------------------------------------

  it("test_app_nav_icon_only_hides_label_text_but_keeps_accessible_name", () => {
    // Decorative icon carries no text content (aria-hidden), matching how a
    // real icon component (e.g. an svg) renders — isolates this assertion
    // to the label-hiding behaviour under test, not icon-text contamination
    // of the accessible name (a separate, pre-existing concern this unit
    // does not touch).
    const itemsWithIcon = [
      {
        href: "/chat",
        label: "Chat",
        icon: (
          <span data-testid="chat-icon" aria-hidden="true">
            •
          </span>
        ),
      },
    ];
    render(<AppNav items={itemsWithIcon} activePath="/chat" iconOnly />);

    // Accessible name still resolves — the aria-current exclusivity logic
    // (untouched) still finds the link by its role and name.
    expect(screen.getByRole("link", { name: "Chat" })).toBeInTheDocument();

    // The only DOM node carrying the label text is visually hidden
    // (sr-only), so no visible text node reads "Chat".
    const labelNode = screen.getByText("Chat");
    expect(labelNode.className).toMatch(/sr-only/);
  });

  it("test_app_nav_default_rendering_unchanged_without_icon_only_prop", () => {
    render(<AppNav items={defaultItems} activePath="/chat" />);
    const chatLink = screen.getByRole("link", { name: /Chat/i });
    expect(chatLink).toBeInTheDocument();

    // Label text renders visibly — no sr-only class — exactly as before.
    const labelNode = screen.getByText("Chat");
    expect(labelNode.className).not.toMatch(/sr-only/);
  });

  // frontend-design-system §aria-current-exclusivity. No production nav has colliding
  // hrefs today (the `/chat` two-module case left with the sidebar redesign), so the
  // collision is built here: the guard is a property of AppNav, not of today's data.
  it("test_app_nav_never_marks_more_than_one_item_current_when_hrefs_collide", () => {
    const collidingItems = [
      { href: "/chat", label: "Consultas" },
      { href: "/chat", label: "Asistente" },
      { href: "/sources", label: "Fuentes" },
    ];
    const { container } = render(<AppNav items={collidingItems} activePath="/chat" />);

    expect(container.querySelectorAll('[aria-current="page"]')).toHaveLength(0);
    // The visual "active" styling stays on EVERY matching item, independent of ARIA.
    expect(screen.getByRole("link", { name: "Consultas" }).className).toMatch(/font-semibold/);
    expect(screen.getByRole("link", { name: "Asistente" }).className).toMatch(/font-semibold/);
    expect(screen.getByRole("link", { name: "Fuentes" }).className).not.toMatch(/font-semibold/);
  });

  it("test_app_nav_marks_the_single_match_current_when_hrefs_do_not_collide", () => {
    const { container } = render(<AppNav items={defaultItems} activePath="/chat" />);

    const current = container.querySelectorAll('[aria-current="page"]');
    expect(current).toHaveLength(1);
    expect(current[0]).toHaveTextContent("Chat");
  });
});
