/**
 * no-light-mode-tokens.test.ts — WU-1 (Fase 0), design.md Decision 1.
 *
 * The Figma file backing this migration also exports M3 LIGHT-theme tokens
 * (`M3/sys/light/on-surface` #171C1E, `M3/sys/light/primary` #20B7C6,
 * `M3/sys/light/secondary-container` #C7E1F1 — figma-context.md, "PELIGRO — tokens de
 * modo claro en el archivo"). This design is dark-only by product decision; none of
 * those light tokens may ever be consumed.
 *
 * Discriminates by NAME, not by hex. A light-theme hex can coincide with the hex of a
 * legitimate DARK token: batch #2a hit exactly that with `M3/sys/light/secondary-container`
 * (#C7E1F1), which then matched the shipped `--on-secondary-container`. `rebrand-tekiio-ui`
 * retired that dark value (now #cae1dd), but the hazard is structural, not tied to one
 * hex: a hex-only denylist would block legitimate work the next time a dark token lands on
 * a light-theme hex. So the name literal is the criterion, and the denylist below only
 * carries hexes that never collide with a dark token this repo ships (`#171C1E`,
 * `#20B7C6`) as a second line of defense.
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
 * ships. A light-theme hex that DOES collide with a dark token must never be added here —
 * see the file header for why a hex-only denylist cannot carry it.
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

  it("test_guard_does_not_flag_dark_token_sharing_a_light_theme_hex: a dark token whose hex coincides with a light-theme variable's hex is not flagged, while the two non-colliding light-only hexes are still caught", () => {
    // Fixture, not a value of the tree: a hypothetical dark token that landed on the same
    // hex as some `M3/sys/light/...` variable. The guard must judge it by name, not by hex.
    const COLLIDING_HEX_FIXTURE = "#5E7A8C";
    const fixtureDeclaration = `--fixture-dark-token: 203 20% 46%; /* ${COLLIDING_HEX_FIXTURE} */`;

    // The colliding hex is never in the denylist, in either case...
    expect(LIGHT_MODE_ONLY_HEXES.map((hex) => hex.toLowerCase())).not.toContain(
      COLLIDING_HEX_FIXTURE.toLowerCase()
    );
    // ...so the dark token declaring it is not flagged, in either case.
    expect(containsDeniedLightHex(fixtureDeclaration)).toBe(false);
    expect(containsDeniedLightHex(fixtureDeclaration.toLowerCase())).toBe(false);

    // The two non-colliding light-only hexes ARE caught, in either case.
    expect(containsDeniedLightHex("M3/sys/light/on-surface #171C1E")).toBe(true);
    expect(containsDeniedLightHex("m3/sys/light/on-surface #171c1e")).toBe(true);
    expect(containsDeniedLightHex("M3/sys/light/primary #20B7C6")).toBe(true);
    expect(containsDeniedLightHex("m3/sys/light/primary #20b7c6")).toBe(true);
  });
});
