/**
 * chatQueryDraftStore.ts — the draft of a NEW query (consulta-multi-area-coleccion,
 * design.md D13).
 *
 * WHAT IT HOLDS
 * ---------------------------------------------------------------------------
 * - `selection`: the scope the first question of a new chat will carry. The person
 *   may add or remove areas and folders before asking; none of that is written to the
 *   URL, which keeps only the entry area (P9).
 * - `origin`: the URL entry (`?scope=general` or `?scope=area&area_id=`) the draft was
 *   started from. `/chat?new=1` compares it with its own URL entry and starts a new
 *   draft when they differ (reload, bookmark, back/forward).
 * - `draftId`: the identity of the INTENT. A new id on EVERY `startNewQuery`, even
 *   for the same entry: "Nueva consulta" activated twice on the same URL is two
 *   intents, and a `<Link>` to the current URL produces no route change to hang a
 *   reset on. `ChatPanel` mounts with `key={draftId}`, and a late first-turn answer is
 *   compared against `getState().draftId` — the CURRENT intent, never a closure (D14).
 *
 * IN MEMORY, ON PURPOSE: P9 accepts losing a multi-area selection on reload; the URL
 * entry is what survives. No `persist` middleware.
 *
 * Spec: chat-query §la-seleccion-de-una-consulta-nueva-se-reinicia-por-intencion-de-navegacion,
 *       §la-respuesta-del-primer-turno-no-escribe-la-seleccion-de-otra-pantalla
 */

import { createStore } from "zustand/vanilla";
import { useStore } from "zustand";
import {
  GENERAL_SELECTION,
  fromEntryScope,
  type QuerySelection,
} from "@/lib/chat/querySelection";
import type { ChatScope } from "@/lib/chat/scopeSelection";

export interface ChatQueryDraftState {
  draftId: string;
  /** The URL entry this draft started from; `null` before any intent. */
  origin: ChatScope | null;
  selection: QuerySelection;
  /** A new intent: a fresh `draftId`, the selection reset to the entry area. */
  startNewQuery: (entry: ChatScope) => void;
  /** An edit inside the SAME intent: the draft id does not change. */
  setSelection: (selection: QuerySelection) => void;
}

// A process-wide counter, not a per-store one: two stores (the singleton and a test's
// fresh one) must never hand out the same id, because the guard compares ids.
let draftSequence = 0;

function nextDraftId(): string {
  draftSequence += 1;
  return `draft-${draftSequence}`;
}

export function createChatQueryDraftStore() {
  return createStore<ChatQueryDraftState>()((set) => ({
    draftId: nextDraftId(),
    origin: null,
    selection: GENERAL_SELECTION,
    startNewQuery: (entry) =>
      set({ draftId: nextDraftId(), origin: entry, selection: fromEntryScope(entry) }),
    setSelection: (selection) => set({ selection }),
  }));
}

export const chatQueryDraftStore = createChatQueryDraftStore();

export function useChatQueryDraft<T>(selector: (state: ChatQueryDraftState) => T): T {
  return useStore(chatQueryDraftStore, selector);
}
