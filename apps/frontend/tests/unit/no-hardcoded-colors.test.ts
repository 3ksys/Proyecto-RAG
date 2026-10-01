/**
 * no-hardcoded-colors.test.ts — WU-3 (Fase 3), widened in the 4R correction transaction
 * (finding T3), widened again in lote 14 (item B) to close the `red`/`green` gap that
 * transaction deliberately deferred.
 *
 * Guards the literal->token patch (design.md Decision 1, spec `no-hardcoded-color-literals`):
 * no `.tsx` file in the repo may keep a hardcoded light-mode color literal (`bg-white`,
 * `border-gray-*`, `text-gray-*`, `bg-gray-*`, `hover:bg-gray-*`, `text-white`), NOR a stray
 * Tailwind palette-family utility (any color/state prefix — `bg-`/`border-`/`text-`/`ring-`,
 * `hover:`/`focus:`/etc.) from a family that already has a direct token equivalent in
 * `app/globals.css`.
 *
 * 4R correction (finding T3): the original regex covered only gray/white, so it was
 * structurally blind to `focus:border-indigo-500`/`focus:ring-indigo-500`/
 * `focus:ring-blue-500` shipping in `SourceTypeSelector.tsx`, `SourceConfigFields.tsx`
 * (x2), and `ProjectSelector.tsx` (renamed to `CollectionSelector.tsx` by
 * adr-040-rename-restante) — all four now replaced with the `--ring` token
 * (`focus:border-ring focus:ring-ring`, the exact pattern `components/ui/text-field.tsx`
 * and `CreateSourceForm.tsx:651` already use). `indigo`/`blue` were added to the palette
 * family list because those were the two families that review found unprotected, both
 * with a direct token equivalent — `red`/`green` were deliberately deferred at that time
 * ("nothing else" scope boundary), NOT declared permanently out of scope.
 *
 * Lote 14 (item B) closes that deferral: `red`/`green` literals in `login/page.tsx`,
 * `ChatPanel.tsx`, and `CreateSourceForm.tsx` are migrated to `--destructive`/`--success`,
 * and `red`/`green` join the palette family list below so they cannot come back silently.
 *
 * `TARGET_FILES` (a dead, unreferenced list of the original 8 migrated files) is removed:
 * this test already scans every `.tsx` file in the repo, not just those 8, so the list
 * never did anything.
 *
 * `ROOT`/`EXCLUDED_DIRS`/`collectTsxFiles`/`relPath` moved to
 * `tests/unit/helpers/tsxScan.ts` (lote 13, finding #13 of the 4R readability
 * follow-up) — they used to be duplicated verbatim here, in `token-ledger.test.ts`,
 * and in `native-control-themed-background.test.ts`.
 */

import { readFileSync } from "fs";
import { resolve } from "path";
import { ROOT, collectTsxFiles, relPath } from "@/tests/unit/helpers/tsxScan";

/**
 * Tailwind palette families — beyond the always-checked gray/white pair — that have a
 * direct token equivalent in `app/globals.css`. See the file-level scope note above for
 * why this list is exactly {indigo, blue, red, green}.
 */
const TOKEN_BACKED_PALETTE_FAMILIES = ["indigo", "blue", "red", "green"];

const HARDCODED_LITERAL_RE = new RegExp(
  "bg-white|border-gray-\\d+|text-gray-\\d+|bg-gray-\\d+|hover:bg-gray-\\d+|text-white|" +
    `(?:bg|border|text|ring)-(?:${TOKEN_BACKED_PALETTE_FAMILIES.join("|")})-\\d+`
);

/**
 * Explicit, commented allowlist for a literal that legitimately has no token equivalent.
 * Every entry MUST document, in a comment, why the line is excused. Empty today — every
 * `.tsx` file in the repo is clean with zero exceptions.
 *
 * The allowlist's own accuracy is asserted below (not just that it stays empty): an entry
 * for a line that no longer carries the literal it excuses would be stale, unmeasured dead
 * weight, so `test_allowlist_entries_stay_accurate` re-checks every entry against the file
 * it points at.
 */
