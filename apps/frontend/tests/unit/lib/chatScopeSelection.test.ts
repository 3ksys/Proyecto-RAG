/**
 * chatScopeSelection.test.ts — Strict TDD (RED first). rebrand-tekiio-ui, unit B7.
 *
 * `lib/chat/scopeSelection.ts` is the pure decision behind the chat's "Área de consulta"
 * selector: given the scope on screen, the one the user picked and where the chat is,
 * what navigation (if any) happens. Both chat routes call it, so the rule lives once.
 *
 * Spec: chat-query §selector-area-de-consulta-en-una-consulta-nueva,
 *       §selector-area-de-consulta-en-una-conversacion-existente
 */

import { describe, it, expect } from "vitest";
import {
  GENERAL_SCOPE,
  isScopeSelectorDisabled,
  newChatHref,
  resolveScopeSelection,
  type ChatScope,
} from "@/lib/chat/scopeSelection";

const TECNOLOGIA: ChatScope = { scopeKind: "area", areaId: "a-1" };
const MARKETING: ChatScope = { scopeKind: "area", areaId: "a-2" };

function paramsOf(href: string): Record<string, string> {
  const [path, query = ""] = href.split("?");
  return { path, ...Object.fromEntries(new URLSearchParams(query)) };
}

describe("lib/chat/scopeSelection", () => {
  it("test_new_chat_href_follows_the_home_card_url_contract", () => {
    expect(newChatHref(GENERAL_SCOPE)).toBe("/chat?new=1&scope=general");
    expect(newChatHref(MARKETING)).toBe("/chat?new=1&scope=area&area_id=a-2");
  });

  it("test_choosing_the_scope_already_on_screen_navigates_nowhere", () => {
    for (const ctx of [
      { isDetachedNewChat: true, hasConversation: false },
      { isDetachedNewChat: false, hasConversation: true },
    ]) {
      expect(resolveScopeSelection(TECNOLOGIA, { ...TECNOLOGIA }, ctx, new URLSearchParams())).toEqual({
        kind: "none",
      });
      expect(resolveScopeSelection(GENERAL_SCOPE, { ...GENERAL_SCOPE }, ctx, new URLSearchParams())).toEqual({
        kind: "none",
      });
    }
  });

  it("test_a_new_chat_rewrites_its_own_url_keeping_new_and_attach_project_id", () => {
    const current = new URLSearchParams("new=1&scope=general&attach_project_id=p-9");
    const nav = resolveScopeSelection(
      GENERAL_SCOPE,
      MARKETING,
      { isDetachedNewChat: true, hasConversation: false },
      current
    );
    expect(nav.kind).toBe("replace");
    expect(nav.kind !== "none" && paramsOf(nav.href)).toEqual({
      path: "/chat",
      new: "1",
      scope: "area",
      area_id: "a-2",
      attach_project_id: "p-9",
    });
  });

  it("test_choosing_todas_on_a_new_chat_drops_the_area_id", () => {
    const nav = resolveScopeSelection(
      TECNOLOGIA,
      GENERAL_SCOPE,
      { isDetachedNewChat: true, hasConversation: false },
      new URLSearchParams("new=1&scope=area&area_id=a-1")
    );
    expect(nav.kind !== "none" && paramsOf(nav.href)).toEqual({
      path: "/chat",
      new: "1",
      scope: "general",
    });
  });

  it("test_an_existing_conversation_opens_a_new_one_instead_of_rescoping", () => {
    // `/chat/{id}` and bare `/chat` resuming the latest: a different scope MUST NOT be
    // written onto the conversation on screen — it opens a new chat (push, so Back
    // returns to the conversation the user left).
    for (const isDetachedNewChat of [false]) {
      const nav = resolveScopeSelection(
        TECNOLOGIA,
        MARKETING,
        { isDetachedNewChat, hasConversation: true },
        new URLSearchParams()
      );
      expect(nav).toEqual({ kind: "push", href: "/chat?new=1&scope=area&area_id=a-2" });
    }
  });

  it("test_the_selector_is_disabled_in_flight_unresolved_or_mid_canonicalization", () => {
    const idle = { isPending: false, isScopeResolved: true, isDetachedNewChat: true, hasConversation: false };
    expect(isScopeSelectorDisabled(idle)).toBe(false);
    expect(isScopeSelectorDisabled({ ...idle, isPending: true })).toBe(true);
    expect(isScopeSelectorDisabled({ ...idle, isScopeResolved: false })).toBe(true);
    // A `?new=1` tab that already adopted its conversation is about to canonicalize to
    // `/chat/{id}`; a URL rewrite in that window would be overwritten by the canonical
    // replace and the choice silently lost.
    expect(isScopeSelectorDisabled({ ...idle, hasConversation: true })).toBe(true);
    // ...but an existing conversation on its own route is the ordinary case.
    expect(
      isScopeSelectorDisabled({ ...idle, isDetachedNewChat: false, hasConversation: true })
    ).toBe(false);
  });
});
