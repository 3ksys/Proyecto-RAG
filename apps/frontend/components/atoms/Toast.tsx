/**
 * Toast.tsx — Pure atom component.
 *
 * The app's FIRST toast primitive (identity-authz-and-areas, design.md §7
 * S3b, F.28, task 5.9). Confirmed by glob before writing this: no `Toast`,
 * `Snackbar`, or `Notification` component exists anywhere under
 * `components/**` — the only prior art is `ChatPanel.tsx`'s own inline error
 * block, which its own docstring already calls out as NOT a real toast (no
 * self-dismiss, no stacking rule, no portal).
 *
 * `role="status"` — sharing successfully is NOT an error, so this is
 * deliberately NOT `role="alert"` (mirrors `ChatPanel.tsx`'s error toast,
 * which stays `role="alert"` for the opposite reason). This atom is mounted
 * exactly ONCE, at the app-shell level (`ToastHost.tsx`, `app/(app)/layout.tsx`)
 * — never inside `ChatPanel` itself — so it can never coexist with
 * `ChatPanel`'s own `role="status"` elements (the Spinner, the feedback
 * confirmation) in the SAME render tree and cannot violate the "at most one
 * `role=status` at a time" invariant those components' own tests assert.
 *
 * "A new toast replaces the previous, never stacks": enforced by the STORE
 * (`stores/toastStore.ts` holds a single `message` field, never a queue/list),
 * not by this atom — this component only ever renders ONE toast because it is
 * only ever given one message to render.
 *
 * PURE: no hooks, no store reads, no timers (auto-dismiss timing lives in the
 * connected `ToastHost.tsx`), no HTTP calls.
 */

import { X } from "lucide-react";

export interface ToastProps {
  message: string;
  /** Omit to render without a manual dismiss control (e.g. a caller that only
   *  ever auto-dismisses). */
  onDismiss?: () => void;
}

export function Toast({ message, onDismiss }: ToastProps) {
  return (
    <div
      role="status"
      className="flex items-center gap-3 rounded-xl bg-popover px-4 py-3 text-sm text-popover-foreground shadow-m3-1"
    >
      <span>{message}</span>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Cerrar notificación"
          className="rounded p-1 text-muted-foreground hover:bg-accent hover:text-accent-foreground focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      )}
    </div>
  );
}
