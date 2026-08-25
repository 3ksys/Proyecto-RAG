/**
 * ToastHost.test.tsx — Strict TDD (RED first).
 *
 * Connected organism: subscribes to `toastStore` (`useToastMessage`) and
 * renders the `Toast` atom when a message is set. Owns the auto-dismiss
 * timer (4000ms — not derived from any spec, a reasonable default; documented
 * here rather than guessed silently) and the manual dismiss button, both of
 * which call `toastStore`'s `dismiss()`.
 *
 * Mounted exactly ONCE, at the app-shell level (`app/(app)/layout.tsx`) — see
 * that file's own test for placement, not this one (this file only covers
 * the component's own show/auto-dismiss/manual-dismiss/replace behavior in
 * isolation).
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, screen, act, fireEvent } from "@testing-library/react";
import { ToastHost } from "@/components/organisms/ToastHost";
import { toastStore } from "@/stores/toastStore";

describe("ToastHost", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    // Reset the module SINGLETON between tests — this component deliberately
    // consumes the real module export (not an injectable prop), matching
    // `authStore`/`projectStore`'s own singleton-store convention.
    toastStore.getState().dismiss();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("test_toast_host_renders_nothing_when_no_message_is_set", () => {
    render(<ToastHost />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("test_toast_host_renders_the_toast_when_the_store_shows_a_message", () => {
    render(<ToastHost />);

    act(() => {
      toastStore.getState().show("Conversación compartida con Valentina Castro");
    });

    expect(screen.getByRole("status")).toHaveTextContent(
      "Conversación compartida con Valentina Castro"
    );
  });

  it("test_toast_host_auto_dismisses_after_4000ms", () => {
    render(<ToastHost />);

    act(() => {
      toastStore.getState().show("Listo");
    });
    expect(screen.getByRole("status")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(4000);
    });

    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(toastStore.getState().message).toBeNull();
  });

  it("test_toast_host_manual_dismiss_clears_the_store_immediately", () => {
    // fireEvent (not userEvent): userEvent's internal delay does not mix well
    // with fake timers here, and this interaction needs no real-time delay to
    // be meaningful — a plain click event is all `onDismiss` reacts to.
    render(<ToastHost />);

    act(() => {
      toastStore.getState().show("Listo");
    });

    fireEvent.click(screen.getByRole("button", { name: /cerrar/i }));

    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(toastStore.getState().message).toBeNull();
  });

  it("test_toast_host_a_replacement_message_resets_the_auto_dismiss_timer", () => {
    render(<ToastHost />);

    act(() => {
      toastStore.getState().show("Primero");
    });
    act(() => {
      vi.advanceTimersByTime(3000);
    });
    act(() => {
      toastStore.getState().show("Segundo");
    });
    act(() => {
      vi.advanceTimersByTime(3000);
    });

    // 3000ms since "Segundo" replaced "Primero" -- still under the 4000ms bound,
    // so it must still be visible (the timer restarted, it did not keep counting
    // from "Primero"'s original show()).
    expect(screen.getByRole("status")).toHaveTextContent("Segundo");

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
