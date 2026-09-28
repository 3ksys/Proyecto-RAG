/**
 * driveSyncLogSelectionStore.test.ts — the drive sync log's OWN collection selection
 * (drive-sync-event-log §la-bitacora-elige-su-propia-coleccion-y-nunca-miente-cuando-no-hay-ninguna,
 * design D8).
 *
 * Its own store and its own sessionStorage key, independent of `/sources` and of the
 * chat: the chat's `activeCollectionId` (`collectionStore`) MUST NOT be read or written
 * by it, and the `/sources` selection MUST NOT move when the log's selection does.
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import {
  createDriveSyncLogSelectionStore,
  DRIVE_SYNC_LOG_SELECTION_SESSION_STORAGE_KEY,
} from "@/stores/driveSyncLogSelectionStore";
import { SOURCES_SELECTION_SESSION_STORAGE_KEY } from "@/stores/sourcesSelectionStore";
import { COLLECTION_SESSION_STORAGE_KEY, createCollectionStore } from "@/stores/collectionStore";

beforeEach(() => {
  sessionStorage.clear();
});

afterEach(() => {
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("driveSyncLogSelectionStore", () => {
  it("test_drive_sync_log_selection_defaults_to_all", () => {
    const store = createDriveSyncLogSelectionStore();
    expect(store.getState().selection).toBe("all");
  });

  it("test_drive_sync_log_selection_persists_in_session_storage_under_its_own_key", () => {
    const localStorageSpy = vi.spyOn(localStorage, "setItem");
    sessionStorage.setItem(SOURCES_SELECTION_SESSION_STORAGE_KEY, "sources-untouched");
    const store = createDriveSyncLogSelectionStore();

    store.getState().setSelection(["c2"]);

    expect(DRIVE_SYNC_LOG_SELECTION_SESSION_STORAGE_KEY).toBe(
      "mobeats_kb.drive_sync_log_collection_selection"
    );
    const raw = sessionStorage.getItem(DRIVE_SYNC_LOG_SELECTION_SESSION_STORAGE_KEY);
    expect(JSON.parse(raw!).state).toEqual({ selection: ["c2"] });
    expect(localStorageSpy).not.toHaveBeenCalled();
    // The `/sources` key did not move.
    expect(sessionStorage.getItem(SOURCES_SELECTION_SESSION_STORAGE_KEY)).toBe("sources-untouched");

    // A second instance — a remount in the same tab — reads it back.
    expect(createDriveSyncLogSelectionStore().getState().selection).toEqual(["c2"]);

    // "Todas" is stored SYMBOLICALLY, never as the list it resolves to today.
    store.getState().setSelection("all");
    expect(
      JSON.parse(sessionStorage.getItem(DRIVE_SYNC_LOG_SELECTION_SESSION_STORAGE_KEY)!).state
    ).toEqual({ selection: "all" });
  });

  it("test_drive_sync_log_selection_never_writes_the_chat_active_collection", () => {
    const chat = createCollectionStore();
    chat.getState().setActiveCollectionId("chat-col");
    const chatRawBefore = sessionStorage.getItem(COLLECTION_SESSION_STORAGE_KEY);

    const store = createDriveSyncLogSelectionStore();
    store.getState().setSelection(["other-col"]);
    store.getState().setSelection([]);
    store.getState().setSelection("all");

    expect(chat.getState().activeCollectionId).toBe("chat-col");
    expect(sessionStorage.getItem(COLLECTION_SESSION_STORAGE_KEY)).toBe(chatRawBefore);
  });

  it("test_drive_sync_log_selection_store_does_not_import_the_chat_collection_store", async () => {
    const { readFileSync } = await import("fs");
    const { resolve } = await import("path");
    const source = readFileSync(
      resolve(process.cwd(), "stores/driveSyncLogSelectionStore.ts"),
      "utf-8"
    );
    expect(source.length).toBeGreaterThan(200);
    expect(source).not.toMatch(/from\s+["'][^"']*collectionStore["']/);
  });
});
