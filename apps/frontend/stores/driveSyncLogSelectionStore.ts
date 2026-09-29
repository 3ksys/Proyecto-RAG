/**
 * driveSyncLogSelectionStore.ts — Zustand store for the drive sync log's collection
 * selection (design D8 of `bitacora-seleccion-multiple`).
 *
 * Deliberately NOT `collectionStore` and NOT `sourcesSelectionStore`. The chat's
 * `activeCollectionId` is a single id, and the log selects "Todas", one or some: choosing
 * here MUST NOT move the chat's collection, and the chat's collection MUST NOT preselect
 * anything here. And `/sources` offers the whole resolved set while the log offers only
 * the linked collections, so sharing its selection would carry ids the log cannot ask
 * for. Separate store, separate sessionStorage key — this file never imports
 * `collectionStore`.
 *
 * Persistence: sessionStorage (NEVER localStorage — XSS rule, same as `collectionStore`).
 * Survives a reload, cleared when the tab closes. Default `"all"`: entering the log with
 * nothing remembered asks for every linked collection, present and future.
 *
 * The store is written ONLY from the selector's change handler, never while rendering: a
 * remembered id that lost its link is dropped from the REQUEST and announced, but stays
 * stored until the user changes the selection (an effect that writes the store on render
 * is a possible loop).
 *
 * Spec requirement: drive-sync-event-log
 * §la-bitacora-elige-su-propia-coleccion-y-nunca-miente-cuando-no-hay-ninguna
 */

import { createStore } from "zustand/vanilla";
import { persist, createJSONStorage } from "zustand/middleware";
import { useStore } from "zustand";
import type { CollectionSelection } from "@/lib/collectionSelection";

export const DRIVE_SYNC_LOG_SELECTION_SESSION_STORAGE_KEY =
  "mobeats_kb.drive_sync_log_collection_selection";

export interface DriveSyncLogSelectionStore {
  /** `"all"` (symbolic, includes future collections) or an explicit list of ids. */
  selection: CollectionSelection;
  setSelection: (selection: CollectionSelection) => void;
}

export function createDriveSyncLogSelectionStore() {
  return createStore<DriveSyncLogSelectionStore>()(
    persist(
      (set) => ({
        selection: "all",
        setSelection: (selection) => set({ selection }),
      }),
      {
        name: DRIVE_SYNC_LOG_SELECTION_SESSION_STORAGE_KEY,
        storage: createJSONStorage(() => sessionStorage),
        partialize: (state) => ({ selection: state.selection }),
      }
    )
  );
}

/** Singleton used by the drive sync log page. */
export const driveSyncLogSelectionStore = createDriveSyncLogSelectionStore();

/** React hook: the current drive sync log selection (re-renders on change). */
export function useDriveSyncLogCollectionSelection(): CollectionSelection {
  return useStore(driveSyncLogSelectionStore, (s) => s.selection);
}
