/**
 * chatQueryDraftStore.test.ts — Strict TDD (RED first). consulta-multi-area-coleccion,
 * unit 4.3 (design.md D13).
 *
 * The draft of a NEW query: which selection the first question will carry, and WHICH
 * intent it belongs to. The reset hangs on the intent, not on the URL: activating
 * "Nueva consulta" (or a home card) twice on the same URL must still produce two
 * distinct drafts, so a `<Link>` to the current URL — which changes no route state —
 * still resets the selection. In memory only: P9 accepts losing it on reload.
 *
 * Spec: chat-query §la-seleccion-de-una-consulta-nueva-se-reinicia-por-intencion-de-navegacion
 */

import { describe, it, expect, beforeEach } from "vitest";
import { createChatQueryDraftStore } from "@/stores/chatQueryDraftStore";
import { GENERAL_SELECTION } from "@/lib/chat/querySelection";

let store: ReturnType<typeof createChatQueryDraftStore>;

beforeEach(() => {
  store = createChatQueryDraftStore();
});

describe("chatQueryDraftStore", () => {
  it("test_draft_starts_general_with_no_origin", () => {
    const state = store.getState();
    expect(state.selection).toEqual(GENERAL_SELECTION);
    expect(state.origin).toBeNull();
    expect(typeof state.draftId).toBe("string");
    expect(state.draftId).not.toBe("");
  });

  it("test_start_new_query_produces_a_new_draft_id_on_every_call_even_for_the_same_entry", () => {
    const initial = store.getState().draftId;
    store.getState().startNewQuery({ scopeKind: "general", areaId: null });
    const first = store.getState().draftId;
    store.getState().startNewQuery({ scopeKind: "general", areaId: null });
    const second = store.getState().draftId;
    expect(first).not.toBe(initial);
    expect(second).not.toBe(first);
  });

  it("test_start_new_query_resets_the_selection_to_the_entry_area_and_records_the_origin", () => {
    store.getState().setSelection({
      kind: "selection",
      entries: [
        { areaId: "a-1", sensitivities: "all" },
        { areaId: "a-2", sensitivities: ["confidencial"] },
      ],
    });
    store.getState().startNewQuery({ scopeKind: "area", areaId: "a-1" });
    expect(store.getState().selection).toEqual({
      kind: "selection",
      entries: [{ areaId: "a-1", sensitivities: "all" }],
    });
    expect(store.getState().origin).toEqual({ scopeKind: "area", areaId: "a-1" });

    store.getState().startNewQuery({ scopeKind: "general", areaId: null });
    expect(store.getState().selection).toEqual(GENERAL_SELECTION);
    expect(store.getState().origin).toEqual({ scopeKind: "general", areaId: null });
  });

  it("test_set_selection_changes_the_selection_but_not_the_draft", () => {
    store.getState().startNewQuery({ scopeKind: "general", areaId: null });
    const draftId = store.getState().draftId;
    const next = { kind: "selection" as const, entries: [{ areaId: "a-3", sensitivities: "all" as const }] };
    store.getState().setSelection(next);
    expect(store.getState().selection).toEqual(next);
    expect(store.getState().draftId).toBe(draftId);
    expect(store.getState().origin).toEqual({ scopeKind: "general", areaId: null });
  });

  it("test_two_stores_never_share_a_draft_id", () => {
    // The module singleton and a fresh store must not collide: a guard compares ids.
    const other = createChatQueryDraftStore();
    expect(other.getState().draftId).not.toBe(store.getState().draftId);
  });
});
