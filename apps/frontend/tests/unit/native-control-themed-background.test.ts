/**
 * native-control-themed-background.test.ts — corrective batch lote 8, finding G1.
 * Lote 12 (`review-reliability` findings F2, F3): `hasThemedBackground` now rejects
 * ANY variant-prefixed `bg-*` (not just `file:`), and the sweep test asserts a floor
 * on how many native controls it actually scanned, so a scope regression can't hide
 * behind a vacuous `expect([]).toEqual([])`. Both changes are documented in place below.
 *
 * Guards a CLASS of defect that neither `no-hardcoded-colors.test.ts` nor
 * `token-contrast.test.ts` can see: a native form control (`<input>`, `<textarea>`,
 * `<select>`) that declares NO background at all. Nothing WRONG is written on the
 * offending line — the className simply never sets a `bg-*` utility, so the element
 * falls back to the browser's user-agent default background (white, for text-like
 * inputs). Under the previous light theme that default happened to match the page;
 * the M3 dark flip exposed it as a white box on a dark screen
 * (`ChatComposer.tsx`'s question input, observed in a real browser at `/chat`).
 *
 * `no-hardcoded-colors.test.ts` hunts for a WRONG literal actually present in the
 * source — there is none here to find. `token-contrast.test.ts` measures the
 * contrast of a colour some token declares — there is no token to measure. Only an
 * absence check catches an absence.
 *
 * Method: statically scan every `.tsx` file for native form-control opening tags and
 * confirm each resolves to an explicit themed `bg-*` utility reachable from its own
 * className — whether a plain string literal or a `cn(...)` call; both land in the
 * same captured tag text, so no separate parsing path is needed for either shape.
 * Any `bg-*` occurrence carrying a Tailwind variant prefix (`file:bg-*`,
 * `hover:bg-*`, `disabled:bg-*`, `dark:bg-*`, etc.) does NOT count as a themed
 * background (review lote 12, finding F2 — a control whose ONLY `bg-*` is
 * variant-prefixed still has no background in its resting state, the exact defect
 * this guard exists to catch). `file:` / `hover:file:` is the one case that gets its
 * own allowlist entry instead of being treated as a defect: it paints the browser's
 * `::file-selector-button` pseudo-element, never the `<input>` element's own box —
 * see the allowlist entry below for why that specific case is nonetheless fine.
 *
 * Scope: this is a textual scan of JSX source, not a rendered-DOM/computed-style
 * check — it cannot see a background applied only via a parent CSS selector or a CSS
 * Module class. Every native control in this repo is styled by inline Tailwind
 * utilities on the element itself (confirmed by grep across `apps/frontend` before
 * writing this test: exactly 7 production `.tsx` files carry a native
 * `<input>`/`<select>`, none carry a `<textarea>`), so that gap is not live today.
 *
 * `ROOT`/`EXCLUDED_DIRS`/`collectTsxFiles`/`relPath` moved to
 * `tests/unit/helpers/tsxScan.ts` (lote 13, finding #13 of the 4R readability
 * follow-up) — they used to be duplicated verbatim here, in
 * `no-hardcoded-colors.test.ts`, and in `token-ledger.test.ts`.
 */

import { readFileSync } from "fs";
import { resolve } from "path";
import { ROOT, collectTsxFiles, relPath } from "@/tests/unit/helpers/tsxScan";

function lineNumberAt(content: string, index: number): number {
  return content.slice(0, index).split("\n").length;
}

/**
 * Matches one opening `<input>`/`<textarea>`/`<select>` tag, stopping at the first
 * bare `>` — an arrow function inside one of the tag's own inline props (e.g.
 * `onChange={(e) => setQuestion(e.target.value)}`, the pattern every controlled
 * field in this repo uses) is consumed as the two-character token `=>` FIRST, so its
 * internal `>` is never mistaken for the tag's real end. `matchAll`/`for...of` over a
 * regex iterator hits TS2802 under this project's tsconfig (no `target`/
 * `downlevelIteration` set — see `token-contrast.test.ts`'s 4R-transaction note for
 * the same issue), so this uses a manual `RegExp.exec` loop instead.
 */
