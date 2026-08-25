/**
 * ToastHost.tsx — Connected organism: subscribes to `toastStore` and renders
 * the `Toast` atom (identity-authz-and-areas, design.md §7 S3b, F.28, task
 * 5.9).
 *
 * Mounted exactly ONCE, at the app-shell level (`app/(app)/layout.tsx`) —
 * NOT inside `ChatPanel` or any per-route component. That placement is what
 * keeps this toast from ever coexisting with `ChatPanel`'s own `role="status"`
 * elements in the same render tree: `ChatPanel.test.tsx`/
 * `AnswerFeedbackControls.test.tsx` mount `ChatPanel` directly (`render(<ChatPanel
 * .../>)`, no shell wrapper), so this component is never part of that tree —
 * verified by running those two suites unchanged alongside this one, not
 * assumed.
 *
 * Auto-dismiss after 4000ms — not derived from any spec (none exists for
 * this timing), a reasonable default for a success confirmation. A
 * replacement (`toastStore.show()` called again while one is showing)
 * RESTARTS the timer, matching "a new toast replaces the previous one, they
 * never stack" (design.md §7 S3b).
 *
 * THE EFFECT KEYS ON `shownAt`, NOT ON `message` (RELI-001). Keying on the
 * message made the docstring above false for the one case that actually
 * happens: two `show()` calls with an IDENTICAL string are two showings with
 * identical state, so the effect did not re-run and the second toast inherited
 * whatever was left of the first one's 4s window — it could vanish almost
 * immediately. `ShareConversationFlow` builds its message from the recipient's
 * name alone, so sharing twice with the same person inside 4s produces exactly
 * that. `shownAt` is bumped by every `show()`, so the identity of a SHOWING is
 * no longer conflated with the identity of its text.
 */

"use client";

import { useEffect } from "react";
import { Toast } from "@/components/atoms/Toast";
import { toastStore, useToastMessage, useToastShownAt } from "@/stores/toastStore";

const AUTO_DISMISS_MS = 4000;

export function ToastHost() {
  const message = useToastMessage();
  const shownAt = useToastShownAt();

  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(() => {
      toastStore.getState().dismiss();
    }, AUTO_DISMISS_MS);
    return () => clearTimeout(timer);
    // `shownAt` is the dependency that makes a repeat of the SAME message
    // restart the timer; `message` stays so the effect also reacts to the
    // null -> text transition that the guard above depends on.
  }, [shownAt, message]);

  if (!message) return null;

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-6 z-50 flex justify-center">
      <div className="pointer-events-auto">
        <Toast message={message} onDismiss={() => toastStore.getState().dismiss()} />
      </div>
    </div>
  );
}
