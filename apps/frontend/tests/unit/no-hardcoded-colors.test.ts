/**
 * no-hardcoded-colors.test.ts — WU-3 (Fase 3), widened in the 4R correction transaction
 * (finding T3).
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
 * (x2), and `ProjectSelector.tsx` — all four now replaced with the `--ring` token
 * (`focus:border-ring focus:ring-ring`, the exact pattern `components/ui/text-field.tsx`
 * and `CreateSourceForm.tsx:651` already use). `indigo`/`blue` are added to the palette
 * family list below because those are the two families the review found unprotected,
 * both with that direct token equivalent.
 *
 * Deliberate scope boundary: `red`/`green` literals also exist elsewhere in the repo
 * (e.g. error/success banners in `login/page.tsx`, `ChatPanel.tsx`, `CreateSourceForm.tsx`)
 * — pre-existing, unrelated to the two corroborated findings this correction addresses,
 * and explicitly out of scope ("nothing else" — do not re-litigate settled decisions).
 * Widening to the full Tailwind palette is a deliberate non-goal here.
 *
 * `TARGET_FILES` (a dead, unreferenced list of the original 8 migrated files) is removed:
 * this test already scans every `.tsx` file in the repo, not just those 8, so the list
 * never did anything.
 */

import { readFileSync, readdirSync, statSync } from "fs";
import { join, resolve } from "path";

const ROOT = resolve(__dirname, "..", "..");

const EXCLUDED_DIRS = new Set([
  "node_modules",
  ".next",
  "tests",
  "coverage",
  "playwright-report",
  "test-results",
]);

/** Recursively collects .tsx files under apps/frontend, skipping build/test/dependency dirs. */
function collectTsxFiles(dir: string): string[] {
  const entries = readdirSync(dir);
  let files: string[] = [];
  for (const entry of entries) {
    if (EXCLUDED_DIRS.has(entry)) continue;
    const full = join(dir, entry);
    const stat = statSync(full);
    if (stat.isDirectory()) {
      files = files.concat(collectTsxFiles(full));
    } else if (entry.endsWith(".tsx")) {
      files.push(full);
    }
  }
  return files;
}

/**
 * Tailwind palette families — beyond the always-checked gray/white pair — that have a
 * direct token equivalent in `app/globals.css`. See the file-level scope note above for
 * why this list is exactly {indigo, blue} and not the full Tailwind palette.
 */
const TOKEN_BACKED_PALETTE_FAMILIES = ["indigo", "blue"];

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

function relPath(absPath: string): string {
  return absPath.split(ROOT + "\\").join("").split(ROOT + "/").join("").replace(/\\/g, "/");
}

describe("no-hardcoded-colors — WU-3 literal-to-token patch", () => {
  let allTsxFiles: string[];

  beforeAll(() => {
    allTsxFiles = collectTsxFiles(ROOT);
  });

  it("test_no_hardcoded_color_literals_remain: no .tsx file carries an un-allowlisted gray/white/indigo/blue literal", () => {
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

    expect(staleEntries).toEqual([]);
  });
});
