/**
 * no-app-shell-page-gutter.test.ts — the content gutter is declared exactly ONCE.
 *
 * THE DEFECT THIS PINS. The vertical scrollbar of the content area read as part of
 * the WINDOW instead of part of the content, because the gutter was declared TWICE:
 *
 *   div.flex-1.flex-col.px-6.pt-4        <- 24px, app/(app)/layout.tsx
 *   └── main.flex-1.overflow-y-auto      <- the shell's scroller, no padding of its own
 *       └── main.min-h-full.…​.p-8        <- ANOTHER 32px, declared by each page
 *
 * so the content stopped 56px from the edge while the scrollbar stayed at 24px. Which
 * of the two gutters survives is a design decision; what is normative
 * (`frontend-app-shell §la-barra-de-scroll-del-area-de-contenido-queda-en-el-borde-de-la-ventana`)
 * is that exactly one of them exists. The shell keeps it, because
 * `navbar-topbar-presentation` already fixes the content area's side gutter at 24px.
 *
 * And the shell declares it INSIDE the scroller, not on its container:
 *
 *   div.flex-1.flex-col.pt-4             <- no side padding
 *   ├── div.px-6 > AppTopBarClient       <- the topbar's own 24px
 *   └── main.flex-1.overflow-y-auto.px-6 <- the gutter scrolls with the content
 *
 * so the scrollbar sits at the window's right edge instead of floating 24px inside it.
 *
 * THIS IS A GUTTER FIX, NOT A SCROLL-MODEL CHANGE. The shell still owns the height and
 * the shell's `<main>` is still the only scroller; `no-viewport-height-in-app-shell-pages`
 * is the sibling guard that keeps it that way, and it MUST stay green alongside this one.
 *
 * WHY THE PAGES KEEP THEIR VERTICAL PADDING. `p-8` sets all four sides, so deleting it
 * outright would also delete the top and bottom inset the pages legitimately own. The
 * replacement is `py-8`: the page keeps its vertical rhythm and stops re-declaring the
 * horizontal gutter.
 *
 * WHAT THIS PROVES, AND WHAT IT DOES NOT. jsdom has no layout engine, so the position
 * of a scrollbar is not assertable — the resulting geometry is verified by DIFF
 * INSPECTION, the same instrument and the same reason as the geometry scenario of
 * `navbar-topbar-presentation`. This is a TEXTUAL declaration guard, exactly like its
 * sibling: it pins the class that produced the double gutter so reintroducing it fails
 * here instead of in a user's browser.
 *
 * WHAT COUNTS AS A PAGE ROOT. A textual scanner cannot resolve a JSX tree, so "root" is
 * approximated by the shape every shell page actually uses: an element that is a
 * `<main>` tag, or one that claims the full height of its parent (`h-full` /
 * `min-h-full`). That is deliberately narrow. The `px-3` on the refresh BUTTON of
 * `/drive-sync-log` is a control's own padding, not the page gutter, and it must not be
 * reported — a guard that flagged every horizontal padding in the route group would be
 * noise, and noise gets suppressed.
 *
 * THE ANTI-VACUITY TEST IS NOT OPTIONAL. A scanner that recognises nothing passes
 * forever: `expect([]).toEqual([])` cannot fail. So the detector is fed the positive
 * case explicitly, and the scan is anchored on a non-zero file count and a known page
 * path, the same discipline `no-viewport-height-in-app-shell-pages` and
 * `no-hardcoded-colors` already use.
 */

import { readFileSync } from "fs";
import { resolve } from "path";
import { ROOT, collectFilesByExtensions, relPath } from "@/tests/unit/helpers/tsxScan";

/** The route group rendered inside the shell. */
const APP_GROUP_DIR = resolve(ROOT, "app", "(app)");

const SHELL_PATH = "app/(app)/layout.tsx";

/**
 * The shell itself, excluded by EXACT path rather than by pattern so the exclusion is
 * auditable and cannot widen to cover a real page. Its `px-6` is the gutter — the one
 * declaration the invariant says MUST exist — not a violation of it.
 */
const SHELL_EXCLUSIONS = [SHELL_PATH];

/** A known page in the group, used as a scope anchor. */
const ANCHOR_PAGE = "app/(app)/sources/page.tsx";

/**
 * Horizontal padding: `p-*` (all four sides), `px-*`, `pl-*`, `pr-*`, with optional
 * Tailwind variant prefixes and arbitrary values.
 *
 * `py-*` is NOT matched, and that is the whole point of the fix: `p[xlr]?-` cannot
 * reach `py-` because `y` is not in the class and the optional group leaves the `-`
 * unmatched. The leading `\b` keeps `top-8` and `gap-8` out.
 */
const HORIZONTAL_PADDING_RE = /\b(?:[a-z]+:)?p[xlr]?-(?:\[[^\]]+\]|[\w./]+)/g;

/** The shapes a shell page's root element takes here. */
const ROOT_SHAPE_RE = /\b(?:[a-z]+:)?(?:min-)?h-full\b/;

