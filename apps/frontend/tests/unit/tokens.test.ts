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
import tailwindConfig from "@/tailwind.config";

const ROOT = resolve(__dirname, "../..");

function readFile(rel: string): string {
  return readFileSync(resolve(ROOT, rel), "utf-8");
}

type FontSizeTuple = [string, { lineHeight: string; letterSpacing: string; fontWeight: string }];

/**
 * The M3 type scale of `rebrand-tekiio-ui` (exploration.md, "Typography"): size, line height,
 * tracking and weight per style, plus the family it renders in. Headline and title-lg are
 * Space Grotesk (display); the rest are Inter (sans).
 */
const EXPECTED_TYPE_SCALE: Record<string, { tuple: FontSizeTuple; family: "display" | "sans" }> = {
  "headline-lg": { tuple: ["2rem", { lineHeight: "2.5rem", letterSpacing: "0px", fontWeight: "500" }], family: "display" },
  "headline-md": { tuple: ["1.75rem", { lineHeight: "2.25rem", letterSpacing: "0px", fontWeight: "500" }], family: "display" },
  "headline-sm": { tuple: ["1.5rem", { lineHeight: "2rem", letterSpacing: "0px", fontWeight: "500" }], family: "display" },
  "title-lg": { tuple: ["1.375rem", { lineHeight: "1.75rem", letterSpacing: "0px", fontWeight: "500" }], family: "display" },
  "title-md": { tuple: ["1rem", { lineHeight: "1.5rem", letterSpacing: "0.15px", fontWeight: "500" }], family: "sans" },
  "title-sm": { tuple: ["0.875rem", { lineHeight: "1.25rem", letterSpacing: "0.1px", fontWeight: "600" }], family: "sans" },
  "body-lg": { tuple: ["1rem", { lineHeight: "1.5rem", letterSpacing: "0.5px", fontWeight: "400" }], family: "sans" },
  "body-md": { tuple: ["0.875rem", { lineHeight: "1.25rem", letterSpacing: "0.25px", fontWeight: "400" }], family: "sans" },
  "body-sm": { tuple: ["0.75rem", { lineHeight: "1rem", letterSpacing: "0.4px", fontWeight: "400" }], family: "sans" },
  "label-lg": { tuple: ["0.875rem", { lineHeight: "1.25rem", letterSpacing: "0.1px", fontWeight: "500" }], family: "sans" },
  "label-md": { tuple: ["0.75rem", { lineHeight: "1rem", letterSpacing: "0.5px", fontWeight: "500" }], family: "sans" },
  "label-sm": { tuple: ["0.6875rem", { lineHeight: "1rem", letterSpacing: "0.5px", fontWeight: "500" }], family: "sans" },
};

function configuredFontSize(): Record<string, unknown> {
  return (tailwindConfig.theme?.extend?.fontSize ?? {}) as Record<string, unknown>;
}

/**
 * Runs every plugin the config registers against a recording `addUtilities`, and returns
 * the utilities they declare keyed by selector. Tailwind's `fontSize` tuple cannot carry a
 * font family, so the family half of the scale lives in a plugin; this exercises it.
 */
