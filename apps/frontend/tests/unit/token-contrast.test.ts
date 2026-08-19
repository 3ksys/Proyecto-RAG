/**
 * token-contrast.test.ts — WU-1 (Fase 1)
 *
 * Parses the HSL triplets declared in `app/globals.css`, resolves `var()` indirection for
 * transitional aliases, and computes real WCAG 2.1 contrast ratios. Makes the M3 dark
 * palette's accessibility acceptance criteria executable instead of a manual audit.
 *
 * Thresholds: every on-color pair (text drawn in the "-foreground" role over its paired
 * surface) MUST be >= 4.5:1. `--input` (a non-text UI-component border, WCAG 1.4.11) MUST
 * be >= 3:1 against the surface it sits on.
 */

import { readFileSync } from "fs";
import { resolve } from "path";

const ROOT = resolve(__dirname, "../..");

function readFile(rel: string): string {
  return readFileSync(resolve(ROOT, rel), "utf-8");
}

type Hsl = { h: number; s: number; l: number };

function parseHsl(raw: string): Hsl {
  const match = raw.trim().match(/^(-?\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)%\s+(\d+(?:\.\d+)?)%$/);
  if (!match) {
    throw new Error(`Could not parse HSL triplet from "${raw}"`);
  }
  return { h: Number(match[1]), s: Number(match[2]) / 100, l: Number(match[3]) / 100 };
}

function hslToRgb({ h, s, l }: Hsl): [number, number, number] {
  const c = (1 - Math.abs(2 * l - 1)) * s;
  const hp = ((h % 360) + 360) % 360 / 60;
  const x = c * (1 - Math.abs((hp % 2) - 1));
  const m = l - c / 2;
  let r1 = 0;
  let g1 = 0;
  let b1 = 0;
  if (hp >= 0 && hp < 1) [r1, g1, b1] = [c, x, 0];
  else if (hp < 2) [r1, g1, b1] = [x, c, 0];
  else if (hp < 3) [r1, g1, b1] = [0, c, x];
  else if (hp < 4) [r1, g1, b1] = [0, x, c];
  else if (hp < 5) [r1, g1, b1] = [x, 0, c];
  else [r1, g1, b1] = [c, 0, x];
  return [r1 + m, g1 + m, b1 + m];
}

function channelToLinear(c: number): number {
  return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
}

function relativeLuminance([r, g, b]: [number, number, number]): number {
  const [rl, gl, bl] = [channelToLinear(r), channelToLinear(g), channelToLinear(b)];
  return 0.2126 * rl + 0.7152 * gl + 0.0722 * bl;
}

function contrastRatio(a: Hsl, b: Hsl): number {
  const la = relativeLuminance(hslToRgb(a));
  const lb = relativeLuminance(hslToRgb(b));
  const lighter = Math.max(la, lb);
  const darker = Math.min(la, lb);
  return (lighter + 0.05) / (darker + 0.05);
}

/** Reads a `--token: <value>;` declaration from the `:root` block, resolving `var(--x)` indirection. */
function resolveToken(css: string, name: string, seen: Set<string> = new Set()): Hsl {
  if (seen.has(name)) {
    throw new Error(`Circular var() indirection detected for --${name}`);
  }
  seen.add(name);
  const declMatch = css.match(new RegExp(`--${name}\\s*:\\s*([^;]+);`));
  if (!declMatch) {
    throw new Error(`--${name} is not declared in globals.css`);
  }
  const raw = declMatch[1].trim();
  const varMatch = raw.match(/^var\(--([\w-]+)\)$/);
  if (varMatch) {
    return resolveToken(css, varMatch[1], seen);
  }
  return parseHsl(raw);
}

describe("token-contrast — M3 dark on-color pairs meet WCAG 2.1", () => {
  let css: string;

  beforeAll(() => {
    css = readFile("app/globals.css");
  });

  it("test_error_warning_tokens_meet_contrast_ratio: destructive/warning/danger pairs are >=4.5:1 against their own surface", () => {
    const pairs: Array<[string, string]> = [
      ["destructive-foreground", "destructive"],
      ["warning-foreground", "warning"],
      ["danger-foreground", "danger"],
    ];

    for (const [fgName, bgName] of pairs) {
      const fg = resolveToken(css, fgName);
      const bg = resolveToken(css, bgName);
      const ratio = contrastRatio(fg, bg);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    }
  });

  const onColorPairs: Array<{ label: string; fg: string; bg: string; minRatio: number }> = [
    { label: "foreground / background", fg: "foreground", bg: "background", minRatio: 4.5 },
    { label: "card-foreground / card", fg: "card-foreground", bg: "card", minRatio: 4.5 },
    { label: "popover-foreground / popover", fg: "popover-foreground", bg: "popover", minRatio: 4.5 },
    { label: "primary-foreground / primary (On Primary — the tightest pair)", fg: "primary-foreground", bg: "primary", minRatio: 4.5 },
    { label: "secondary-foreground / secondary", fg: "secondary-foreground", bg: "secondary", minRatio: 4.5 },
    { label: "accent-foreground / accent", fg: "accent-foreground", bg: "accent", minRatio: 4.5 },
    { label: "success-foreground / success", fg: "success-foreground", bg: "success", minRatio: 4.5 },
    { label: "muted-foreground / background", fg: "muted-foreground", bg: "background", minRatio: 4.5 },
    { label: "input / card (Surface) — WCAG 1.4.11 non-text UI component", fg: "input", bg: "card", minRatio: 3 },
  ];

  it.each(onColorPairs)("$label is >= $minRatio:1", ({ fg, bg, minRatio }) => {
    const fgHsl = resolveToken(css, fg);
    const bgHsl = resolveToken(css, bg);
    const ratio = contrastRatio(fgHsl, bgHsl);
    expect(ratio).toBeGreaterThanOrEqual(minRatio);
  });

  it("On Primary is exactly #11646c (185 73% 25%), never substituted with white — the tightest pair, still clears >=4.5:1", () => {
    const onPrimary = resolveToken(css, "primary-foreground");
    expect(onPrimary).toEqual({ h: 185, s: 0.73, l: 0.25 });
    const primary = resolveToken(css, "primary");
    // NOTE: design.md's hex-space math (#afe9ef / #11646c) gives 5.13:1. The whole-number
    // "H S% L%" triplet actually shipped in globals.css (per Decision 1's own table, required
    // so Tailwind's hsl(var(--x)) wrapper works) rounds that down to 4.92:1 (4.924 unrounded)
    // — still WCAG AA, just short of the 5.13 figure quoted as documentation. Asserting the
    // real normative floor here (4.5:1, per frontend-design-system's m3-dark-root-tokens requirement)
    // rather than re-deriving 5.13 from hex, which the shipped CSS variable does not carry.
    expect(contrastRatio(onPrimary, primary)).toBeGreaterThanOrEqual(4.5);
  });

  it("--border stays mapped to Outline Variant (decorative only) and is distinct from --input (Outline)", () => {
    const border = resolveToken(css, "border");
    const input = resolveToken(css, "input");
    expect(border).not.toEqual(input);
  });
});