const ALLOWLIST: Record<string, number[]> = {};

describe("no-hardcoded-colors — WU-3 literal-to-token patch", () => {
  let allTsxFiles: string[];

  beforeAll(() => {
    allTsxFiles = collectTsxFiles(ROOT);
  });

  it("test_no_hardcoded_color_literals_remain: no .tsx file carries an un-allowlisted gray/white/indigo/blue/red/green literal", () => {
    const offenders: string[] = [];

    for (const absPath of allTsxFiles) {
      const rel = relPath(absPath);
      const allowlistedLines = ALLOWLIST[rel] ?? [];
      const lines = readFileSync(absPath, "utf-8").split("\n");

      lines.forEach((line, idx) => {
        const lineNumber = idx + 1;
        if (HARDCODED_LITERAL_RE.test(line) && !allowlistedLines.includes(lineNumber)) {
          offenders.push(`${rel}:${lineNumber}`);
        }
      });
    }

    expect(offenders).toEqual([]);
  });

  // rebrand-tekiio-ui — frontend-design-system §rebrand-token-set-y-state-layers.
  // Scenario: ninguna state layer se escribe como hex con alfa. Figma's generated code
  // spells the four state layers as hex-with-alpha and wraps every colour in a
  // `var(--x, #hex)` light-theme fallback; both MUST stay out of the components.
  it("test_state_layers_are_token_opacity_not_hex_literals", () => {
    const STATE_LAYER_HEX_RE = /#(?:a8bebb29|cbf8ff29|938f9914|e6e0e91a)\b/i;
    const VAR_FALLBACK_RE = /var\(--[\w-]+,\s*#[0-9a-f]{3,8}\)/i;
    // Positive controls: the two patterns DO match what they exist to catch, so an
    // empty offender list below is a real absence and not a regex that matches nothing.
    expect(STATE_LAYER_HEX_RE.test('className="bg-[#a8bebb29]"')).toBe(true);
    expect(VAR_FALLBACK_RE.test("bg-[var(--secondary,#a8bebb)]")).toBe(true);

    const offenders: string[] = [];
    for (const absPath of allTsxFiles) {
      const lines = readFileSync(absPath, "utf-8").split("\n");
      lines.forEach((line, idx) => {
        if (STATE_LAYER_HEX_RE.test(line) || VAR_FALLBACK_RE.test(line)) {
          offenders.push(`${relPath(absPath)}:${idx + 1}`);
        }
      });
    }
    expect(allTsxFiles.length).toBeGreaterThan(0);
    expect(offenders).toEqual([]);
  });

  it("test_allowlist_entries_stay_accurate: every allowlisted line still carries the literal it excuses (no stale entries)", () => {
    const staleEntries: string[] = [];

    for (const [rel, lineNumbers] of Object.entries(ALLOWLIST)) {
      const absPath = resolve(ROOT, rel);
      const lines = readFileSync(absPath, "utf-8").split("\n");

      for (const lineNumber of lineNumbers) {
        const line = lines[lineNumber - 1] ?? "";
        if (!HARDCODED_LITERAL_RE.test(line)) {
          staleEntries.push(`${rel}:${lineNumber}`);
        }
      }
    }

    // Anchor (lote 13, finding #16 — same pattern `native-control-themed-background.test.ts`
    // uses for its own scanned-count anchor). ALLOWLIST is legitimately empty today (zero
    // exceptions), so the loop above never runs and `expect(staleEntries).toEqual([])`
    // alone would reduce to a permanent, un-failable `expect([]).toEqual([])` — it would
    // stay green even if a scope regression (e.g. `EXCLUDED_DIRS` swallowing every real
    // directory) silently zeroed out `allTsxFiles`. Anchoring on the same file count the
    // sibling test scans keeps this test load-bearing instead of a permanent no-op.
    expect(allTsxFiles.length).toBeGreaterThan(0);

    expect(staleEntries).toEqual([]);
  });
});