function pluginUtilities(): Record<string, Record<string, string>> {
  const recorded: Record<string, Record<string, string>> = {};
  const api = {
    addUtilities: (utilities: Record<string, Record<string, string>>) => Object.assign(recorded, utilities),
  };
  for (const entry of tailwindConfig.plugins ?? []) {
    const handler = (entry as { handler?: (api: unknown) => void }).handler;
    handler?.(api);
  }
  return recorded;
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

  // chat-shell-unificado, unit 4: the app is dark-only, so native controls
  // (scrollbars, form controls) must render dark too — the transcript's
  // scrollbar was white. Declared ONCE on :root, unconditionally: no
  // prefers-color-scheme branch (T1-02 above), and never `light` alongside it.
  it("test_root_declares_a_dark_only_color_scheme_for_native_controls", () => {
    const rootBlock = css.match(/(^|\n)\s*:root\s*\{([^}]*)\}/);
    expect(rootBlock).not.toBeNull();
    expect(rootBlock?.[2]).toMatch(/(^|[;{\s])color-scheme\s*:\s*dark\s*;/);
    const declarations = css.match(/color-scheme\s*:[^;]*;/g) ?? [];
    expect(declarations).toEqual([expect.stringMatching(/^color-scheme\s*:\s*dark\s*;$/)]);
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
    // rebrand-tekiio-ui: #89f0ff / #005962 (was #afe9ef / #11646c). The rendered-hex form of
    // this contract is `test_on_primary_is_exactly_005962_never_white` (token-contrast.test.ts).
    expect(css).toMatch(/--primary:\s*187\.6\s+100%\s+76\.9%/);
    expect(css).toMatch(/--primary-foreground:\s*185\.5\s+100%\s+19\.2%/);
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
    // Documented rule: Primary L-9 (rebrand-tekiio-ui: 76.9% -> 67.9%).
    expect(css).toMatch(/--cta-hover:\s*187\.6\s+100%\s+67\.9%/);
  });

  it("test_error_warning_tokens_have_defined_dark_values: --destructive/--warning/--danger resolve to explicit M3-derived dark values, never an undefined variable", () => {
    expect(css).toMatch(/--destructive:\s*5\s+100%\s+84%/);
    expect(css).toMatch(/--destructive-foreground:\s*357\s+100%\s+21%/);
    // rebrand-tekiio-ui: --warning is #f7dda4, the value the rebrand Figma file defines
    // (was the derived #f3c96b). --warning-foreground keeps its derived #432c00.
    expect(css).toMatch(/--warning:\s*41\.2\s+83\.8%\s+80\.6%/);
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
    // Rebrand-tekiio-ui moved the scale to structural assertions (the entries now carry
    // tracking too); the eight entries this test has always named must keep their values.
    const fontSize = configuredFontSize();
    for (const key of ["headline-md", "headline-sm", "title-sm", "body-lg", "body-md", "body-sm", "label-lg", "label-md"]) {
      expect(fontSize[key]).toEqual(EXPECTED_TYPE_SCALE[key].tuple);
    }
  });

  it("test_type_scale_matches_rebrand_spec: all 12 M3 styles carry their size/line-height/tracking/weight, headline and title-lg render in the display family and the rest in the body family", () => {
    const fontSize = configuredFontSize();
    const actualTuples = Object.fromEntries(Object.keys(EXPECTED_TYPE_SCALE).map((key) => [key, fontSize[key]]));
    const expectedTuples = Object.fromEntries(
      Object.entries(EXPECTED_TYPE_SCALE).map(([key, { tuple }]) => [key, tuple])
    );
    expect(actualTuples).toEqual(expectedTuples);

    const utilities = pluginUtilities();
    const familyVar = { display: "var(--font-display)", sans: "var(--font-sans)" };
    for (const [key, { family }] of Object.entries(EXPECTED_TYPE_SCALE)) {
      const fontFamily = utilities[`.text-${key}`]?.fontFamily ?? "";
      expect({ key, startsWith: fontFamily.split(",")[0].trim() }).toEqual({ key, startsWith: familyVar[family] });
    }
  });

  // `test_elevation_2_utility_combines_both_shadow_layers` is RETIRED with the key it
  // pinned: rebrand-tekiio-ui moves the sources drawer — the ONLY consumer of
  // `shadow-m3-2` — to the side shadow `sources-panel`, so `m3-2` left the config and is
  // now recorded in `token-ledger.test.ts`'s BATCH_2A_LEDGER (same rule the delta applies
  // to `m3-xl`: an orphaned key is removed, never exempted).

  // rebrand-tekiio-ui, spec `rebrand-token-set-y-state-layers`: state layers are opacity
  // over the role token. Tailwind 3's default opacity scale has no 8 or 16, so
  // `bg-accent/16` emitted NO CSS at all (verified with a Tailwind probe) — a silent
  // no-op class. The two M3 steps are added to the scale; 10 already exists.
  // exploration.md "Radii / shadows": containers 0 1px 1.5px and folder cards 0 1px 3px,
  // both black at 10%. Landed with their first consumers (Áreas list and area detail).
  it("test_rebrand_surface_shadows_for_containers_and_folder_cards", () => {
    const boxShadow = (tailwindConfig.theme?.extend as Record<string, Record<string, string>>).boxShadow;
    expect(boxShadow.container).toBe("0 1px 1.5px #0000001A");
    expect(boxShadow["folder-card"]).toBe("0 1px 3px #0000001A");
  });

  // 38 landed with its consumer, the disabled "Enviar" content (chat-query
  // §chat-contrato-visual-del-rebrand: "el contenido al 38%").
  it("test_state_layer_opacity_steps_8_16_and_38_are_in_the_scale", () => {
    const opacity = (tailwindConfig.theme?.extend as Record<string, unknown> | undefined)?.opacity;
    expect(opacity).toEqual({ "8": "0.08", "16": "0.16", "38": "0.38" });
  });

  // exploration.md "Radii / shadows": the sources panel side shadow and the menu
  // elevation 3, each landed with its consumer (SourcesDrawer, the chat scope selector —
  // today `AreaFolderScopeSelector`).
  it("test_rebrand_sources_panel_and_menu_shadows", () => {
    const boxShadow = (tailwindConfig.theme?.extend as Record<string, Record<string, string>>).boxShadow;
    expect(boxShadow["sources-panel"]).toBe("-8px 0 6px #0000000D, -4px 0 2px #0000001A");
    expect(boxShadow.menu).toBe("0 1px 3px #0000004D, 0 4px 8px 3px #00000026");
  });
});

