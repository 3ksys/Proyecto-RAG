/**
 * AppTopBar.test.tsx — pure `navbar` organism. Fase 6 (WU-6).
 *
 * NEW in lote 13 (finding #11 of the 4R readability follow-up): this file used to
 * exist under this same name but only ever rendered `AppTopBarClient` — the pure
 * `AppTopBar` organism itself had ZERO dedicated coverage. `AppSidebar.test.tsx` had
 * the inverse problem (only ever rendered the pure `AppSidebar`, never
 * `AppSidebarClient`). Convention now applied consistently to both pairs, documented
 * in both files: the pure organism's test lives at `tests/unit/{Name}.test.tsx`
 * (this file); its client adapter's test lives at
 * `tests/unit/components/{Name}Client.test.tsx` (see
 * `tests/unit/components/AppTopBarClient.test.tsx`, the moved former content of this
 * file, and `tests/unit/components/AppSidebarClient.test.tsx` for the sibling pair).
 *
 * `AppTopBar` is "pure(-ish)" (see that file's header): it takes `name`/`roleLabel` as
 * props like `AppSidebar` takes `items`, but it also composes the self-contained
 * client component `UserMenuClient` (reads the REAL global `authStore` via
 * `useAuth()`), so this suite resets that global singleton in `beforeEach` — the same
 * isolation concern `AppSidebarClient.test.tsx` documents for the same reason.
 *
 * figma-conversation-chrome, slice a, unit 8 (navbar-topbar-presentation): adds the
 * optional `leftSlot` prop, rendered with `mr-auto` while the header container keeps
 * `justify-end` — never `justify-between` (forbidden by name in the spec; it would
 * regress the Lote 9 correction documented at the top of `AppTopBar.tsx`).
 *
 * Spec requirement: navbar-replaces-legacy-header, navbar-topbar-presentation
 */

import { describe, it, expect, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { AppTopBar } from "@/components/organisms/AppTopBar";

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
});

describe("AppTopBar", () => {
  it("test_navbar_renders_identity_block_with_given_props: renders exactly the name/role it is given, without reading any store itself", () => {
    render(<AppTopBar name="Ana García" roleLabel="Analista" />);

    expect(screen.getByText("Ana García")).toBeInTheDocument();
    expect(screen.getByText("Rol: Analista")).toBeInTheDocument();
  });

  it("test_navbar_omits_role_line_when_role_label_is_null: a null roleLabel prop omits the role line entirely, never a fabricated one", () => {
    render(<AppTopBar name="Zeus" roleLabel={null} />);

    expect(screen.getByText("Zeus")).toBeInTheDocument();
    expect(screen.queryByText(/^Rol:/)).not.toBeInTheDocument();
  });

  it("test_app_top_bar_left_slot_does_not_regress_justify_end_grouping: a populated leftSlot keeps the identity block and avatar grouped at the right, never justify-between", () => {
    render(
      <AppTopBar
        name="Ana García"
        roleLabel="Analista"
        leftSlot={<span>Conversation title</span>}
      />
    );

    const header = screen.getByRole("banner");
    expect(header).toHaveClass("justify-end");
    expect(header).not.toHaveClass("justify-between");
    expect(screen.getByText("Conversation title")).toBeInTheDocument();
    expect(screen.getByText("Ana García")).toBeInTheDocument();
  });
});
