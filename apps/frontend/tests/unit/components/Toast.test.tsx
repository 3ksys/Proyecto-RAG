/**
 * Toast.test.tsx — Strict TDD (RED first).
 *
 * The app's FIRST toast primitive (identity-authz-and-areas, design.md §7
 * S3b, F.28, task 5.9). `role="status"` — sharing successfully is NOT an
 * error, so this is deliberately NOT `role="alert"` (mirrors `ChatPanel.tsx`'s
 * own "at most one role=status at a time" precedence rule; this atom is
 * mounted at the app-shell level, see `ToastHost.tsx`, so it never coexists
 * with `ChatPanel`'s own status elements in the SAME render tree — verified
 * in `ToastHost.test.tsx`/`app-layout.test.tsx`, not assumed).
 *
 * PURE atom: no hooks besides none, no store reads, no timers — auto-dismiss
 * timing lives in the connected `ToastHost.tsx`, not here.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Toast } from "@/components/atoms/Toast";

describe("Toast", () => {
  it("test_toast_renders_the_message_with_role_status", () => {
    render(<Toast message="Conversación compartida con Valentina Castro" />);

    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("Conversación compartida con Valentina Castro");
  });

  it("test_toast_renders_no_dismiss_button_when_onDismiss_is_not_supplied", () => {
    render(<Toast message="Listo" />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("test_toast_renders_a_dismiss_button_that_calls_onDismiss_when_supplied", async () => {
    const user = userEvent.setup();
    const onDismiss = vi.fn();
    render(<Toast message="Listo" onDismiss={onDismiss} />);

    await user.click(screen.getByRole("button", { name: /cerrar/i }));
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });
});
