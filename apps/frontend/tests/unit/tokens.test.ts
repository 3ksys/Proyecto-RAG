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

  it("test_root_tokens_use_correct_on_primary_value: --primary/--primary-foreground carry the M3 dark values, On Primary is never white", () => {
    expect(css).toMatch(/--primary:\s*186\s+67%\s+81%/);
    expect(css).toMatch(/--primary-foreground:\s*185\s+73%\s+25%/);
    expect(css).not.toMatch(/--primary-foreground:\s*0\s+0%\s+100%/);
  });

  it("no light literal remains: no light-palette literal from the previous Tekiio theme is reachable", () => {
    expect(css).not.toMatch(/#ffffff/i);
    expect(css).not.toMatch(/#143b54/i);
    expect(css).not.toMatch(/--background:\s*0\s+0%\s+100%/);
    expect(css).not.toMatch(/--nav:\s*205\s+61%\s+20%/);
    expect(css).not.toMatch(/--cta:\s*28\s+75%\s+56%/);
  });

  it("test_transitional_tokens_alias_to_m3_successors: --nav/--cta alias their M3 successor via var() indirection, never a duplicated triplet", () => {
    expect(css).toMatch(/--nav:\s*var\(--card\);/);
    expect(css).toMatch(/--nav-foreground:\s*var\(--card-foreground\);/);
    expect(css).toMatch(/--cta:\s*var\(--primary\);/);
    expect(css).toMatch(/--cta-foreground:\s*var\(--primary-foreground\);/);
    // --cta-hover cannot alias --primary: that would collapse the hover affordance on three screens.
    expect(css).toMatch(/--cta-hover:\s*186\s+67%\s+72%/);
  });

  it("test_error_warning_tokens_have_defined_dark_values: --destructive/--warning/--danger resolve to explicit M3-derived dark values, never an undefined variable", () => {
    expect(css).toMatch(/--destructive:\s*5\s+100%\s+84%/);
    expect(css).toMatch(/--destructive-foreground:\s*357\s+100%\s+21%/);
    expect(css).toMatch(/--warning:\s*41\s+85%\s+69%/);
    expect(css).toMatch(/--warning-foreground:\s*37\s+100%\s+13%/);
    expect(css).toMatch(/--danger:\s*var\(--destructive\);/);
    expect(css).toMatch(/--danger-foreground:\s*var\(--destructive-foreground\);/);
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

  it("test_radius_scale_adds_large_increased_and_excludes_full: adds the missing 2xl (Large-increased, 20px) entry, and does not redefine 'full' as a dead override of Tailwind's already-identical rounded-full default", () => {
    expect(config).toMatch(/["']?2xl["']?:\s*["']calc\(var\(--radius\)\s*\+\s*12px\)["']/);
    // M3 "Full" (1000px pill) and Tailwind's built-in `rounded-full` (9999px) are visually
    // identical at any real element size — a custom `full` key would be dead config.
    expect(config).not.toMatch(/["']?\bfull["']?:\s*["']/);
  });

  it("test_elevation_1_utility_combines_both_shadow_layers: boxShadow['m3-1'] combines both M3/Elevation Light/1 layers", () => {
    expect(config).toMatch(/0 1px 3px 1px #00000026/);
    expect(config).toMatch(/0 1px 2px 0 #0000004D/);
  });

  it("test_font_size_scale_defines_all_eight_m3_typography_tokens: every M3 typography token named in design.md Decision 6 has its own fontSize class with the documented line-height/weight (lote 13, finding #8 — `body-lg`/`label-lg`/`label-md` have zero .tsx consumers today, deliberately kept as the anti-drift seam design.md describes; this test is what makes that 'verificable por el test estático de config' claim actually true instead of aspirational)", () => {
    expect(config).toMatch(/"headline-md":\s*\["1\.75rem",\s*\{\s*lineHeight:\s*"2\.25rem"\s*\}\]/);
    expect(config).toMatch(/"headline-sm":\s*\["1\.5rem",\s*\{\s*lineHeight:\s*"2rem"\s*\}\]/);
    expect(config).toMatch(/"title-sm":\s*\["0\.875rem",\s*\{\s*lineHeight:\s*"1\.25rem",\s*fontWeight:\s*"600"\s*\}\]/);
    expect(config).toMatch(/"body-lg":\s*\["1rem",\s*\{\s*lineHeight:\s*"1\.5rem",\s*fontWeight:\s*"400"\s*\}\]/);
    expect(config).toMatch(/"body-md":\s*\["0\.875rem",\s*\{\s*lineHeight:\s*"1\.25rem",\s*fontWeight:\s*"400"\s*\}\]/);
    expect(config).toMatch(/"body-sm":\s*\["0\.75rem",\s*\{\s*lineHeight:\s*"1rem",\s*fontWeight:\s*"400"\s*\}\]/);
    expect(config).toMatch(/"label-lg":\s*\["0\.875rem",\s*\{\s*lineHeight:\s*"1\.25rem",\s*fontWeight:\s*"500"\s*\}\]/);
    expect(config).toMatch(/"label-md":\s*\["0\.75rem",\s*\{\s*lineHeight:\s*"1rem",\s*fontWeight:\s*"500"\s*\}\]/);
  });

  it("test_elevation_2_utility_combines_both_shadow_layers: boxShadow['m3-2'] combines both M3/Elevation Light/2 layers (design.md Decision 2, row 12 — drawer panel)", () => {
    expect(config).toMatch(/0 2px 6px 2px #00000026/);
    expect(config).toMatch(/0 1px 2px 0 #0000004D/);
  });
});

describe("Tekiio token layer — batch #2a landed tokens (design.md Decision 2)", () => {
  let css: string;
  let config: string;

  beforeAll(() => {
    css = readFile("app/globals.css");
    config = readFile("tailwind.config.ts");
  });

  it("test_batch_2a_landed_tokens_resolve_to_captured_figma_values: each of the 7 landed tokens (design.md Decision 2 rows 1, 4, 5, 9, 10, 11, 12) resolves to its captured figma-context.md value", () => {
    // Row 1 — Schemes/On Secondary Container #c7e1f1 → --on-secondary-container + Tailwind color
    expect(css).toMatch(/--on-secondary-container:\s*203\s+60%\s+86%/);
    expect(config).toMatch(
      /["']?on-secondary-container["']?:\s*["']hsl\(var\(--on-secondary-container\)\)["']/
    );

    // Row 4 — Corner/Large 16 → borderRadius["m3-lg"]
    expect(config).toMatch(/"m3-lg":\s*["']16px["']/);

    // Row 5 — Corner/Extra-large 28 → borderRadius["m3-xl"]
    expect(config).toMatch(/"m3-xl":\s*["']28px["']/);

    // Row 9 — Static/Title Large 22/28 → fontSize["title-lg"] (anti-drift seam, no consumer yet)
    expect(config).toMatch(
      /"title-lg":\s*\["1\.375rem",\s*\{\s*lineHeight:\s*"1\.75rem",\s*fontWeight:\s*"500"\s*\}\]/
    );

    // Row 10 — Static/Title Medium 16/24 → fontSize["title-md"]
    expect(config).toMatch(
      /"title-md":\s*\["1rem",\s*\{\s*lineHeight:\s*"1\.5rem",\s*fontWeight:\s*"500"\s*\}\]/
    );

    // Row 11 — Static/Label Small 11/16 → fontSize["label-sm"]
    expect(config).toMatch(
      /"label-sm":\s*\["0\.6875rem",\s*\{\s*lineHeight:\s*"1rem",\s*fontWeight:\s*"500"\s*\}\]/
    );

    // Row 12 — M3/Elevation Light/2 → boxShadow["m3-2"]
    expect(config).toMatch(/"m3-2":\s*["']0 2px 6px 2px #00000026,\s*0 1px 2px 0 #0000004D["']/);
  });
});
