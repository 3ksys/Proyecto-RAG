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

  // chat-shell-unificado, unit 4: `<meta name="color-scheme" content="dark">`,
  // so the browser paints native controls dark before globals.css loads. Next 14
  // moved `colorScheme` from `metadata` to the `viewport` export (it warns on the
  // old place), so it MUST live there.
  it("test_root_layout_declares_a_dark_color_scheme_in_the_viewport_export", () => {
    expect(layout).toMatch(
      /export\s+const\s+viewport\s*:\s*Viewport\s*=\s*\{[^}]*colorScheme\s*:\s*["']dark["']/
    );
    const metadataBlock = layout.match(/export\s+const\s+metadata[^{]*\{([^}]*)\}/);
    expect(metadataBlock).not.toBeNull();
    expect(metadataBlock?.[1]).not.toMatch(/colorScheme/);
  });

  it("T1-05: must NOT hardcode Arial in layout.tsx", () => {
    expect(layout).not.toMatch(/Arial/i);
  });

  it("T1-05: must import next/font/google", () => {
    expect(layout).toMatch(/next\/font\/google/);
  });

  it("test_layout_applies_inter_to_body_and_space_grotesk_to_display: Inter carries --font-sans, Space Grotesk carries --font-display, and neither retired font is still loaded", () => {
    // rebrand-tekiio-ui replaces Wix_Madefor_Text (body) and Familjen_Grotesk (display).
    expect(layout).not.toMatch(/Wix_Madefor_Text/);
    expect(layout).not.toMatch(/Familjen_Grotesk/);

    const interCall = layout.match(/\bInter\(\{[^}]*\}\)/);
    const spaceGroteskCall = layout.match(/\bSpace_Grotesk\(\{[^}]*\}\)/);
    expect(interCall).not.toBeNull();
    expect(spaceGroteskCall).not.toBeNull();
    expect(interCall?.[0]).toMatch(/variable:\s*["']--font-sans["']/);
    expect(spaceGroteskCall?.[0]).toMatch(/variable:\s*["']--font-display["']/);
    // Variable font axis — no `weight` array (smaller payload, one file covers every weight).
    expect(interCall?.[0]).not.toMatch(/weight\s*:/);
    expect(spaceGroteskCall?.[0]).not.toMatch(/weight\s*:/);

    // Both font variables reach the <html> element, so `font-sans`/`font-display` resolve.
    const htmlClassName = layout.match(/<html[\s\S]*?className=\{`([^`]*)`\}/);
    expect(htmlClassName).not.toBeNull();
    const assignedTo = (fontFn: string) =>
      layout.match(new RegExp(`const\\s+(\\w+)\\s*=\\s*${fontFn}\\(`))?.[1];
    expect(htmlClassName?.[1]).toContain(`\${${assignedTo("Inter")}.variable}`);
    expect(htmlClassName?.[1]).toContain(`\${${assignedTo("Space_Grotesk")}.variable}`);
  });

  // Fase 7 (WU-7), task 7.1 — design.md "Correcciones verificadas": app/page.tsx and
  // app/(app)/page.tsx would BOTH resolve to "/", which is a Next.js build error.
  // Deleting app/page.tsx (task 7.6) is mandatory, not optional sequencing — this
  // scenario asserts the file is gone, not merely emptied/commented-out.
  it("app/page.tsx ausente: eliminado, no comentado (colisión de ruta con (app)/page.tsx)", () => {
    expect(existsSync(resolve(ROOT, "app/page.tsx"))).toBe(false);
  });
});