/** Scrub comments without changing the line count, so offenses report as `file:line`. */
function scrubCommentsPreservingLines(content: string): string {
  return content
    .replace(/\/\*[\s\S]*?\*\//g, (block) => block.replace(/[^\n]/g, " "))
    .split("\n")
    .map((line) => {
      const trimmed = line.trim();
      return trimmed.startsWith("//") || trimmed.startsWith("*") ? "" : line;
    })
    .join("\n");
}

/**
 * The horizontal-padding tokens a single source LINE declares on a page root, or `[]`.
 *
 * Exported shape (a pure function over one line) so the anti-vacuity test can feed it
 * the positive case directly instead of trusting the file walk.
 *
 * LIMITATION, STATED RATHER THAN HIDDEN: a `className` split across several lines is
 * not seen, because tag and classes must meet on one line. Every page root in the group
 * is single-line today, and the sibling guard carries the same limitation for the same
 * reason.
 */
function offendingTokensInLine(line: string): string[] {
  const isPageRoot = line.includes("<main") || ROOT_SHAPE_RE.test(line);
  if (!isPageRoot) return [];
  const classAttr = /className="([^"]*)"/.exec(line);
  if (classAttr === null) return [];
  return classAttr[1].match(HORIZONTAL_PADDING_RE) ?? [];
}

/** Every `file:line (token)` horizontal gutter a page declares for itself. */
function findOffenders(absPath: string): string[] {
  const rel = relPath(absPath);
  const offenders: string[] = [];
  const lines = scrubCommentsPreservingLines(readFileSync(absPath, "utf-8")).split("\n");

  lines.forEach((line, idx) => {
    for (const token of offendingTokensInLine(line)) {
      offenders.push(`${rel}:${idx + 1} (${token})`);
    }
  });

  return offenders;
}

describe("no-app-shell-page-gutter — the content gutter is declared exactly once", () => {
  let scannedFiles: string[];
  let scannedRelPaths: string[];

  beforeAll(() => {
    scannedFiles = collectFilesByExtensions(APP_GROUP_DIR, [".tsx"]).filter(
      (absPath) => !SHELL_EXCLUSIONS.includes(relPath(absPath))
    );
    scannedRelPaths = scannedFiles.map(relPath);
  });

  it("test_no_app_shell_page_declares_its_own_horizontal_gutter: no page root under app/(app)/ declares p-* / px-* / pl-* / pr-*; the shell owns the 24px side gutter", () => {
    const offenders = scannedFiles.flatMap(findOffenders);

    // Anchors. Without them a scan root that silently resolved to nothing (a renamed
    // route group, an `EXCLUDED_DIRS` regression) would leave `offenders` permanently
    // empty and reduce this to an un-failable `expect([]).toEqual([])`.
    expect(scannedFiles.length).toBeGreaterThan(0);
    expect(scannedRelPaths).toContain(ANCHOR_PAGE);

    expect(offenders).toEqual([]);
  });

  it("test_gutter_detector_catches_the_positive_case: the scanner recognises a page root that re-declares the gutter, and stays silent on vertical-only padding and on a control's own padding", () => {
    // THE ANTI-VACUITY HALF. A scanner that matches nothing would make the assertion
    // above pass forever, with the defect standing.
    expect(offendingTokensInLine('    <main className="flex min-h-full flex-col gap-6 p-8">')).toEqual([
      "p-8",
    ]);
    expect(offendingTokensInLine('    <main className="flex min-h-full flex-col px-8 py-8">')).toEqual([
      "px-8",
    ]);
    expect(offendingTokensInLine('    <div className="min-h-full pl-4 pr-4">')).toEqual([
      "pl-4",
      "pr-4",
    ]);
    // A variant prefix must not launder the declaration.
    expect(offendingTokensInLine('    <main className="min-h-full md:p-8">')).toEqual([
      "md:p-8",
    ]);

    // The replacement this fix lands is NOT an offense: vertical padding stays.
    expect(
      offendingTokensInLine('    <main className="flex min-h-full flex-col gap-6 py-8">')
    ).toEqual([]);
    // A control's own padding is not the page gutter — it is not a page root.
    expect(
      offendingTokensInLine(
        '          className="inline-flex items-center gap-2 rounded-md px-3 py-2 text-sm"'
      )
    ).toEqual([]);
    // Neither is a nested box that does not claim the full height.
    expect(offendingTokensInLine('      <section className="rounded-lg border p-4">')).toEqual(
      []
    );
  });

  it("test_the_shell_still_owns_the_single_side_gutter: app/(app)/layout.tsx is the only excluded path, it is really skipped, and it does declare the 24px gutter the pages must not repeat", () => {
    // The other half of "declared exactly once": removing it everywhere would also
    // satisfy the assertion above, and that is a different (worse) screen.
    expect(SHELL_EXCLUSIONS).toEqual([SHELL_PATH]);
    expect(scannedRelPaths).not.toContain(SHELL_PATH);

    const shellCode = scrubCommentsPreservingLines(
      readFileSync(resolve(ROOT, "app", "(app)", "layout.tsx"), "utf-8")
    );
    expect(shellCode).toContain("px-6");

    // WHERE the shell declares it (frontend-app-shell
    // §la-barra-de-scroll-del-area-de-contenido-queda-en-el-borde-de-la-ventana): on the
    // `<main>` scroller and on the topbar's own wrapper, never on their container — a
    // `px-6` on the container pushes the scroller, and its scrollbar, 24px off the edge.
    expect(shellCode).toMatch(/<main className="[^"]*\boverflow-y-auto\b[^"]*\bpx-6\b[^"]*">/);
    expect(shellCode).toMatch(/<div className="px-6">\s*<AppTopBarClient \/>\s*<\/div>/);
    expect(shellCode).toMatch(/<div className="flex flex-1 flex-col pt-4">/);
    expect(shellCode).not.toMatch(/<div className="[^"]*\bflex-col\b[^"]*\bpx-6\b[^"]*">/);
  });
});
