/**
 * tests/unit/helpers/tsxScan.ts — shared filesystem scanner for this repo's `.tsx`
 * static guards.
 *
 * Lote 13 (finding #13 of the 4R readability follow-up). `ROOT`, `EXCLUDED_DIRS`,
 * `collectTsxFiles`, and `relPath` were duplicated VERBATIM across
 * `no-hardcoded-colors.test.ts`, `token-ledger.test.ts`, and
 * `native-control-themed-background.test.ts` — the seed pattern every batch-2..5
 * static guard copies. A change to the exclusion set (e.g. adding a new build/output
 * directory) had to be made in three places at once, or the guards would silently
 * start scanning different file sets from each other with no error to surface it.
 */

import { readdirSync, statSync } from "fs";
import { join, resolve } from "path";

/** `apps/frontend` root — three levels up from `tests/unit/helpers/`. */
export const ROOT = resolve(__dirname, "..", "..", "..");

export const EXCLUDED_DIRS = new Set([
  "node_modules",
  ".next",
  "tests",
  "coverage",
  "playwright-report",
  "test-results",
]);

/** Recursively collects .tsx files under apps/frontend, skipping build/test/dependency dirs. */
export function collectTsxFiles(dir: string): string[] {
  return collectFilesByExtensions(dir, [".tsx"]);
}

/**
 * Recursively collects files whose name ends with any of `extensions` under `dir`,
 * skipping the same build/test/dependency dirs `collectTsxFiles` skips (batch #2a,
 * design.md Decision 1 — the no-light-mode-tokens guard scans `.tsx`/`.ts`/`.css`,
 * not just `.tsx`, so it needs this generic form instead of duplicating the walk).
 */
export function collectFilesByExtensions(dir: string, extensions: string[]): string[] {
  const entries = readdirSync(dir);
  let files: string[] = [];
  for (const entry of entries) {
    if (EXCLUDED_DIRS.has(entry)) continue;
    const full = join(dir, entry);
    const stat = statSync(full);
    if (stat.isDirectory()) {
      files = files.concat(collectFilesByExtensions(full, extensions));
    } else if (extensions.some((ext) => entry.endsWith(ext))) {
      files.push(full);
    }
  }
  return files;
}

/** Strips `ROOT` from an absolute path and normalizes to forward slashes. */
export function relPath(absPath: string): string {
  return absPath.split(ROOT + "\\").join("").split(ROOT + "/").join("").replace(/\\/g, "/");
}
