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
 * the shell's `<main>` is the scroller of every page except a BOUNDED one — the two chat
 * routes fill `<main>` without overflowing it and scroll their own transcript (the
 * bounded-page exception of the requirement above);
 * `no-viewport-height-in-app-shell-pages` is the sibling guard that keeps the height model
 * that way, and it MUST stay green alongside this one.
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
 * PAGE-ROOT COMPONENTS ARE SCANNED TOO, BY DERIVATION. A page that only returns
 * `<HomeClient />` hands its root element to a component under `components/`, so its
 * `p-8` is invisible to a scan of `app/(app)/` — which is how the page roots of six
 * components carried a second gutter while this guard stayed green. The set is DERIVED
 * from the pages, not listed by hand and not taken as "all of `components/`": every
 * `page.tsx` under `app/(app)/` whose default export returns a single `<X … />`
 * imported from `@/components/`, looking THROUGH `<AdminSubjectGate>` (the five admin
 * screens wrap their root in it). Scanning all of `components/` is a false positive
 * (`SourcesFilterBar`'s search `<input>` is `h-full pl-10`, a control, not a page root).
 * A gate child declared in the page file itself (`SourcesPageProviders`,
 * `DriveSyncLogPageProviders`, `UsersPageContent`) is not derived: its `<main>` lives in
 * that page file, which the route-group scan already reads. The empty-state cells of
 * `SourcesTable`, `DriveSyncEventsTable` and `UsersTable` (`p-8` on a `<td>`) are a
 * cell's own padding and stay unreported.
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
 * The page-root components the derivation MUST find — the anti-vacuity anchor of the
 * derived half. EXACT, not "contains": a derivation that silently loses one (a page
 * reshaped, the gate no longer seen through) leaves that component unscanned, and a
 * new page-root component is a new surface that should be named here on purpose.
 */
const EXPECTED_PAGE_ROOT_COMPONENTS = [
  "components/organisms/AreaDetail.tsx",
  "components/organisms/AreasList.tsx",
  "components/organisms/HomeClient.tsx",
  "components/organisms/ProjectAssistantPanel.tsx",
  "components/organisms/RoleAdminDetail.tsx",
  "components/organisms/RoleAreaDetail.tsx",
  "components/organisms/RolesList.tsx",
];

/**
 * Empty-state cells that DO carry `p-8` and MUST NOT be reported: the negative control
 * of the detector, and a positive control that the files still contain the token (or
 * the "not reported" half would pass for a cell that no longer exists).
 */
const EMPTY_STATE_CELL_FILES = [
  "components/molecules/SourcesTable.tsx",
  "components/molecules/DriveSyncEventsTable.tsx",
  "components/molecules/UsersTable.tsx",
];

/** The wrapper the admin screens put around their root (seen through by the derivation). */
const GATE_TAG = "AdminSubjectGate";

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
  return findOffendersInSource(relPath(absPath), readFileSync(absPath, "utf-8"));
}

/** Same as `findOffenders`, over source text — so the detector test can feed it a mutant. */
function findOffendersInSource(rel: string, source: string): string[] {
  const offenders: string[] = [];
  const lines = scrubCommentsPreservingLines(source).split("\n");

  lines.forEach((line, idx) => {
    for (const token of offendingTokensInLine(line)) {
      offenders.push(`${rel}:${idx + 1} (${token})`);
    }
  });

  return offenders;
}

/** `Name -> "@/components/..."` for every named or default import from `@/components/`. */
function componentImports(code: string): Map<string, string> {
  const imports = new Map<string, string>();
  for (const m of Array.from(code.matchAll(/import\s*\{([^}]*)\}\s*from\s*"(@\/components\/[^"]+)"/g))) {
    for (const spec of m[1].split(",")) {
      const local = spec.trim().split(/\s+as\s+/).pop();
      if (local) imports.set(local, m[2]);
    }
  }
  for (const m of Array.from(code.matchAll(/import\s+([A-Za-z_]\w*)\s+from\s*"(@\/components\/[^"]+)"/g))) {
    imports.set(m[1], m[2]);
  }
  return imports;
}

const GATED_JSX_RE = new RegExp(`^<${GATE_TAG}>([\\s\\S]*)</${GATE_TAG}>$`);

/**
 * The JSX the page's default export returns, seen through `<AdminSubjectGate>`, or
 * `null`. Covers the two shapes pages use here: `return <X … />;` and a parenthesised
 * `return ( … );` — the first `);` closes it, which holds for page wrappers (no calls
 * inside their returned JSX).
 */
function returnedJsxOfDefaultExport(code: string): string | null {
  const start = code.search(/export default function\b/);
  if (start < 0) return null;
  const rest = code.slice(start);
  const m = /\breturn\s*(?:\(([\s\S]*?)\);|(<[^;]*?);)/.exec(rest);
  if (m === null) return null;
  let jsx = (m[1] ?? m[2]).trim();
  const gated = GATED_JSX_RE.exec(jsx);
  if (gated !== null) jsx = gated[1].trim();
  return jsx;
}

