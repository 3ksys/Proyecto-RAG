/**
 * rebrand-copy.test.ts — the copy rebrand-tekiio-ui moved into messages/{es,en}.json.
 *
 * next-intl renders the RAW KEY when a translation is missing, so a key present in one
 * catalogue and absent from the other degrades silently at runtime. This pins every key
 * the change adds in BOTH locales, and the values the specs fix verbatim.
 *
 * Spec: chat-query §selector-area-de-consulta-multiseleccion (replaces the REMOVED
 *       single-select requirement; same `chat.scope` keys),
 *       §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve,
 *       areas-folders-levels §detalle-de-area-contrato-visual-del-rebrand,
 *       frontend-home (own-area chip)
 */

import { describe, it, expect } from "vitest";
import es from "@/messages/es.json";
import en from "@/messages/en.json";

const KEYS = [
  "chat.scope.label",
  "chat.scope.all",
  "chat.scope.unavailable",
  "home.ownArea",
  "areas.folderDescription.publico_interno",
  "areas.folderDescription.restringido",
  "areas.folderDescription.confidencial",
];

function lookup(messages: unknown, key: string): unknown {
  return key.split(".").reduce<unknown>(
    (node, part) =>
      node && typeof node === "object" ? (node as Record<string, unknown>)[part] : undefined,
    messages
  );
}

describe("rebrand-tekiio-ui copy in messages/{es,en}.json", () => {
  it.each(KEYS)("test_rebrand_copy_key_exists_in_both_locales (%s)", (key) => {
    for (const messages of [es, en]) {
      const value = lookup(messages, key);
      expect(typeof value).toBe("string");
      expect((value as string).length).toBeGreaterThan(0);
    }
    expect(lookup(en, key)).not.toBe(lookup(es, key));
  });

  it("test_rebrand_copy_matches_the_specs_verbatim", () => {
    expect(lookup(es, "chat.scope.label")).toBe("Área de consulta:");
    expect(lookup(es, "chat.scope.all")).toBe("Todas");
    expect(lookup(es, "chat.scope.unavailable")).toBe("Área no disponible");
    expect(lookup(es, "home.ownArea")).toBe("Tu área");
    expect(lookup(en, "chat.scope.label")).toBe("Query area:");
    expect(lookup(en, "chat.scope.all")).toBe("All");
    expect(lookup(en, "chat.scope.unavailable")).toBe("Area unavailable");
    expect(lookup(en, "home.ownArea")).toBe("Your area");
    // The mode keeps its domain name; only its chat label is `Todas`.
    expect(lookup(es, "chat.scope.all")).not.toBe("General");
  });
});
