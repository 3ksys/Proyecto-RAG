/**
 * toastStore.ts — Zustand store for the app's single toast slot (identity-
 * authz-and-areas, design.md §7 S3b, F.28, task 5.9).
 *
 * Ephemeral, in-memory only — UNLIKE `authStore`/`projectStore`, this is NOT
 * persisted to sessionStorage: a toast surviving a page reload makes no
 * sense (it is feedback about an action that already happened in THIS
 * session).
 *
 * Holds a single `message: string | null` field, never a queue/list — "a new
 * toast replaces the previous one, they never stack" (design.md §7 S3b) is
 * enforced BY this shape: `show()` always overwrites the one slot.
 *
 * Vanilla store factory (mirrors `projectStore.ts`'s `createProjectStore`)
 * so tests can create an isolated instance instead of sharing the module
 * singleton.
 */

import { createStore } from "zustand/vanilla";
import { useStore } from "zustand";

export interface ToastStore {
  message: string | null;
  /** Sets the message, REPLACING whatever was showing (never queues). */
  show: (message: string) => void;
  /** Clears the current message. */
  dismiss: () => void;
}

export function createToastStore() {
  return createStore<ToastStore>()((set) => ({
    message: null,
    show: (message: string) => set({ message }),
    dismiss: () => set({ message: null }),
  }));
}

// Singleton instance used by hooks/components.
export const toastStore = createToastStore();

/** React hook: the current toast message (re-renders on change). */
export function useToastMessage(): string | null {
  return useStore(toastStore, (s) => s.message);
}
