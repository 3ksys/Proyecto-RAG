/**
 * sourcesSelectionStore.ts — Zustand store for the `/sources` collection selection.
 *
 * Deliberately NOT `collectionStore`: that one holds the chat's `activeCollectionId`, a
 * single id. `/sources` selects "Todas", one or some, which the chat cannot represent, so
 * choosing collections here MUST NOT change the chat's collection. Separate store, separate
 * sessionStorage key — this file never imports `collectionStore`.
 *
 * Persistence: sessionStorage (NEVER localStorage — XSS rule, same as `collectionStore`).
 * Survives a reload, cleared when the tab closes. Default `"all"`: entering `/sources` with
 * nothing remembered shows every collection of the resolved set.
 *
 * Spec requirement: sources-management §seleccion-multiple-de-colecciones-en-fuentes
 */

import { createStore } from "zustand/vanilla";
import { persist, createJSONStorage } from "zustand/middleware";
import { useStore } from "zustand";
import type { SourcesCollectionSelection } from "@/lib/sourcesSelection";

export const SOURCES_SELECTION_SESSION_STORAGE_KEY = "mobeats_kb.sources_collection_selection";

export interface SourcesSelectionStore {
  /** `"all"` (symbolic, includes future collections) or an explicit list of ids. */
  selection: SourcesCollectionSelection;
  setSelection: (selection: SourcesCollectionSelection) => void;
}

export function createSourcesSelectionStore() {
  return createStore<SourcesSelectionStore>()(
    persist(
      (set) => ({
        selection: "all",
        setSelection: (selection) => set({ selection }),
      }),
      {
        name: SOURCES_SELECTION_SESSION_STORAGE_KEY,
        storage: createJSONStorage(() => sessionStorage),
        partialize: (state) => ({ selection: state.selection }),
      }
    )
  );
}

/** Singleton used by the `/sources` page. */
export const sourcesSelectionStore = createSourcesSelectionStore();

/** React hook: the current `/sources` selection (re-renders on change). */
export function useSourcesCollectionSelection(): SourcesCollectionSelection {
  return useStore(sourcesSelectionStore, (s) => s.selection);
}