const TAG_RE = /<(?:input|textarea|select)\b(?:=>|[^>])*?>/g;

/**
 * A `bg-*` Tailwind utility counts as a themed background ONLY when it is
 * UNCONDITIONAL — i.e. it applies to the control's own resting-state box with no
 * Tailwind variant prefix in front of it. A variant-prefixed occurrence (`file:bg-*`,
 * `hover:bg-*`, `disabled:bg-*`, `dark:bg-*`, ...) does NOT count: either it paints a
 * pseudo-element rather than the element's own box (`file:`, `hover:file:` — the
 * file-input-button case), or it only applies conditionally (on hover, on disabled, in
 * dark mode), which means the control's RESTING state still has no background of its
 * own and still falls back to the browser's user-agent default — the exact defect this
 * guard exists to catch (review lote 12, finding F2; proof: `ChatComposer.tsx`'s input
 * mutated from `bg-background` to `hover:bg-background` used to pass this guard).
 *
 * Detection: every Tailwind variant prefix ends in `:` immediately before the utility
 * it modifies (`hover:bg-x`, `dark:hover:bg-x`, `file:bg-x`), so checking the single
 * character right before the match start is sufficient — no need to enumerate variant
 * names.
 */
function hasThemedBackground(tagText: string): boolean {
  const re = /\bbg-[\w./-]+/g;
  let match: RegExpExecArray | null;
  while ((match = re.exec(tagText)) !== null) {
    const start = match.index;
    if (tagText.charAt(start - 1) !== ":") {
      return true;
    }
  }
  return false;
}

/**
 * Blanks out comment text (both `/* ... *\/` and `// ...`) with same-length spaces,
 * preserving every newline and character offset so `lineNumberAt` stays accurate.
 * Without this, a JSDoc line like `Renders a <select> with exactly 5 source types`
 * (a real line in `SourceTypeSelector.tsx`) reads as a `<select>` TAG to a naive
 * textual scan — confirmed by running this test against the unstripped content
 * first, which flagged exactly the 4 comment lines that mention `<select>`/`<input>`
 * in prose (`SourceTypeSelector.tsx` x2, `SourceConfigFields.tsx` x1,
 * `CreateSourceForm.tsx` x1 — its RESIL-105 comment literally says
 * `<input type="file">`).
 *
 * Narrow, accepted risk: a handful of `.tsx` files in this repo carry a `//` INSIDE
 * a string literal (e.g. `placeholder="https://openproject.example.com"`), which
 * this line-comment stripper cannot distinguish from a real comment. Verified by
 * grep before writing this function: every such occurrence sits on its own
 * dedicated attribute line, never sharing a line with a tag boundary or a `bg-*`
 * utility, so truncating that one attribute's tail is inert for this scan.
 */
function stripComments(content: string): string {
  const blank = (m: string) => m.replace(/[^\n]/g, " ");
  return content
    .replace(/\/\*[\s\S]*?\*\//g, blank)
    .replace(/\/\/[^\n]*/g, blank);
}

function findControlTags(content: string): Array<{ line: number; text: string }> {
  const scannable = stripComments(content);
  const tags: Array<{ line: number; text: string }> = [];
  TAG_RE.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = TAG_RE.exec(scannable)) !== null) {
    tags.push({ line: lineNumberAt(scannable, match.index), text: match[0] });
  }
  return tags;
}

interface AllowlistEntry {
  line: number;
  /** MUST describe why this exact control legitimately needs no themed `bg-*`. */
  reason: string;
}

/**
 * Explicit, commented allowlist for a control that legitimately resolves to no
 * themed `bg-*` on its own tag. Every entry's reasoning is re-verified by
 * `test_allowlist_entries_stay_accurate` below against the REAL file content — an
 * entry does not survive on faith once the control it excuses changes or disappears
 * (the same accuracy discipline `no-hardcoded-colors.test.ts` applies to its own
 * allowlist, 4R correction transaction finding T3).
 */
