/**
 * root-layout.test.tsx — T1-04 / T1-05
 *
 * Verifies the Tekiio branding in app/layout.tsx (static analysis — reads file):
 *   T1-04: metadata.title === 'Tekiio Knowledge Base'
 *   T1-04: metadata.description does NOT contain 'Mobeats'
 *   T1-05: html element has a font CSS var className (not 'Arial' class)
 *   T1-05: no raw 'Arial' string in layout.tsx
 */

import { readFileSync } from "fs";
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
});
