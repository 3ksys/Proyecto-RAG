/**
 * no-light-mode-tokens.test.ts — WU-1 (Fase 0), design.md Decision 1.
 *
 * The Figma file backing this migration also exports M3 LIGHT-theme tokens
 * (`M3/sys/light/on-surface` #171C1E, `M3/sys/light/primary` #20B7C6,
 * `M3/sys/light/secondary-container` #C7E1F1 — figma-context.md, "PELIGRO — tokens de
 * modo claro en el archivo"). This design is dark-only by product decision; none of
 * those light tokens may ever be consumed.
 *
 * Discriminates by NAME, not by hex. `M3/sys/light/secondary-container` (#C7E1F1)
 * shares its exact hex with `Schemes/On Secondary Container`, the legitimate DARK
 * token this batch lands as `--on-secondary-container` (design.md Decision 2, row 1,
 * `tests/unit/tokens.test.ts`). A hex-only denylist would flag that legitimate landing
 * as an offense, so `#C7E1F1`/`#c7e1f1` is deliberately EXCLUDED from
 * `LIGHT_MODE_ONLY_HEXES` below. The two hexes that do NOT collide with any dark token
 * this repo ships (`#171C1E`, `#20B7C6`) stay denylisted as a second line of defense
 * alongside the name-literal check.
 *
 * Modeled on `no-hardcoded-colors.test.ts`: every "zero offenders" assertion is
 * anchored against a non-zero scanned-file/input count, so a scope regression (e.g.
 * `EXCLUDED_DIRS` accidentally swallowing every real source directory) cannot hide
 * behind a permanent, un-failable `expect([]).toEqual([])`.
 */

import { readFileSync } from "fs";
import { ROOT, collectFilesByExtensions, relPath } from "@/tests/unit/helpers/tsxScan";

const LIGHT_MODE_NAME_LITERAL = "M3/sys/light";

/**
 * Hexes that are exclusively light-mode and never collide with a dark token this repo
 * ships. Deliberately EXCLUDES `#C7E1F1`/`#c7e1f1` — see the file header for why a
 * hex-only denylist cannot use that value.
 */
const LIGHT_MODE_ONLY_HEXES = ["#171C1E", "#20B7C6"];

/** True if `content` contains any of `LIGHT_MODE_ONLY_HEXES`, case-insensitively. */
function containsDeniedLightHex(content: string): boolean {
  const lower = content.toLowerCase();
  return LIGHT_MODE_ONLY_HEXES.some((hex) => lower.includes(hex.toLowerCase()));
}

describe("no-light-mode-tokens — M3 dark-only guard (design.md Decision 1)", () => {
  let sourceFiles: string[];

  beforeAll(() => {
    sourceFiles = collectFilesByExtensions(ROOT, [".tsx", ".ts", ".css"]);
  });

  it("test_no_m3_sys_light_literal_exists_in_repo: zero occurrences of the M3/sys/light literal across apps/frontend source (.tsx/.ts/.css)", () => {
    const offenders: string[] = [];

    for (const absPath of sourceFiles) {
      const content = readFileSync(absPath, "utf-8");
      if (content.includes(LIGHT_MODE_NAME_LITERAL)) {
        offenders.push(relPath(absPath));
      }
      if (containsDeniedLightHex(content)) {
        offenders.push(`${relPath(absPath)} (light-only hex)`);
      }
    }

    // Anchor (same pattern as no-hardcoded-colors.test.ts's test_allowlist_entries_stay_accurate):
    // keeps this test load-bearing instead of a permanent no-op if EXCLUDED_DIRS ever
    // regresses to swallow every real source directory.
    expect(sourceFiles.length).toBeGreaterThan(0);
    expect(offenders).toEqual([]);
  });

  it("test_guard_does_not_flag_dark_token_sharing_a_light_theme_hex: the hex denylist excludes #C7E1F1 (shared with the legitimate --on-secondary-container this batch lands) while still catching the two non-colliding light-only hexes", () => {
    // The denylist itself never carries the colliding hex, in either case.
    expect(LIGHT_MODE_ONLY_HEXES).not.toContain("#C7E1F1");
    expect(LIGHT_MODE_ONLY_HEXES).not.toContain("#c7e1f1");

    // The legitimate dark token this batch lands (design.md Decision 2, row 1) is never
    // flagged, in either hex case.
    expect(containsDeniedLightHex("Schemes/On Secondary Container #c7e1f1")).toBe(false);
    expect(
      containsDeniedLightHex("--on-secondary-container: 203 60% 86%; /* #C7E1F1 */")
    ).toBe(false);

    // The two non-colliding light-only hexes ARE caught, in either case.
    expect(containsDeniedLightHex("M3/sys/light/on-surface #171C1E")).toBe(true);
    expect(containsDeniedLightHex("m3/sys/light/on-surface #171c1e")).toBe(true);
    expect(containsDeniedLightHex("M3/sys/light/primary #20B7C6")).toBe(true);
    expect(containsDeniedLightHex("m3/sys/light/primary #20b7c6")).toBe(true);
  });
});
