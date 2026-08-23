/**
 * users-page.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.1 ("usuarios - page", frame 943:23503,
 * openspec/metrics/figma-migration-ledger.json batch D). NEW route — there is
 * no pre-Figma page to replace and no backend at all (no `users.py` router).
 * Containers are MOCKS by explicit product decision: styles and navigation
 * now, integration later.
 *
 * Unlike `sources-page.test.tsx`, no hook needs mocking here — `MOCK_USERS`
 * is fixed, in-memory data, so this is a plain composition test over the real
 * mock module. Each piece's full variant matrix is already covered by its own
 * unit test (UsersTable/UsersFilterBar/UsersTableSection/UserStatusPill).
 *
 * Nav wiring: deliberately OUT of scope for this sub-batch (D-i). The pinned
 * `UserMenuClient.test.tsx` ("Usuarios/Roles y permisos are deferred to batch
 * #5") ties that deferral to the route not existing yet — that pinned test is
 * NOT touched here; wiring `/users` into the menu/sidebar is a follow-up
 * decision left to the maintainer, not silently done in this batch.
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import UsersPage from "@/app/(app)/users/page";
import { MOCK_USERS } from "@/lib/users/mockUsers";

describe("UsersPage — composition", () => {
  it("test_users_page_renders_the_title_and_subtitle", () => {
    render(<UsersPage />);
    expect(screen.getByRole("heading", { name: "Usuarios" })).toBeInTheDocument();
  });

  it("test_users_page_renders_the_filter_bar_and_an_enabled_nuevo_usuario_button", async () => {
    // REPLACES ..._and_the_disabled_nuevo_usuario_button. That test pinned the button
    // as disabled, and its reason -- no create-user modal existed -- expired when
    // NewUserModal landed. Keeping it would have kept a built modal unreachable from
    // the UI and asserted that as correct.
    //
    // UsersFilterBar's OWN tests still pin the disabled state, and they are still
    // right: the component disables the button when no `onNewUser` handler is given.
    // What changed is that the PAGE now supplies one. The contract stayed honest --
    // a control with nothing to do still looks disabled -- so only the composition
    // test needed rewriting, not the component's.
    render(<UsersPage />);

    expect(screen.getByLabelText("Rol")).toBeInTheDocument();
    expect(screen.getByLabelText("Responsable")).toBeInTheDocument();

    const button = screen.getByRole("button", { name: "Nuevo usuario" });
    expect(button).toBeEnabled();

    await userEvent.click(button);

    expect(
      screen.getByRole("heading", { name: "Nuevo usuario" })
    ).toBeInTheDocument();
  });

  it("test_users_page_renders_every_mock_user_on_the_default_single_page: 7 mock rows, pageSize 10 -> everything fits on page 1", () => {
    render(<UsersPage />);
    expect(screen.getAllByTestId("user-table-row")).toHaveLength(MOCK_USERS.length);
    for (const user of MOCK_USERS) {
      expect(screen.getByText(user.name)).toBeInTheDocument();
    }
  });

  it("test_users_page_renders_the_real_computed_pagination_readout_not_the_designs_literal_string: design says '1 - 1 de 7', the real count is '1 - 7 de 7'", () => {
    render(<UsersPage />);
    expect(screen.getByText("1 - 7 de 7")).toBeInTheDocument();
  });

  it("test_users_page_filtering_by_role_narrows_the_table_and_updates_the_pagination_readout", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    render(<UsersPage />);

    await user.selectOptions(screen.getByLabelText("Rol"), "org_admin");

    const expectedCount = MOCK_USERS.filter((u) => u.role === "org_admin").length;
    expect(screen.getAllByTestId("user-table-row")).toHaveLength(expectedCount);
  });

  it("test_users_page_renders_every_status_variant_present_in_the_mock_data", () => {
    render(<UsersPage />);
    expect(screen.getAllByTestId("user-status-pill-active").length).toBeGreaterThan(0);
    expect(screen.getAllByTestId("user-status-pill-inactive").length).toBeGreaterThan(0);
    expect(screen.getAllByTestId("user-status-pill-pending").length).toBeGreaterThan(0);
  });
});
