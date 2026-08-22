/**
 * tests/unit/helpers/stripComments.ts — shared text-scrubbing helper for guard tests
 * that must not treat prose/comments as real code (RELI-003).
 *
 * Extracted (FIXVAL-002, figma-conversation-chrome slice a, unit 13) from
 * `token-ledger.test.ts`'s own local copy, so `text-field.test.tsx`'s adoption-debt
 * guard can reuse the exact same comment-stripping behaviour instead of keeping a
 * second copy that could silently drift from it. `token-ledger.test.ts` now imports
 * this module instead of declaring its own local function.
 *
 * Removes block comments (`/* ... *\/`, which covers JSDoc headers and JSX `{/* ... *\/}`)
 * and whole-line `//` comments plus JSDoc continuation lines. Mid-line `//` is left
 * alone on purpose: a line such as `href="s3://bucket/key"` would otherwise lose its
 * tail, and with it any real class/markup sitting on the same line.
 */
export function stripComments(text: string): string {
  return text
    .replace(/\/\*[\s\S]*?\*\//g, " ")
    .split("\n")
    .filter((line) => {
      const t = line.trim();
      return !t.startsWith("//") && !t.startsWith("*");
    })
    .join("\n");
}
