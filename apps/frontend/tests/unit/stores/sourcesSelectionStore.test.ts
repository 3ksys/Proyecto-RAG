/**
 * sourcesSelectionStore.test.ts — the `/sources` collection selection
 * (sources-management §seleccion-multiple-de-colecciones-en-fuentes).
 *
 * Its own store and its own sessionStorage key: the chat's `activeCollectionId`
 * (`collectionStore`) MUST NOT be read or written by it.
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import {
  createSourcesSelectionStore,
  SOURCES_SELECTION_SESSION_STORAGE_KEY,
} from "@/stores/sourcesSelectionStore";
import { COLLECTION_SESSION_STORAGE_KEY, createCollectionStore } from "@/stores/collectionStore";

beforeEach(() => {
  sessionStorage.clear();
});

afterEach(() => {
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("sourcesSelectionStore", () => {
  it("test_sources_selection_defaults_to_all", () => {
    const store = createSourcesSelectionStore();
    expect(store.getState().selection).toBe("all");
  });

  it("test_sources_selection_persists_in_session_storage_under_its_own_key", () => {
    const localStorageSpy = vi.spyOn(localStorage, "setItem");
    const store = createSourcesSelectionStore();

    store.getState().setSelection(["c2"]);

    expect(SOURCES_SELECTION_SESSION_STORAGE_KEY).toBe("mobeats_kb.sources_collection_selection");
    expect(SOURCES_SELECTION_SESSION_STORAGE_KEY).not.toBe(COLLECTION_SESSION_STORAGE_KEY);
    const raw = sessionStorage.getItem(SOURCES_SELECTION_SESSION_STORAGE_KEY);
    expect(JSON.parse(raw!).state).toEqual({ selection: ["c2"] });
    expect(localStorageSpy).not.toHaveBeenCalled();

    // A second store instance — a remount in the same tab — reads it back.
    expect(createSourcesSelectionStore().getState().selection).toEqual(["c2"]);

    // "Todas" is stored SYMBOLICALLY, never as the list of ids it resolves to.
    store.getState().setSelection("all");
    expect(JSON.parse(sessionStorage.getItem(SOURCES_SELECTION_SESSION_STORAGE_KEY)!).state).toEqual({
      selection: "all",
    });
  });

  it("test_sources_selection_never_writes_the_chat_active_collection", () => {
    const chat = createCollectionStore();
    chat.getState().setActiveCollectionId("chat-col");
    const chatRawBefore = sessionStorage.getItem(COLLECTION_SESSION_STORAGE_KEY);

    const store = createSourcesSelectionStore();
    store.getState().setSelection(["other-col"]);
    store.getState().setSelection([]);
    store.getState().setSelection("all");

    expect(chat.getState().activeCollectionId).toBe("chat-col");
    expect(sessionStorage.getItem(COLLECTION_SESSION_STORAGE_KEY)).toBe(chatRawBefore);
  });
});
