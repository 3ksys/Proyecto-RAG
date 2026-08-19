/**
 * UserMenuClient.test.tsx — Strict TDD (RED first).
 *
 * Tests: renders nothing when !isAuthed; avatar INITIALS (2 chars, Fase 6 task 6.5/6.12
 * — `getInitial` -> `getInitials`) from name, from email (no name), from sub (no
 * name/email); clicking avatar opens menu and shows email/display name; clicking
 * "Cerrar sesión" calls logout once; click-outside closes.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { fireEvent } from "@testing-library/dom";
import userEvent from "@testing-library/user-event";

// ---------------------------------------------------------------------------
// Mock useAuth — we control what claims look like per test
// ---------------------------------------------------------------------------

const mockLogout = vi.fn().mockResolvedValue(undefined);
const mockUseAuth = vi.fn();

vi.mock("@/lib/auth/useAuth", () => ({
  useAuth: () => mockUseAuth(),
}));

// ---------------------------------------------------------------------------
// Import component AFTER the mock is set up
// ---------------------------------------------------------------------------

import { UserMenuClient } from "@/components/organisms/UserMenuClient";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeAuthState(overrides: {
  isAuthed?: boolean;
  sub?: string;
  email?: string;
  name?: string;
}) {
  const { isAuthed = true, sub = "u-1", email, name } = overrides;
  return {
    isAuthed,
    claims: isAuthed
      ? {
          sub,
          org_id: "org-1",
          project_ids: ["p-1"],
          roles: {},
          jti: "jti-x",
          exp: 9999999999,
          ...(email !== undefined ? { email } : {}),
          ...(name !== undefined ? { name } : {}),
        }
      : null,
    logout: mockLogout,
    login: vi.fn(),
    status: isAuthed ? ("authed" as const) : ("anon" as const),
  };
}

beforeEach(() => {
  vi.clearAllMocks();
});

// ---------------------------------------------------------------------------
// Scenario: renders nothing when user is not authenticated
// ---------------------------------------------------------------------------

describe("UserMenuClient — unauthenticated", () => {
  it("test_renders_nothing_when_not_authed", () => {
    mockUseAuth.mockReturnValue(makeAuthState({ isAuthed: false }));
    const { container } = render(<UserMenuClient />);
    expect(container.firstChild).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// Scenario: avatar initials derivation (2 chars — Fase 6 generalization)
// ---------------------------------------------------------------------------

describe("UserMenuClient — avatar initials", () => {
  it("test_avatar_initials_from_two_word_name", () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "María Rodríguez", email: "mr@tekiio.com" })
    );
    render(<UserMenuClient />);
    const btn = screen.getByRole("button", { name: /abrir menú de usuario/i });
    expect(btn).toHaveTextContent("MR");
  });

  it("test_avatar_initial_from_name", () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );
    render(<UserMenuClient />);
    const btn = screen.getByRole("button", { name: /abrir menú de usuario/i });
    expect(btn).toHaveTextContent("AG");
  });

  it("test_avatar_initial_from_email_when_no_name", () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ email: "zeus@tekiio.com" })
    );
    render(<UserMenuClient />);
    const btn = screen.getByRole("button", { name: /abrir menú de usuario/i });
    expect(btn).toHaveTextContent("ZE");
  });

  it("test_avatar_initial_from_sub_when_no_name_no_email", () => {
    mockUseAuth.mockReturnValue(makeAuthState({ sub: "mysub-user" }));
    render(<UserMenuClient />);
    const btn = screen.getByRole("button", { name: /abrir menú de usuario/i });
    expect(btn).toHaveTextContent("MY");
  });
});

// ---------------------------------------------------------------------------
// Scenario: clicking avatar toggles dropdown
// ---------------------------------------------------------------------------

describe("UserMenuClient — dropdown visibility", () => {
  it("test_dropdown_closed_by_default", () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );
    render(<UserMenuClient />);
    // The dropdown panel should not be visible initially
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("test_clicking_avatar_opens_dropdown_with_display_and_email", async () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );
    render(<UserMenuClient />);
    const btn = screen.getByRole("button", { name: /abrir menú de usuario/i });
    await userEvent.click(btn);

    const menu = screen.getByRole("menu");
    expect(menu).toBeInTheDocument();
    expect(within(menu).getByText("Ana García")).toBeInTheDocument();
    expect(within(menu).getByText("ana@tekiio.com")).toBeInTheDocument();
  });

  it("test_dropdown_shows_sub_as_display_when_no_name_no_email", async () => {
    mockUseAuth.mockReturnValue(makeAuthState({ sub: "u-007" }));
    render(<UserMenuClient />);
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    const menu = screen.getByRole("menu");
    expect(within(menu).getByText("u-007")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Scenario: "Cerrar sesión" calls logout once
// ---------------------------------------------------------------------------

describe("UserMenuClient — logout", () => {
  it("test_clicking_cerrar_sesion_calls_logout_once", async () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );
    render(<UserMenuClient />);
    // Open the menu
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    // Click logout (role="menuitem" on the button element)
    const logoutBtn = screen.getByRole("menuitem", { name: /cerrar sesión/i });
    await userEvent.click(logoutBtn);

    expect(mockLogout).toHaveBeenCalledTimes(1);
  });
});

// ---------------------------------------------------------------------------
// Scenario: click-outside closes the dropdown
// ---------------------------------------------------------------------------

describe("UserMenuClient — click-outside", () => {
  it("test_click_outside_closes_dropdown", async () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );
    render(
      <div>
        <div data-testid="outside">Outside</div>
        <UserMenuClient />
      </div>
    );
    // Open menu
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    expect(screen.getByRole("menu")).toBeInTheDocument();

    // Click outside (camelCase per testing-library API)
    fireEvent.mouseDown(screen.getByTestId("outside"));
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });
});