const ALLOWLIST: Record<string, AllowlistEntry[]> = {
  "components/molecules/SourceConfigFields.tsx": [
    {
      line: 227,
      reason:
        'native <input type="file"> paints no user-agent background fill in any ' +
        "evergreen browser (Chrome/Firefox/Edge render it as a button plus label " +
        "text over a transparent backdrop) — unlike text-like inputs, which DO get " +
        "a filled UA box (the exact mechanism behind finding G1). It shows whatever " +
        "surface sits behind it in the DOM, several ancestors up to this app's " +
        "`bg-background` page canvas — genuinely inheriting a themed background, " +
        "just not from its immediate parent (a plain, unstyled div).",
    },
  ],
  "components/organisms/NewAreaSourceModal.tsx": [
    {
      line: 271,
      reason:
        'Same class as SourceConfigFields.tsx:227 — native <input type="file"> ' +
        "paints no user-agent background, and this one is additionally " +
        '`className="hidden"` (triggered by clicking the dropzone `div`, which ' +
        "itself carries its own `bg-background`), so there is nothing for a " +
        "themed `bg-*` to paint over.",
    },
  ],
};

function findAllowlistEntry(rel: string, line: number): AllowlistEntry | undefined {
  return (ALLOWLIST[rel] ?? []).find((entry) => entry.line === line);
}

describe("native-control-themed-background — G1 guard (no UA-default colour leaks through)", () => {
  let allTsxFiles: string[];

  beforeAll(() => {
    allTsxFiles = collectTsxFiles(ROOT);
  });

  it("test_every_native_form_control_resolves_to_an_explicit_themed_background", () => {
    const offenders: string[] = [];
    let totalControlsScanned = 0;

    for (const absPath of allTsxFiles) {
      const rel = relPath(absPath);
      const content = readFileSync(absPath, "utf-8");

      for (const tag of findControlTags(content)) {
        totalControlsScanned++;
        if (hasThemedBackground(tag.text)) continue;
        if (findAllowlistEntry(rel, tag.line)) continue;
        offenders.push(`${rel}:${tag.line}`);
      }
    }

    expect(offenders).toEqual([]);

    // Anchor (review lote 12, finding F3). `offenders` starts empty and is only ever
    // APPENDED to, so a scope regression in `collectTsxFiles`/`EXCLUDED_DIRS` (e.g.
    // accidentally excluding `components/`, where every native control in this repo
    // lives) would make the assertion above a vacuous `expect([]).toEqual([])` — green
    // for having scanned nothing. Floor set to 5: today's real count is exactly 9
    // (`SourceTypeSelector.tsx`, `ui/text-field.tsx`, `CreateSourceForm.tsx`,
    // `ChatComposer.tsx`, `SourceConfigFields.tsx` x3 incl. the allowlisted `file`
    // input, `DocSearchInput.tsx`, `CollectionSelector.tsx` (renamed from
    // `ProjectSelector.tsx` by adr-040-rename-restante) — verified by grep before
    // writing this floor), so 5 tolerates a couple of controls being removed or
    // refactored away without forcing churn on this test, while still catching a
    // full-scope regression, which drops the count to 0.
    expect(totalControlsScanned).toBeGreaterThanOrEqual(5);
  });

  it("test_allowlist_entries_stay_accurate", () => {
    const staleEntries: string[] = [];

    for (const [rel, entries] of Object.entries(ALLOWLIST)) {
      const absPath = resolve(ROOT, rel);
      const content = readFileSync(absPath, "utf-8");
      const tagsByLine = new Map<number, string>();
      for (const tag of findControlTags(content)) {
        tagsByLine.set(tag.line, tag.text);
      }

      for (const entry of entries) {
        const tagText = tagsByLine.get(entry.line);

        if (!tagText) {
          staleEntries.push(
            `${rel}:${entry.line} (no native control tag starts on this line anymore)`
          );
          continue;
        }
        if (hasThemedBackground(tagText)) {
          staleEntries.push(
            `${rel}:${entry.line} (now resolves to a themed bg-*; the allowlist entry is no longer needed)`
          );
          continue;
        }
        if (!/type=["']file["']/.test(tagText)) {
          staleEntries.push(
            `${rel}:${entry.line} (no longer a type="file" input; the excusing reason no longer applies)`
          );
        }
      }
    }

    expect(staleEntries).toEqual([]);
  });
});
