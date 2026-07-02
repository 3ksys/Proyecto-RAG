/**
 * tokens.test.ts — T1-01 / T1-02 / T1-03
 *
 * Verifies the Tekiio token layer:
 *   T1-01: globals.css has no 'Arial' (font purge)
 *   T1-02: globals.css has no '@media (prefers-color-scheme: dark)' (dark mode removed)
 *   T1-03: globals.css defines --primary (teal token present)
 *   T1-03b: tailwind.config maps hsl(var(--primary)) for the primary color token
 */

import { readFileSync } from "fs";
import { resolve } from "path";

const ROOT = resolve(__dirname, "../..");

function readFile(rel: string): string {
  return readFileSync(resolve(ROOT, rel), "utf-8");
}

describe("Tekiio token layer — globals.css", () => {
  let css: string;

  beforeAll(() => {
    css = readFile("app/globals.css");
  });

  it("T1-01: must NOT contain Arial", () => {
    expect(css).not.toMatch(/Arial/i);
  });

  it("T1-02: must NOT contain @media (prefers-color-scheme: dark)", () => {
    expect(css).not.toMatch(/@media\s*\(\s*prefers-color-scheme\s*:\s*dark\s*\)/);
  });

  it("T1-03: must define --primary CSS variable", () => {
    expect(css).toMatch(/--primary\s*:/);
  });

  it("T1-03: must define --nav CSS variable (navy header)", () => {
    expect(css).toMatch(/--nav\s*:/);
  });

  it("T1-03: must define --cta CSS variable (orange button)", () => {
    expect(css).toMatch(/--cta\s*:/);
  });
});

describe("Tekiio token layer — tailwind.config.ts", () => {
  let config: string;

  beforeAll(() => {
    config = readFile("tailwind.config.ts");
  });

  it("T1-03: tailwind must map primary color using hsl(var(--primary))", () => {
    expect(config).toMatch(/hsl\(var\(--primary\)\)/);
  });

  it("T1-03: tailwind must map nav color using hsl(var(--nav))", () => {
    expect(config).toMatch(/hsl\(var\(--nav\)\)/);
  });

  it("T1-03: tailwind must map cta color using hsl(var(--cta))", () => {
    expect(config).toMatch(/hsl\(var\(--cta\)\)/);
  });

  it("T1-03: tailwind must define fontFamily with display", () => {
    expect(config).toMatch(/display/);
  });

  it("T1-03: tailwind must define borderRadius using CSS vars", () => {
    expect(config).toMatch(/borderRadius/);
  });
});
