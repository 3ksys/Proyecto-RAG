/**
 * no-hardcoded-colors.test.ts — WU-3 (Fase 3)
 *
 * Guards the literal->token patch (design.md Decision 1, spec `no-hardcoded-color-literals`):
 * none of the 8 files migrated in this batch may keep a hardcoded light-mode color literal
 * (`bg-white`, `border-gray-*`, `text-gray-*`, `bg-gray-*`, `hover:bg-gray-*`).
 *
 * The regex also matches `text-white`, which is a DIFFERENT literal family found only in
 * `components/molecules/AppNav.tsx:53-54`. That file is explicitly out of scope for this
 * batch — Fase 6 removes those two literals when `AppNav` is generalized for the shell
 * rewrite (design.md Decision 3). The allowlist below is the single, commented, temporary
 * exception; task 6.7 empties it in the same commit that deletes those lines.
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

/** The 8 files patched by this batch (spec `no-hardcoded-color-literals`). */
const TARGET_FILES = [
  "app/(app)/sources/page.tsx",
  "app/(auth)/login/page.tsx",
  "components/atoms/SourceTypeSelector.tsx",
  "components/molecules/ProjectSelector.tsx",
  "components/molecules/SourceConfigFields.tsx",
  "components/organisms/ChatComposer.tsx",
  "components/organisms/ChatPanel.tsx",
  "components/organisms/CreateSourceForm.tsx",
];

const HARDCODED_LITERAL_RE =
  /bg-white|border-gray-\d+|text-gray-\d+|bg-gray-\d+|hover:bg-gray-\d+|text-white/;

/**
 * Explicit, commented allowlist — EMPTY since Fase 6 (task 6.7): `AppNav.tsx`'s two
 * `text-white` literals (formerly lines 53,54) were removed when the component was
 * generalized for the shell rewrite (design.md Decision 3). Every `.tsx` file in the
 * repo, including the 8 target files, is clean with zero exceptions.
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

  it("test_no_hardcoded_color_literals_remain: no .tsx file carries an un-allowlisted bg-white/border-gray-*/text-gray-*/bg-gray-*/hover:bg-gray-*/text-white literal", () => {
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

  it("Fase 6 (task 6.7) empties the temporary AppNav.tsx allowlist — its two text-white literals are removed in the shell rewrite, so nothing is left to allowlist", () => {
    expect(Object.keys(ALLOWLIST)).toEqual([]);
  });
});
