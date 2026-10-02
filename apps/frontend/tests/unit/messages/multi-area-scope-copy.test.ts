/**
 * multi-area-scope-copy.test.ts — the copy consulta-multi-area-coleccion adds to
 * messages/{es,en}.json (units 4.4, 4.6 and 4.10).
 *
 * next-intl renders the RAW KEY when a translation is missing, so a key present in one
 * catalogue and absent from the other degrades silently at runtime. This pins every key
 * the change adds in BOTH locales, and the Spanish values the specs fix verbatim.
 *
 * Spec: chat-query §selector-area-de-consulta-multiseleccion,
 *       §una-conversacion-bloqueada-se-lista-con-su-titulo-y-la-marca-de-no-disponible
 */

import { describe, it, expect } from "vitest";
import es from "@/messages/es.json";
import en from "@/messages/en.json";

const KEYS = [
  "chat.scope.none",
  "chat.scope.emptySelection",
  "chat.scope.entryUnavailable",
  "chat.scope.folders.publico_interno",
  "chat.scope.folders.restringido",
  "chat.scope.folders.confidencial",
  "chat.history.blockedMarker",
  "chat.access.hiddenTurn",
  "chat.access.degraded",
  "chat.access.noAvailableScope",
];

function lookup(messages: unknown, key: string): unknown {
  return key.split(".").reduce<unknown>(
    (node, part) =>
      node && typeof node === "object" ? (node as Record<string, unknown>)[part] : undefined,
    messages
  );
}

describe("consulta-multi-area-coleccion copy in messages/{es,en}.json", () => {
  it.each(KEYS)("test_multi_area_copy_key_exists_in_both_locales (%s)", (key) => {
    for (const messages of [es, en]) {
      const value = lookup(messages, key);
      expect(typeof value).toBe("string");
      expect((value as string).length).toBeGreaterThan(0);
    }
  });

  it("test_multi_area_copy_spanish_values_match_the_spec_verbatim", () => {
    expect(lookup(es, "chat.scope.emptySelection")).toBe("Elegí al menos un área");
    expect(lookup(es, "chat.scope.folders.publico_interno")).toBe("Público interno");
    expect(lookup(es, "chat.scope.folders.restringido")).toBe("Restringido");
    expect(lookup(es, "chat.scope.folders.confidencial")).toBe("Confidencial");
    expect(lookup(es, "chat.history.blockedMarker")).toBe("(Conversación no disponible)");
    expect(lookup(es, "chat.access.hiddenTurn")).toBe("Contenido no disponible con tu acceso actual");
  });
});
