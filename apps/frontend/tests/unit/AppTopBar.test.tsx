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
 * Spec requirement: navbar-replaces-legacy-header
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
});
