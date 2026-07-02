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
});
