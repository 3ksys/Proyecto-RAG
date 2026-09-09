/**
 * toastStore.test.ts — Strict TDD (RED first).
 *
 * Ephemeral, in-memory zustand store (mirrors `collectionStore.ts`'s
 * vanilla-store shape, minus persistence — a toast surviving a reload makes
 * no sense). Holds a single `message` field, never a queue: "a new toast
 * replaces the previous one, they never stack" (design.md §7 S3b).
 */

import { describe, it, expect, beforeEach } from "vitest";
import { createToastStore } from "@/stores/toastStore";

describe("toastStore", () => {
  let store: ReturnType<typeof createToastStore>;

  beforeEach(() => {
    store = createToastStore();
  });

  it("test_toast_store_starts_with_no_message", () => {
    expect(store.getState().message).toBeNull();
  });

  it("test_toast_store_show_sets_the_message", () => {
    store.getState().show("Conversación compartida con Valentina Castro");
    expect(store.getState().message).toBe("Conversación compartida con Valentina Castro");
  });

  it("test_toast_store_a_second_show_replaces_the_first_not_queues_it", () => {
    store.getState().show("Primero");
    store.getState().show("Segundo");
    expect(store.getState().message).toBe("Segundo");
  });

  it("test_toast_store_dismiss_clears_the_message", () => {
    store.getState().show("Listo");
    store.getState().dismiss();
    expect(store.getState().message).toBeNull();
  });

  it("test_toast_store_show_bumps_shown_at_even_for_an_identical_message", () => {
    // RELI-001. `message` alone cannot identify a SHOWING: two `show()` calls
    // with the same string leave the store byte-identical, so a consumer keying
    // an effect on it never re-runs and never restarts its auto-dismiss timer.
    // `ShareConversationFlow` builds its message from the recipient's name
    // alone, so that case is the normal one, not an exotic one.
    store.getState().show("Conversación compartida con Valentina Castro.");
    const first = store.getState().shownAt;

    store.getState().show("Conversación compartida con Valentina Castro.");

    expect(store.getState().shownAt).toBeGreaterThan(first);
    expect(store.getState().message).toBe("Conversación compartida con Valentina Castro.");
  });

  it("test_toast_store_starts_with_shown_at_zero", () => {
    expect(store.getState().shownAt).toBe(0);
  });
});
