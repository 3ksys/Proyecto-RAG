/**
 * projectStore.ts — Zustand store for the active project selection.
 *
 * Shared between the chat (F2) and sources (F3) flows: the ProjectSelector sets the
 * active project; chat/sources read it to scope their requests (project_id). Plain
 * client state — no HTTP, no token (those live in lib/api and lib/auth respectively).
 *
 * Persistence: sessionStorage (NEVER localStorage — XSS rule, mirrors authStore AD-B6-2).
 * Key: "mobeats_kb.active_project".
 * Survives page reload; cleared when the tab/window is closed.
 */

import { createStore } from "zustand/vanilla";
import { persist, createJSONStorage } from "zustand/middleware";
import { useStore } from "zustand";

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

export const PROJECT_SESSION_STORAGE_KEY = "mobeats_kb.active_project";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface ProjectStore {
  /** The currently selected project id, or null if none chosen yet. */
  activeProjectId: string | null;
  /** Select the active project. */
  setActiveProjectId: (projectId: string) => void;
  /** Clear the active project (e.g. on logout). */
  clear: () => void;
}

// ---------------------------------------------------------------------------
// Store factory (vanilla — framework-agnostic; supports test isolation)
// ---------------------------------------------------------------------------

export function createProjectStore() {
  return createStore<ProjectStore>()(
    persist(
      (set) => ({
        activeProjectId: null,
        setActiveProjectId: (projectId: string) => set({ activeProjectId: projectId }),
        clear: () => set({ activeProjectId: null }),
      }),
      {
        name: PROJECT_SESSION_STORAGE_KEY,
        // sessionStorage: survives reload, cleared on tab close — NEVER localStorage
        storage: createJSONStorage(() => sessionStorage),
        // Only persist the selection itself — actions are pure functions, no need to persist
        partialize: (state) => ({ activeProjectId: state.activeProjectId }),
      }
    )
  );
}

// Singleton instance used by hooks/components.
export const projectStore = createProjectStore();

/** React hook: the active project id (re-renders on change). */
export function useActiveProjectId(): string | null {
  return useStore(projectStore, (s) => s.activeProjectId);
}
