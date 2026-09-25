/**
 * no-viewport-height-in-app-shell-pages.test.ts — double-scrollbar regression guard.
 *
 * THE DEFECT THIS PINS. `/chat` painted TWO vertical scrollbars. The cause is layout
 * arithmetic, not styling taste. The `(app)` shell (`app/(app)/layout.tsx`) is:
 *
 *   div.flex.h-screen                       <- exactly 100vh, never scrolls
 *   └── div.flex-1.flex-col.pt-4
 *       ├── div.px-6 > AppTopBarClient (h-[54px])
 *       └── main.flex-1.overflow-y-auto.px-6  <- scroll container, shared by EVERY route
 *
 * (The 24px side gutter lives ON `main`, not on its container, so the scrollbar sits
 * against the window edge; the topbar carries its own `px-6`. Horizontal padding does
 * not change the height arithmetic below.)
 *
 * So `main`'s used height is `100vh - 16px (pt-4) - 54px (topbar)` = `100vh - 70px`.
 * A page that then declares `min-h-screen` (`min-height: 100vh`) is unconditionally
 * TALLER than the box it lives in, so `main` always overflows and always paints a
 * scrollbar. The chat routes additionally run their own inner `overflow-y-auto`
 * transcript container, so the user saw two real scrollers at once. The viewport-height
 * declarations were leftovers from before the shell existed, when the page WAS the
 * viewport.
 *
 * THE INVARIANT. No file rendered inside the `(app)` shell may declare its own
 * viewport height. The shell owns 100vh; everything inside it sizes against its parent
 * (`h-full` when it must be bounded so an inner container is the only scroller,
 * `min-h-full` when it must be free to grow and let `main` scroll), never against the
 * viewport.
 *
 * WHAT THIS PROVES, AND WHAT IT DOES NOT. jsdom has no layout engine: it resolves no
 * used heights, no overflow, and no scrollbars. This guard therefore asserts the CLASS
 * that produces the overflow, not the rendered geometry. It CANNOT prove "the page
 * shows exactly one scrollbar" — that needs a real browser, and for the chat routes it
 * has one: `tests/e2e/chat-single-scroller.spec.ts` measures the document, `main` and
 * the transcript. What it does do is pin the specific
 * declaration that produced two scrollbars, so reintroducing it fails here instead of
 * in a user's browser. Read it as a declaration guard, not as geometric verification.
 *
 * SCOPE. Every `.tsx` file under `app/(app)/` — deliberately wider than just
 * `page.tsx`/`layout.tsx`, so a component colocated under a route cannot slip a
 * viewport height past the guard. `app/(app)/layout.tsx` is the ONE exclusion, listed
 * by EXACT path in `SHELL_EXCLUSIONS`: that file IS the shell, and its `h-screen` is
 * the invariant's anchor rather than a violation of it.
 * `test_shell_exclusion_stays_exactly_the_shell` asserts the exclusion list stays
 * exactly that one path, so it cannot silently widen to cover a real page.
 *
 * The `(auth)` route group (`login`, `logout`, `auth/callback`) is out of scope on
 * purpose: those pages render OUTSIDE this shell, ARE the viewport themselves, and
 * legitimately keep `min-h-screen`.
 *
 * Modeled on `no-light-mode-tokens.test.ts` / `no-hardcoded-colors.test.ts`: every
 * "zero offenders" assertion is anchored against a non-zero scanned-file count AND a
 * known page path, so a scope regression (a scan root that silently matches nothing)
 * cannot hide behind a permanent, un-failable `expect([]).toEqual([])`.
 */

import { existsSync, readFileSync } from "fs";
import { resolve } from "path";
import { ROOT, collectFilesByExtensions, relPath } from "@/tests/unit/helpers/tsxScan";

/** The route group rendered inside the shell. */
const APP_GROUP_DIR = resolve(ROOT, "app", "(app)");

const SHELL_PATH = "app/(app)/layout.tsx";

/**
 * The shell itself, excluded by EXACT path rather than by pattern so the exclusion is
 * auditable and cannot widen to cover a real page. `h-screen` here is the invariant's
 * anchor: something must own 100vh, and it is this file.
 */
const SHELL_EXCLUSIONS = [SHELL_PATH];

/** A known page in the group — the reported defect's own route — used as a scope anchor. */
const ANCHOR_PAGE = "app/(app)/chat/page.tsx";

/**
 * Viewport-height declarations, longest alternative first so a hit reports the whole
 * token (`min-h-screen`) instead of its `h-screen` tail. Deliberately unanchored on the
 * left, so Tailwind variant prefixes (`md:min-h-screen`, `lg:h-[100vh]`) are caught too.
 *
 * The bare viewport-unit alternatives cover style props (`style={{ height: "100vh" }}`)
 * and viewport-derived arbitrary values (`h-[calc(100vh-70px)]`) — a page recomputing
 * the shell's own arithmetic is the same defect one indirection away.
 *
 * `dvh`/`svh`/`lvh` are included alongside `vh` even though the observed defect used
 * only `min-h-screen`: `min-h-dvh` is Tailwind's modern spelling of the exact same
 * declaration, so leaving it out would make this guard bypassable by a rename. No file
 * in `apps/frontend` uses any of the three today (verified before writing this), so
 * they add coverage without a single pre-existing offender.
 */
const VIEWPORT_HEIGHT_RE =
  /min-h-screen|h-screen|min-h-\[100[dsl]?vh\]|h-\[100[dsl]?vh\]|min-h-[dsl]vh|h-[dsl]vh|100[dsl]?vh/g;

