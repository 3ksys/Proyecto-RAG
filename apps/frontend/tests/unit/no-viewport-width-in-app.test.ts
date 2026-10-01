/**
 * no-viewport-width-in-app.test.ts — horizontal-overflow regression guard.
 *
 * Change: `chat-markdown-y-desborde`. Spec: frontend-app-shell
 * §el-documento-nunca-desborda-en-horizontal.
 *
 * `100vw` (and Tailwind's `w-screen`, which is `width: 100vw`) INCLUDES the width of
 * the vertical scrollbar. Any element sized to it inside a page that has a vertical
 * scrollbar is wider than the document's client width, so the document grows a
 * horizontal scrollbar — the classic page-level overflow. Inside the `(app)` shell the
 * width budget belongs to the flex row (309px sidebar + `flex-1 min-w-0` column);
 * nothing below it may size against the viewport width.
 *
 * Measured before writing this guard: no file under `app/` or `components/` uses any
 * of these tokens today, so the guard pins the invariant without a pre-existing
 * offender. It is a DECLARATION guard (jsdom has no layout); the geometry is measured
 * by `tests/e2e/chat-no-horizontal-overflow.spec.ts`.
 *
 * Every "zero offenders" assertion is anchored on a non-zero scanned count and a known
 * file, so a scan root that silently matches nothing cannot pass vacuously.
 */

import { readFileSync } from "fs";
import { resolve } from "path";
import { ROOT, collectFilesByExtensions, relPath } from "@/tests/unit/helpers/tsxScan";

const SCAN_DIRS = [resolve(ROOT, "app"), resolve(ROOT, "components")];

const ANCHOR_FILE = "components/molecules/MessageBubble.tsx";

/** Viewport-width declarations, with or without Tailwind variant prefixes. */
const VIEWPORT_WIDTH_RE = /(?:min-|max-)?w-screen|100[dsl]?vw|w-[dsl]vw/g;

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

function findOffenders(absPath: string): string[] {
  const rel = relPath(absPath);
  const offenders: string[] = [];
  scrubCommentsPreservingLines(readFileSync(absPath, "utf-8"))
    .split("\n")
    .forEach((line, idx) => {
      for (const token of line.match(VIEWPORT_WIDTH_RE) ?? []) {
        offenders.push(`${rel}:${idx + 1} (${token})`);
      }
    });
  return offenders;
}

describe("no viewport-width sizing under app/ and components/", () => {
  const files = SCAN_DIRS.flatMap((dir) => collectFilesByExtensions(dir, [".tsx", ".ts"]));

  it("scans a non-empty set that includes the answer renderer", () => {
    expect(files.length).toBeGreaterThan(20);
    expect(files.map(relPath)).toContain(ANCHOR_FILE);
  });

  it("the regex catches every spelling it claims to (self-test)", () => {
    const sample = 'w-screen md:min-w-screen max-w-screen w-[100vw] style={{ width: "100dvw" }} w-svw';
    expect(sample.match(VIEWPORT_WIDTH_RE)).toEqual([
      "w-screen",
      "min-w-screen",
      "max-w-screen",
      "100vw",
      "100dvw",
      "w-svw",
    ]);
  });

  it("test_no_element_under_the_shell_sizes_against_the_viewport_width", () => {
    expect(files.flatMap(findOffenders)).toEqual([]);
  });
});
