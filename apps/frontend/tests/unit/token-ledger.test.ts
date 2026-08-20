/**
 * token-ledger.test.ts — WU-1 (Fase 1)
 *
 * "No dead CSS" as an executable gate rather than a manual audit. Reads every transitional
 * alias declared in `app/globals.css` (`--x: var(--y);`) and requires each one to still have
 * >=1 live `.tsx` consumer of its Tailwind class family. When the last consumer of a token
 * migrates away, this test fails — forcing the deletion-ledger entry (design.md Decision 1,
 * tasks.md Fase 9 / task 9.4) instead of letting the token rot silently.
 *
 * `ROOT`/`EXCLUDED_DIRS`/`collectTsxFiles` moved to `tests/unit/helpers/tsxScan.ts`
 * (lote 13, finding #13 of the 4R readability follow-up) — they used to be duplicated
 * verbatim here, in `no-hardcoded-colors.test.ts`, and in
 * `native-control-themed-background.test.ts`.
 *
 * `extractAliases` only matches the `--x: var(--y);` shape, so `--cta-hover` (a
 * DERIVED literal, not a var() alias — see `app/globals.css`'s header) is invisible to
 * it. It is still a batch #1 transitional value, so its live-consumer requirement is
 * asserted by its own dedicated test below instead (lote 13, finding #15).
 */

import { readFileSync } from "fs";
import { resolve } from "path";
import { ROOT, collectTsxFiles } from "@/tests/unit/helpers/tsxScan";

function readFile(rel: string): string {
  return readFileSync(resolve(ROOT, rel), "utf-8");
}

/** Extracts every `--name: var(--target);` alias declared in the :root block. */
function extractAliases(css: string): Array<{ name: string; target: string }> {
  const aliases: Array<{ name: string; target: string }> = [];
  const re = /--([\w-]+)\s*:\s*var\(--([\w-]+)\)\s*;/g;
  let match: RegExpExecArray | null;
  while ((match = re.exec(css)) !== null) {
    aliases.push({ name: match[1], target: match[2] });
  }
  return aliases;
}

/** True if any .tsx file uses a Tailwind class from the given token's family (e.g. bg-nav, hover:bg-nav, text-nav-foreground). */
function hasLiveConsumer(tokenName: string, files: string[]): boolean {
  const classRe = new RegExp(`(?:^|[\\s"'\`:])[\\w-]*-${tokenName}(?=[\\s"'\`)]|$)`);
  return files.some((file) => classRe.test(readFileSync(file, "utf-8")));
}

describe("token-ledger — no dead CSS", () => {
  let css: string;
  let aliases: Array<{ name: string; target: string }>;
  let tsxFiles: string[];

  beforeAll(() => {
    css = readFile("app/globals.css");
    aliases = extractAliases(css);
    tsxFiles = collectTsxFiles(ROOT);
  });

  it("declares exactly the batch #1 transitional aliases (--nav*, --cta*, --danger*) via var() indirection", () => {
    const asMap = new Map(aliases.map((a) => [a.name, a.target]));
    expect(asMap.get("nav")).toBe("card");
    expect(asMap.get("nav-foreground")).toBe("card-foreground");
    expect(asMap.get("cta")).toBe("primary");
    expect(asMap.get("cta-foreground")).toBe("primary-foreground");
    expect(asMap.get("danger")).toBe("destructive");
    expect(asMap.get("danger-foreground")).toBe("destructive-foreground");
  });

  it("test_no_dead_css_all_tokens_have_live_consumer_or_ledger_entry: every declared alias has >=1 live .tsx consumer of its Tailwind class family", () => {
    expect(aliases.length).toBeGreaterThan(0);
    const orphans = aliases.filter((a) => !hasLiveConsumer(a.name, tsxFiles));
    expect(orphans).toEqual([]);
  });

  it("test_cta_hover_derived_literal_has_live_consumer: --cta-hover is a DERIVED literal (not a var() alias, so extractAliases cannot see it) but is still a batch #1 transitional value and must keep >=1 live consumer (lote 13, finding #15)", () => {
    expect(css).toMatch(/--cta-hover:\s*186\s+67%\s+72%/);
    expect(hasLiveConsumer("cta-hover", tsxFiles)).toBe(true);
  });
});
