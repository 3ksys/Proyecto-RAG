/**
 * projectStore.test.ts — shared active-project store (used by chat F2 + sources F3).
 *
 * Includes persistence tests: verifies sessionStorage is written and NOT localStorage.
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { createProjectStore, type ProjectStore, PROJECT_SESSION_STORAGE_KEY } from "@/stores/projectStore";
import type { StoreApi } from "zustand";

let store: StoreApi<ProjectStore>;

beforeEach(() => {
  // Start with a clean sessionStorage for each test
  sessionStorage.clear();
  store = createProjectStore();
});

afterEach(() => {
  sessionStorage.clear();
});

describe("projectStore", () => {
  it("starts with no active project", () => {
    expect(store.getState().activeProjectId).toBeNull();
  });

  it("setActiveProjectId selects a project", () => {
    store.getState().setActiveProjectId("proj-1");
    expect(store.getState().activeProjectId).toBe("proj-1");
  });

  it("setActiveProjectId replaces the previous selection", () => {
    store.getState().setActiveProjectId("proj-1");
    store.getState().setActiveProjectId("proj-2");
    expect(store.getState().activeProjectId).toBe("proj-2");
  });

  it("clear resets the active project", () => {
    store.getState().setActiveProjectId("proj-1");
    store.getState().clear();
    expect(store.getState().activeProjectId).toBeNull();
  });
});

describe("projectStore — persistence", () => {
  it("writes activeProjectId to sessionStorage (NOT localStorage) on selection", () => {
    const localStorageSpy = vi.spyOn(localStorage, "setItem");

    store.getState().setActiveProjectId("proj-persist-1");

    // sessionStorage MUST have the persisted value
    const raw = sessionStorage.getItem(PROJECT_SESSION_STORAGE_KEY);
    expect(raw).not.toBeNull();
    const parsed = JSON.parse(raw!);
    expect(parsed.state?.activeProjectId).toBe("proj-persist-1");

    // localStorage MUST NOT have been written
    expect(localStorageSpy).not.toHaveBeenCalled();

    localStorageSpy.mockRestore();
  });

  it("restores activeProjectId from sessionStorage when a new store is created", () => {
    // Simulate a previous session: write the persisted state directly
    const persistedValue = JSON.stringify({
      state: { activeProjectId: "proj-from-storage" },
      version: 0,
    });
    sessionStorage.setItem(PROJECT_SESSION_STORAGE_KEY, persistedValue);

    // Create a new store instance (simulates page reload)
    const freshStore = createProjectStore();

    // Zustand persist rehydrates synchronously from storage on creation
    expect(freshStore.getState().activeProjectId).toBe("proj-from-storage");
  });

  it("clear removes activeProjectId from sessionStorage", () => {
    store.getState().setActiveProjectId("proj-1");
    store.getState().clear();

    const raw = sessionStorage.getItem(PROJECT_SESSION_STORAGE_KEY);
    // After clear the key may not exist, or the stored state must be null
    if (raw !== null) {
      const parsed = JSON.parse(raw);
      expect(parsed.state?.activeProjectId).toBeNull();
    } else {
      expect(raw).toBeNull();
    }
  });
});