/**
 * Comment-scrubs `content` WITHOUT changing its line count, so an offense can be
 * reported as `file:line` and opened directly.
 *
 * The shared `tests/unit/helpers/stripComments.ts` is deliberately NOT reused here: it
 * DELETES whole comment lines, which shifts every subsequent line number. That is
 * harmless for its existing file-level callers and wrong for this guard. The rules are
 * otherwise identical — block comments (JSDoc headers and JSX block comments) plus
 * whole-line `//` and JSDoc-continuation lines are removed — except that removed text
 * is blanked in place instead of disappearing.
 *
 * This matters concretely rather than theoretically: the pages fixed alongside this
 * guard carry comments that NAME the class that was removed, to explain why. Without
 * scrubbing, the guard would flag its own documentation.
 */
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
 * Every `file:line (token)` viewport-height declaration in `absPath`.
 *
 * Uses `String.prototype.match` with the `g` flag (which returns a plain array of every
 * match) rather than `matchAll`: `tsconfig.json` sets no `target`, so it defaults to ES5
 * and `npm run typecheck` rejects iterating a `RegExpStringIterator` (TS2802). Only the
 * matched text is needed here, so the array form loses nothing.
 */
function findOffenders(absPath: string): string[] {
  const rel = relPath(absPath);
  const offenders: string[] = [];
  const lines = scrubCommentsPreservingLines(readFileSync(absPath, "utf-8")).split("\n");

  lines.forEach((line, idx) => {
    const tokens = line.match(VIEWPORT_HEIGHT_RE) ?? [];
    for (const token of tokens) {
      offenders.push(`${rel}:${idx + 1} (${token})`);
    }
  });

  return offenders;
}

describe("no-viewport-height-in-app-shell-pages — double-scrollbar regression guard", () => {
  let scannedFiles: string[];
  let scannedRelPaths: string[];

  beforeAll(() => {
    scannedFiles = collectFilesByExtensions(APP_GROUP_DIR, [".tsx"]).filter(
      (absPath) => !SHELL_EXCLUSIONS.includes(relPath(absPath))
    );
    scannedRelPaths = scannedFiles.map(relPath);
  });

  it("test_no_app_shell_page_declares_its_own_viewport_height: no .tsx under app/(app)/ except the shell itself declares min-h-screen / h-screen / a 100vh-derived height", () => {
    const offenders = scannedFiles.flatMap(findOffenders);

    // Anchors — same discipline as `no-light-mode-tokens.test.ts` and
    // `no-hardcoded-colors.test.ts::test_allowlist_entries_stay_accurate`. Without
    // them, a scan root that silently resolved to nothing (a renamed route group, an
    // `EXCLUDED_DIRS` regression) would leave `offenders` permanently empty and this
    // assertion would reduce to an un-failable `expect([]).toEqual([])`.
    expect(scannedFiles.length).toBeGreaterThan(0);
    expect(scannedRelPaths).toContain(ANCHOR_PAGE);

    expect(offenders).toEqual([]);
  });

  it("test_shell_exclusion_stays_exactly_the_shell: app/(app)/layout.tsx is the only excluded path, it exists, it is really skipped, and it does own the viewport height the pages must not declare", () => {
    // If this list ever grows, it must grow visibly, in a diff, with a reason — never
    // by a pattern quietly matching more than the shell.
    expect(SHELL_EXCLUSIONS).toEqual([SHELL_PATH]);

    const shellAbsPath = resolve(ROOT, "app", "(app)", "layout.tsx");
    expect(existsSync(shellAbsPath)).toBe(true);
    expect(scannedRelPaths).not.toContain(SHELL_PATH);

    // The exclusion is load-bearing rather than dead weight only while the shell
    // actually owns 100vh — that ownership is the other half of the invariant.
    const shellCode = scrubCommentsPreservingLines(readFileSync(shellAbsPath, "utf-8"));
    expect(shellCode).toContain("h-screen");
  });

  it("test_detector_catches_every_viewport_height_shape: the pattern matches each declared shape including variant-prefixed ones, and stays silent on the bounded parent-relative replacements", () => {
    const matches = (source: string) => source.match(VIEWPORT_HEIGHT_RE) ?? [];

    expect(matches('className="flex min-h-screen flex-col gap-4 p-4 md:p-6"')).toEqual([
      "min-h-screen",
    ]);
    expect(matches('<div className="flex h-screen">')).toEqual(["h-screen"]);
    expect(matches('className="min-h-[100vh]"')).toEqual(["min-h-[100vh]"]);
    expect(matches('className="h-[100vh]"')).toEqual(["h-[100vh]"]);
    expect(matches('style={{ height: "100vh" }}')).toEqual(["100vh"]);
    expect(matches('className="h-[calc(100vh-70px)]"')).toEqual(["100vh"]);
    // Variant prefixes must not launder the declaration.
    expect(matches('className="md:min-h-screen"')).toEqual(["min-h-screen"]);
    // The modern viewport units are the same declaration under another name.
    expect(matches('className="min-h-dvh"')).toEqual(["min-h-dvh"]);
    expect(matches('style={{ minHeight: "100dvh" }}')).toEqual(["100dvh"]);

    // The parent-relative replacements this fix lands are NOT offenses: `h-full` bounds
    // a page to `main` so its inner container is the only scroller, and `min-h-full`
    // lets a page grow so `main` is the only scroller.
    expect(matches('className="flex h-full min-h-0 flex-col gap-4 p-4 md:p-6"')).toEqual([]);
    expect(matches('className="flex min-h-full flex-col gap-6 p-8"')).toEqual([]);
  });
});
