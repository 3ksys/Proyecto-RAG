/**
 * chatScopeSelection.test.ts — Strict TDD (RED first). rebrand-tekiio-ui, unit B7;
 * reduced by consulta-multi-area-coleccion (B4b).
 *
 * `lib/chat/scopeSelection.ts` keeps the URL contract of the home cards (`newChatHref`)
 * and the rule for when the "Área de consulta" trigger is disabled. The navigation
 * rule it used to hold (`resolveScopeSelection`: rewrite a new chat's URL, or push a new
 * chat from an existing one) is RETIRED: a selection change no longer touches the URL
 * (P9) and an existing conversation's selector is read-only (P5).
 *
 * Spec: chat-query §selector-area-de-consulta-en-una-consulta-nueva,
 *       §selector-area-de-consulta-en-una-conversacion-existente
 */

import { describe, it, expect } from "vitest";
import * as scopeSelection from "@/lib/chat/scopeSelection";
import {
  GENERAL_SCOPE,
  isScopeSelectorDisabled,
  newChatHref,
  type ChatScope,
} from "@/lib/chat/scopeSelection";

const MARKETING: ChatScope = { scopeKind: "area", areaId: "a-2" };

describe("lib/chat/scopeSelection", () => {
  it("test_new_chat_href_follows_the_home_card_url_contract", () => {
    expect(newChatHref(GENERAL_SCOPE)).toBe("/chat?new=1&scope=general");
    expect(newChatHref(MARKETING)).toBe("/chat?new=1&scope=area&area_id=a-2");
  });

  it("test_the_url_rewriting_scope_navigation_is_retired", () => {
    expect(scopeSelection).not.toHaveProperty("resolveScopeSelection");
  });

  it("test_the_selector_is_disabled_in_flight_or_unresolved_but_read_only_stays_openable", () => {
    const idle = { isPending: false, isScopeResolved: true, readOnly: false };
    expect(isScopeSelectorDisabled(idle)).toBe(false);
    // A new query in flight: its selection MUST NOT change under the question.
    expect(isScopeSelectorDisabled({ ...idle, isPending: true })).toBe(true);
    // The conversation's own scope is still loading: showing `Todas` would be a guess.
    expect(isScopeSelectorDisabled({ ...idle, isScopeResolved: false })).toBe(true);
    expect(isScopeSelectorDisabled({ ...idle, readOnly: true, isScopeResolved: false })).toBe(true);
    // Read-only (an existing conversation, or a `?new=1` tab that already adopted its
    // id): nothing can be toggled, so a pending follow-up does not need to close it.
    expect(isScopeSelectorDisabled({ ...idle, readOnly: true })).toBe(false);
    expect(isScopeSelectorDisabled({ ...idle, readOnly: true, isPending: true })).toBe(false);
  });
});
