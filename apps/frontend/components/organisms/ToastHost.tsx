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
 * replacement message (`toastStore.show()` called again while one is
 * showing) RESTARTS the timer from the new message, matching "a new toast
 * replaces the previous one, they never stack" (design.md §7 S3b) — the
 * effect below re-runs whenever `message` changes, clearing the previous
 * timer first.
 */

"use client";

import { useEffect } from "react";
import { Toast } from "@/components/atoms/Toast";
import { toastStore, useToastMessage } from "@/stores/toastStore";

const AUTO_DISMISS_MS = 4000;

export function ToastHost() {
  const message = useToastMessage();

  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(() => {
      toastStore.getState().dismiss();
    }, AUTO_DISMISS_MS);
    return () => clearTimeout(timer);
  }, [message]);

  if (!message) return null;

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-6 z-50 flex justify-center">
      <div className="pointer-events-auto">
        <Toast message={message} onDismiss={() => toastStore.getState().dismiss()} />
      </div>
    </div>
  );
}
