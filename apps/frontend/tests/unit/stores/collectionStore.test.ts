/**
 * collectionStore.test.ts — shared active-collection store (used by chat F2 + sources F3).
 *
 * Includes persistence tests: verifies sessionStorage is written and NOT localStorage.
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { createCollectionStore, type CollectionStore, COLLECTION_SESSION_STORAGE_KEY } from "@/stores/collectionStore";
import type { StoreApi } from "zustand";

let store: StoreApi<CollectionStore>;

beforeEach(() => {
  // Start with a clean sessionStorage for each test
  sessionStorage.clear();
  store = createCollectionStore();
});

afterEach(() => {
  sessionStorage.clear();
});

describe("collectionStore", () => {
  it("starts with no active collection", () => {
    expect(store.getState().activeCollectionId).toBeNull();
  });

  it("setActiveCollectionId selects a collection", () => {
    store.getState().setActiveCollectionId("col-1");
    expect(store.getState().activeCollectionId).toBe("col-1");
  });

  it("setActiveCollectionId replaces the previous selection", () => {
    store.getState().setActiveCollectionId("col-1");
    store.getState().setActiveCollectionId("col-2");
    expect(store.getState().activeCollectionId).toBe("col-2");
  });

  it("clear resets the active collection", () => {
    store.getState().setActiveCollectionId("col-1");
    store.getState().clear();
    expect(store.getState().activeCollectionId).toBeNull();
  });
});

describe("collectionStore — persistence", () => {
  it("writes activeCollectionId to sessionStorage (NOT localStorage) on selection", () => {
    const localStorageSpy = vi.spyOn(localStorage, "setItem");

    store.getState().setActiveCollectionId("col-persist-1");

    // sessionStorage MUST have the persisted value
    const raw = sessionStorage.getItem(COLLECTION_SESSION_STORAGE_KEY);
    expect(raw).not.toBeNull();
    const parsed = JSON.parse(raw!);
    expect(parsed.state?.activeCollectionId).toBe("col-persist-1");

    // localStorage MUST NOT have been written
    expect(localStorageSpy).not.toHaveBeenCalled();

    localStorageSpy.mockRestore();
  });

  it("restores activeCollectionId from sessionStorage when a new store is created", () => {
    // Simulate a previous session: write the persisted state directly
    const persistedValue = JSON.stringify({
      state: { activeCollectionId: "col-from-storage" },
      version: 0,
    });
    sessionStorage.setItem(COLLECTION_SESSION_STORAGE_KEY, persistedValue);

    // Create a new store instance (simulates page reload)
    const freshStore = createCollectionStore();

    // Zustand persist rehydrates synchronously from storage on creation
    expect(freshStore.getState().activeCollectionId).toBe("col-from-storage");
  });

  it("clear removes activeCollectionId from sessionStorage", () => {
    store.getState().setActiveCollectionId("col-1");
    store.getState().clear();

    const raw = sessionStorage.getItem(COLLECTION_SESSION_STORAGE_KEY);
    // After clear the key may not exist, or the stored state must be null
    if (raw !== null) {
      const parsed = JSON.parse(raw);
      expect(parsed.state?.activeCollectionId).toBeNull();
    } else {
      expect(raw).toBeNull();
    }
  });
});
