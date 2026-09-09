/**
 * toastStore.ts — Zustand store for the app's single toast slot (identity-
 * authz-and-areas, design.md §7 S3b, F.28, task 5.9).
 *
 * Ephemeral, in-memory only — UNLIKE `authStore`/`collectionStore`, this is NOT
 * persisted to sessionStorage: a toast surviving a page reload makes no
 * sense (it is feedback about an action that already happened in THIS
 * session).
 *
 * Holds a single `message: string | null` field, never a queue/list — "a new
 * toast replaces the previous one, they never stack" (design.md §7 S3b) is
 * enforced BY this shape: `show()` always overwrites the one slot.
 *
 * It ALSO holds `shownAt`, a counter bumped on every `show()`. That exists
 * because the message alone cannot identify a showing (RELI-001): `show("X")`
 * twice in a row is two distinct toasts with identical state, so a consumer
 * keying an effect on `message` sees no change and never restarts its
 * auto-dismiss timer. That is not hypothetical — `ShareConversationFlow`
 * builds its message from the recipient's name alone, so sharing twice with
 * the same person produces byte-identical strings.
 *
 * Vanilla store factory (mirrors `collectionStore.ts`'s `createCollectionStore`)
 * so tests can create an isolated instance instead of sharing the module
 * singleton.
 */

import { createStore } from "zustand/vanilla";
import { useStore } from "zustand";

export interface ToastStore {
  message: string | null;
  /**
   * Monotonic counter identifying the CURRENT showing. Changes on every
   * `show()`, including one whose message equals the previous one — that is
   * the entire reason it exists. Consumers key their timers on this, never on
   * `message`. `0` means "nothing has been shown".
   */
  shownAt: number;
  /** Sets the message, REPLACING whatever was showing (never queues). */
  show: (message: string) => void;
  /** Clears the current message. */
  dismiss: () => void;
}

export function createToastStore() {
  return createStore<ToastStore>()((set) => ({
    message: null,
    shownAt: 0,
    show: (message: string) =>
      set((state) => ({ message, shownAt: state.shownAt + 1 })),
    dismiss: () => set({ message: null }),
  }));
}

// Singleton instance used by hooks/components.
export const toastStore = createToastStore();

/** React hook: the current toast message (re-renders on change). */
export function useToastMessage(): string | null {
  return useStore(toastStore, (s) => s.message);
}

/**
 * React hook: the id of the current showing. Separate hook rather than a
 * `{ message, shownAt }` selector on purpose — returning a fresh object from a
 * zustand selector re-renders on every store write regardless of equality.
 */
export function useToastShownAt(): number {
  return useStore(toastStore, (s) => s.shownAt);
}
