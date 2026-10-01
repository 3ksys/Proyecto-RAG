/**
 * utils.test.ts — tests for lib/utils.ts cn() function.
 */

import { describe, it, expect } from "vitest";
import { cn } from "@/lib/utils";
import tailwindConfig from "../../../tailwind.config";

/** Every M3 type style the Tailwind config declares (`text-headline-lg`, ...). */
const TYPE_STYLES = Object.keys(
  (tailwindConfig.theme?.extend?.fontSize ?? {}) as Record<string, unknown>
);

describe("cn", () => {
  it("merges class names", () => {
    expect(cn("foo", "bar")).toBe("foo bar");
  });

  it("handles conditional classes", () => {
    expect(cn("foo", false && "bar", "baz")).toBe("foo baz");
  });

  it("deduplicates tailwind classes", () => {
    const result = cn("px-2", "px-4");
    expect(result).toBe("px-4");
  });

  // rebrand-tekiio-ui: tailwind-merge does not know the custom fontSize keys, so it
  // classified `text-label-lg` as a text COLOR and dropped it next to
  // `text-muted-foreground` — the type style silently vanished from every `cn()` call
  // that also set a color. Iterates the real config so a new style cannot regress it.
  it("test_cn_keeps_every_m3_type_style_next_to_a_text_color", () => {
    expect(TYPE_STYLES.length).toBe(12);
    for (const style of TYPE_STYLES) {
      expect(cn(`text-${style}`, "text-muted-foreground")).toBe(
        `text-${style} text-muted-foreground`
      );
    }
  });

  // Same class of bug for the custom radius keys: `rounded-m3-xl` is not a t-shirt size,
  // so tailwind-merge kept it NEXT TO an override and the CSS order decided the radius.
  it("test_cn_lets_a_radius_override_replace_the_m3_radius_keys", () => {
    expect(cn("rounded-m3-xl", "rounded-sm")).toBe("rounded-sm");
    expect(cn("rounded-sm", "rounded-m3-lg")).toBe("rounded-m3-lg");
  });

  it("test_cn_lets_an_m3_type_style_replace_a_raw_font_size", () => {
    expect(cn("text-sm", "text-label-lg")).toBe("text-label-lg");
    expect(cn("text-title-lg", "text-base")).toBe("text-base");
  });
});