describe("Tekiio token layer — batch #2a landed tokens (design.md Decision 2)", () => {
  let css: string;
  let config: string;

  beforeAll(() => {
    css = readFile("app/globals.css");
    config = readFile("tailwind.config.ts");
  });

  it("test_batch_2a_landed_tokens_resolve_to_captured_figma_values: each landed token (design.md Decision 2 rows 1, 3, 4, 5, 9, 10, 11, 12) resolves to its captured figma-context.md value, or to the rebrand value for the two colours rebrand-tekiio-ui replaced", () => {
    // Row 1 — Schemes/On Secondary Container → --on-secondary-container + Tailwind color.
    // Captured as #c7e1f1 by batch #2a; rebrand-tekiio-ui replaced it with #cae1dd, and the
    // spec (`m3-batch2a-token-additions`) makes this gate compare against the rebrand value.
    expect(css).toMatch(/--on-secondary-container:\s*169\.6\s+27\.7%\s+83\.7%/);
    expect(config).toMatch(
      /["']?on-secondary-container["']?:\s*["']hsl\(var\(--on-secondary-container\)\)["']/
    );

    // Row 3 — Schemes/On Secondary Fixed. Captured as #10181d by batch #2a and never
    // landed (no consumer); rebrand-tekiio-ui lands it at #041816 with the General home
    // card as its consumer, and the spec makes this gate compare against that value.
    expect(css).toMatch(/--on-secondary-fixed:\s*174\s+71\.4%\s+5\.5%/);
    expect(config).toMatch(
      /["']?on-secondary-fixed["']?:\s*["']hsl\(var\(--on-secondary-fixed\)\)["']/
    );

    // Row 4 — Corner/Large 16 → borderRadius["m3-lg"]
    expect(config).toMatch(/"m3-lg":\s*["']16px["']/);

    // Row 5 — Corner/Extra-large 28 → borderRadius["m3-xl"]
    expect(config).toMatch(/"m3-xl":\s*["']28px["']/);

    // Row 9 — Static/Title Large 22/28 → fontSize["title-lg"] (anti-drift seam, no consumer yet)
    expect(configuredFontSize()["title-lg"]).toEqual(EXPECTED_TYPE_SCALE["title-lg"].tuple);

    // Row 10 — Static/Title Medium 16/24 → fontSize["title-md"]
    expect(configuredFontSize()["title-md"]).toEqual(EXPECTED_TYPE_SCALE["title-md"].tuple);

    // Row 11 — Static/Label Small 11/16 → fontSize["label-sm"]
    expect(configuredFontSize()["label-sm"]).toEqual(EXPECTED_TYPE_SCALE["label-sm"].tuple);

    // Row 12 — M3/Elevation Light/2 → boxShadow["m3-2"]: RETIRED by rebrand-tekiio-ui
    // (its only consumer, the sources drawer, moved to `shadow-sources-panel`); asserted
    // as ledgered-not-landed in token-ledger.test.ts.
  });
});
