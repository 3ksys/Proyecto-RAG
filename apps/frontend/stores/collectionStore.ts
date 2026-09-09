/**
 * collectionStore.ts — Zustand store for the active collection selection.
 *
 * Shared between the chat (F2) and sources (F3) flows: the CollectionSelector sets the
 * active collection; chat/sources read it to scope their requests (collection_id). Plain
 * client state — no HTTP, no token (those live in lib/api and lib/auth respectively).
 *
 * Persistence: sessionStorage (NEVER localStorage — XSS rule, mirrors authStore AD-B6-2).
 * Key: "mobeats_kb.active_collection" (renamed from "mobeats_kb.active_project" by
 * adr-040-rename-restante — accepted cost: every open tab loses its selection once, on
 * the deployment of that rename; there is no sessionStorage migration between keys).
 * Survives page reload; cleared when the tab/window is closed.
 */

import { createStore } from "zustand/vanilla";
import { persist, createJSONStorage } from "zustand/middleware";
import { useStore } from "zustand";

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

export const COLLECTION_SESSION_STORAGE_KEY = "mobeats_kb.active_collection";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface CollectionStore {
  /** The currently selected collection id, or null if none chosen yet. */
  activeCollectionId: string | null;
  /** Select the active collection. */
  setActiveCollectionId: (collectionId: string) => void;
  /** Clear the active collection (e.g. on logout). */
  clear: () => void;
}

// ---------------------------------------------------------------------------
// Store factory (vanilla — framework-agnostic; supports test isolation)
// ---------------------------------------------------------------------------

export function createCollectionStore() {
  return createStore<CollectionStore>()(
    persist(
      (set) => ({
        activeCollectionId: null,
        setActiveCollectionId: (collectionId: string) =>
          set({ activeCollectionId: collectionId }),
        clear: () => set({ activeCollectionId: null }),
      }),
      {
        name: COLLECTION_SESSION_STORAGE_KEY,
        // sessionStorage: survives reload, cleared on tab close — NEVER localStorage
        storage: createJSONStorage(() => sessionStorage),
        // Only persist the selection itself — actions are pure functions, no need to persist
        partialize: (state) => ({ activeCollectionId: state.activeCollectionId }),
      }
    )
  );
}

// Singleton instance used by hooks/components.
export const collectionStore = createCollectionStore();

/** React hook: the active collection id (re-renders on change). */
export function useActiveCollectionId(): string | null {
  return useStore(collectionStore, (s) => s.activeCollectionId);
}
