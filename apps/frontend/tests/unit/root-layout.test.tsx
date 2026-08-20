/**
 * root-layout.test.tsx — T1-04 / T1-05
 *
 * Verifies the Tekiio branding in app/layout.tsx (static analysis — reads file):
 *   T1-04: metadata.title === 'Tekiio Knowledge Base'
 *   T1-04: metadata.description does NOT contain 'Mobeats'
 *   T1-05: html element has a font CSS var className (not 'Arial' class)
 *   T1-05: no raw 'Arial' string in layout.tsx
 */

import { readFileSync, existsSync } from "fs";
import { resolve } from "path";

const ROOT = resolve(__dirname, "../..");

function readFile(rel: string): string {
  return readFileSync(resolve(ROOT, rel), "utf-8");
}

describe("Root layout — Tekiio branding (T1-04 / T1-05)", () => {
  let layout: string;

  beforeAll(() => {
    layout = readFile("app/layout.tsx");
  });

  it("T1-04: metadata.title must be 'Tekiio Knowledge Base'", () => {
    expect(layout).toMatch(/Tekiio Knowledge Base/);
  });

  it("T1-04: metadata.description must NOT contain 'Mobeats'", () => {
    expect(layout).not.toMatch(/Mobeats/i);
  });

  it("T1-05: html className must reference a font variable (not raw Arial)", () => {
    // Must reference the CSS variable for the font, e.g. ${inter.variable} or className with font-*
    // Check that the layout references font variable classes (e.g. ${inter.variable} or className with .variable)
    const hasVariable = /className/.test(layout) && /\.variable/.test(layout);
    expect(hasVariable).toBe(true);
  });

  it("T1-05: must NOT hardcode Arial in layout.tsx", () => {
    expect(layout).not.toMatch(/Arial/i);
  });

  it("T1-05: must import next/font/google", () => {
    expect(layout).toMatch(/next\/font\/google/);
  });

  it("test_layout_applies_wix_madefor_text_to_body: body/label font is Wix_Madefor_Text, Familjen_Grotesk stays for display", () => {
    expect(layout).toMatch(/Wix_Madefor_Text/);
    expect(layout).not.toMatch(/\bInter\b/);
    expect(layout).toMatch(/Familjen_Grotesk/);
    // Variable font axis — no `weight` array (smaller payload, covers 400/500/600).
    const wixFontCall = layout.match(/Wix_Madefor_Text\(\{[^}]*\}\)/);
    expect(wixFontCall).not.toBeNull();
    expect(wixFontCall?.[0]).not.toMatch(/weight\s*:/);
    expect(wixFontCall?.[0]).toMatch(/variable:\s*["']--font-sans["']/);
  });

  // Fase 7 (WU-7), task 7.1 — design.md "Correcciones verificadas": app/page.tsx and
  // app/(app)/page.tsx would BOTH resolve to "/", which is a Next.js build error.
  // Deleting app/page.tsx (task 7.6) is mandatory, not optional sequencing — this
  // scenario asserts the file is gone, not merely emptied/commented-out.
  it("app/page.tsx ausente: eliminado, no comentado (colisión de ruta con (app)/page.tsx)", () => {
    expect(existsSync(resolve(ROOT, "app/page.tsx"))).toBe(false);
  });
});
