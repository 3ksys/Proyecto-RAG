/**
 * chatNavigationIntentStore.ts — "the user asked to (re)open this conversation".
 *
 * streaming-e-hilo-de-conversacion (chat-query
 * §nueva-consulta-y-desmontaje-abortan-el-stream-en-vuelo): the sidebar link to the
 * conversation ALREADY on screen produces no route change — `/chat/c-1` to
 * `/chat/c-1` — so nothing remounts the panel and nothing in the URL can carry the
 * intent. The click announces it here instead, with a fresh `nonce` every time (two
 * clicks on the same row are two intents), and `ChatPanel` aborts the stream in
 * flight when the intent names the conversation it is showing.
 *
 * Same shape and reason as `chatQueryDraftStore`'s `draftId` for "+ Nueva consulta".
 * In memory: an intent has no meaning after a reload.
 */

import { createStore } from "zustand/vanilla";

export interface ChatNavigationIntentState {
  /** The conversation the last intent named; `null` before any. */
  conversationId: string | null;
  /** Bumped on every intent, so a repeated click on the same row is observable. */
  nonce: number;
  reopen: (conversationId: string) => void;
}

export const chatNavigationIntentStore = createStore<ChatNavigationIntentState>()((set) => ({
  conversationId: null,
  nonce: 0,
  reopen: (conversationId) => set((state) => ({ conversationId, nonce: state.nonce + 1 })),
}));