/**
 * The component file a page hands its root element to, as a path relative to `ROOT`,
 * or `null` when the page owns its root (a `<main>` of its own, a local component).
 */
function derivePageRootComponent(pageAbsPath: string): string | null {
  const code = scrubCommentsPreservingLines(readFileSync(pageAbsPath, "utf-8"));
  const jsx = returnedJsxOfDefaultExport(code);
  if (jsx === null) return null;
  const single = /^<([A-Z]\w*)\b[^<>]*\/>$/.exec(jsx);
  if (single === null) return null;
  const spec = componentImports(code).get(single[1]);
  if (spec === undefined) return null;
  return `${spec.replace(/^@\//, "")}.tsx`;
}

/** Inserts `p-8` into every page-root line of `source` — the gutter reintroduced. */
function reintroduceGutter(source: string): { mutant: string; injected: number } {
  let injected = 0;
  const mutant = source
    .split("\n")
    .map((line) => {
      const isPageRoot = line.includes("<main") || ROOT_SHAPE_RE.test(line);
      if (!isPageRoot || !line.includes('className="')) return line;
      injected += 1;
      return line.replace('className="', 'className="p-8 ');
    })
    .join("\n");
  return { mutant, injected };
}

describe("no-app-shell-page-gutter — the content gutter is declared exactly once", () => {
  let scannedFiles: string[];
  let scannedRelPaths: string[];
  let pageRootComponents: string[];

  beforeAll(() => {
    scannedFiles = collectFilesByExtensions(APP_GROUP_DIR, [".tsx"]).filter(
      (absPath) => !SHELL_EXCLUSIONS.includes(relPath(absPath))
    );
    scannedRelPaths = scannedFiles.map(relPath);
    const derived = scannedFiles
      .filter((absPath) => absPath.endsWith("page.tsx"))
      .map(derivePageRootComponent)
      .filter((rel): rel is string => rel !== null);
    pageRootComponents = Array.from(new Set(derived)).sort();
  });

  it("test_no_app_shell_page_declares_its_own_horizontal_gutter: no page root under app/(app)/ and no page-root component derived from those pages declares p-* / px-* / pl-* / pr-*; the shell owns the 24px side gutter", () => {
    const offenders = [
      ...scannedFiles.flatMap(findOffenders),
      ...pageRootComponents.map((rel) => resolve(ROOT, rel)).flatMap(findOffenders),
    ];

    // Anchors. Without them a scan root that silently resolved to nothing (a renamed
    // route group, an `EXCLUDED_DIRS` regression) would leave `offenders` permanently
    // empty and reduce this to an un-failable `expect([]).toEqual([])`.
    expect(scannedFiles.length).toBeGreaterThan(0);
    expect(scannedRelPaths).toContain(ANCHOR_PAGE);
    // The derived half has its own anchor: the derivation MUST find exactly these,
    // including the five seen through `<AdminSubjectGate>`.
    expect(pageRootComponents).toEqual(EXPECTED_PAGE_ROOT_COMPONENTS);

    expect(offenders).toEqual([]);
  });

  it("test_gutter_detector_catches_a_page_root_component_that_redeclares_the_gutter: p-8 reintroduced in the root of each derived page-root component is reported, and the p-8 of an empty-state table cell is not", () => {
    expect(pageRootComponents).toEqual(EXPECTED_PAGE_ROOT_COMPONENTS);

    for (const rel of pageRootComponents) {
      const { mutant, injected } = reintroduceGutter(readFileSync(resolve(ROOT, rel), "utf-8"));
      // Each component MUST have a recognisable root, or the injection proves nothing.
      expect(injected, rel).toBeGreaterThan(0);
      const reported = findOffendersInSource(rel, mutant).filter((o) => o.endsWith("(p-8)"));
      expect(reported, rel).toHaveLength(injected);
    }

    for (const rel of EMPTY_STATE_CELL_FILES) {
      const source = readFileSync(resolve(ROOT, rel), "utf-8");
      // Positive control: the cell still carries the token this asserts is ignored.
      expect(source, rel).toMatch(/className="p-8 text-center/);
      expect(findOffendersInSource(rel, source), rel).toEqual([]);
    }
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
    // `min-w-0` joined the container in chat-markdown-y-desborde (frontend-app-shell
    // §el-documento-nunca-desborda-en-horizontal); still no side padding on it.
    expect(shellCode).toMatch(/<div className="flex min-w-0 flex-1 flex-col pt-4">/);
    expect(shellCode).not.toMatch(/<div className="[^"]*\bflex-col\b[^"]*\bpx-6\b[^"]*">/);
  });
});
