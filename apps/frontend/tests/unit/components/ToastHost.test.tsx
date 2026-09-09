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
    // `authStore`/`collectionStore`'s own singleton-store convention.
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

  it("test_toast_host_an_identical_replacement_message_also_resets_the_timer", () => {
    // RELI-001. The test above uses two DIFFERENT strings, which is the case a
    // `[message]`-keyed effect and a `[shownAt]`-keyed one AGREE on: the message
    // changed, so both restart. It could not fail against the bug.
    //
    // This is the case that discriminates. `ShareConversationFlow` builds its
    // toast from the recipient's name alone, so sharing twice with the same
    // person inside the 4s window produces byte-identical strings. Keyed on
    // `message`, React sees no dependency change, does not re-run the effect,
    // and the SECOND confirmation inherits the remainder of the FIRST one's
    // window -- here, 1000ms instead of 4000ms.
    render(<ToastHost />);

    const SAME = "Conversación compartida con Valentina Castro.";

    act(() => {
      toastStore.getState().show(SAME);
    });
    act(() => {
      vi.advanceTimersByTime(3000);
    });
    act(() => {
      toastStore.getState().show(SAME);
    });
    act(() => {
      vi.advanceTimersByTime(3000);
    });

    // 3000ms since the SECOND show(). Under `[message]` the original timer would
    // have fired at 4000ms total and this would already be gone.
    expect(screen.getByRole("status")).toHaveTextContent(SAME);

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
