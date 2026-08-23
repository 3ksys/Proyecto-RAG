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
    // Added with the users module: the "Inactivo" status pill puts On Surface Variant text on a
    // Surface Variant fill. The Figma frame pairs that fill with OUTLINE text instead, which
    // computes to ~2.96:1 -- below even the 3:1 non-text floor, so it was not adopted. This pair
    // is the M3-correct counterpart AND clears 4.5:1 (measured 5.55:1), but nothing verified it
    // until now: the fix swapped a measured-bad pair for an unmeasured one.
    { label: "muted-foreground / muted", fg: "muted-foreground", bg: "muted", minRatio: 4.5 },
    { label: "input / card (Surface) — WCAG 1.4.11 non-text UI component", fg: "input", bg: "card", minRatio: 3 },
    {
      label: "accent-foreground / on-secondary-container (batch #2a, D2 row 1 — numbered badge on the source card)",
      fg: "accent-foreground",
      bg: "on-secondary-container",
      minRatio: 4.5,
    },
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

// -----------------------------------------------------------------------------
// 4R correction transaction — finding C1
//
// Every pair above is SOLID-on-SOLID (a "-foreground" token against its own paired
// surface token). That makes this file structurally blind to an alpha-composited pair
// — exactly the shape `AppNav.tsx`'s active nav item renders (`bg-accent/20` painted
// over the sidebar rail's `bg-card`, per `AppSidebar.tsx`). Computing
// `accent-foreground / accent` at full opacity (~9:1, see onColorPairs above) says
// nothing about what actually reaches the screen once `/20` alpha is applied: the
// review measured the REAL composited pair at 1.48:1, below even the 3:1 non-text
// floor.
//
// This block closes that gap by reading `AppNav.tsx`'s and `AppSidebar.tsx`'s own
// source, extracting the exact classes the active state renders today, and computing
// the real composited contrast — so a regression back to `text-accent-foreground` (or
// any other token substitution that fails to clear 4.5:1 against the composited
// backdrop) fails this test again, instead of passing a solid-pair check that was
// never measuring the pair the UI renders.
// -----------------------------------------------------------------------------

/** Alpha-composites `fg` over `bg` in sRGB (gamma) space — how browsers render CSS alpha. */
function compositeOver(
  fg: [number, number, number],
  bg: [number, number, number],
  alpha: number
): [number, number, number] {
  return [
    fg[0] * alpha + bg[0] * (1 - alpha),
    fg[1] * alpha + bg[1] * (1 - alpha),
    fg[2] * alpha + bg[2] * (1 - alpha),
  ];
}

function ratioFromLuminances(la: number, lb: number): number {
  const lighter = Math.max(la, lb);
  const darker = Math.min(la, lb);
  return (lighter + 0.05) / (darker + 0.05);
}

describe("token-contrast — alpha-composited pairs the UI actually renders (4R correction, finding C1)", () => {
  it("test_appnav_active_state_composited_pair_meets_contrast_ratio: the text token AppNav.tsx applies to its active item, composited against bg-accent/20 painted over AppSidebar's bg-card rail, is >=4.5:1", () => {
    const css = readFile("app/globals.css");
    const appNavSource = readFile("components/molecules/AppNav.tsx");
    const appSidebarSource = readFile("components/organisms/AppSidebar.tsx");

    // AppSidebar.tsx must still be the backdrop this test assumes — fail loud instead
    // of silently checking a stale pair if that ever changes.
    if (!/bg-card\b/.test(appSidebarSource)) {
      throw new Error(
        "AppSidebar.tsx no longer paints its rail with bg-card — update this test's backdrop assumption."
      );
    }

    // `isActive` appears twice in AppNav.tsx: once for `aria-current`, once for the
    // className ternary. Only the second carries color classes — filter for it
    // explicitly rather than taking the first (unrelated) match. A manual `exec` loop
    // (not `matchAll` + spread) avoids TS2802 under this project's tsconfig target.
    const ternaryRe = /isActive\s*\n?\s*\?\s*"([^"]+)"/g;
    const candidates: string[] = [];
    let ternaryMatch: RegExpExecArray | null;
    while ((ternaryMatch = ternaryRe.exec(appNavSource)) !== null) {
      candidates.push(ternaryMatch[1]);
    }
    const activeClassMatch = candidates.find((candidate) => /(?:^|\s)bg-/.test(candidate));
    if (!activeClassMatch) {
      throw new Error("Could not find AppNav.tsx's active-item className ternary.");
    }
    const activeClasses = activeClassMatch;

    const bgAlphaMatch = activeClasses.match(/bg-([\w-]+)\/(\d+)/);
    if (!bgAlphaMatch) {
      throw new Error(
        "AppNav.tsx's active state no longer uses an alpha-tinted bg-<token>/<alpha> class."
      );
    }
    const [, bgTokenName, alphaPctRaw] = bgAlphaMatch;

    const textTokenMatch = activeClasses.match(/text-([\w-]+)/);
    if (!textTokenMatch) {
      throw new Error("AppNav.tsx's active state no longer sets a text-<token> class.");
    }
    const [, textTokenName] = textTokenMatch;

    const alpha = Number(alphaPctRaw) / 100;
    const tintRgb = hslToRgb(resolveToken(css, bgTokenName));
    const backdropRgb = hslToRgb(resolveToken(css, "card"));
    const compositedBg = compositeOver(tintRgb, backdropRgb, alpha);
    const compositedLuminance = relativeLuminance(compositedBg);

    const textRgb = hslToRgb(resolveToken(css, textTokenName));
    const textLuminance = relativeLuminance(textRgb);

    const ratio = ratioFromLuminances(textLuminance, compositedLuminance);
    expect(ratio).toBeGreaterThanOrEqual(4.5);
  });
});
