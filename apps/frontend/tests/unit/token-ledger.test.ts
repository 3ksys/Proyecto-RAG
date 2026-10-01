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
import { stripComments } from "@/tests/unit/helpers/stripComments";

function readFile(rel: string): string {
  return readFileSync(resolve(ROOT, rel), "utf-8");
}

/**
 * Extracts every `--name: var(--target);` alias declared in the :root block.
 *
 * Comments are stripped FIRST (RELI-003). globals.css documents this very shape inside a
 * comment, so without the strip a phantom alias `x -> y` is extracted from prose. It went
 * unnoticed because a second comment elsewhere (`centre-x` in HomeClient.tsx) satisfied
 * hasLiveConsumer for it — two comment-scanning bugs cancelling each other out and leaving
 * the guard green.
 */
function extractAliases(css: string): Array<{ name: string; target: string }> {
  const aliases: Array<{ name: string; target: string }> = [];
  const re = /--([\w-]+)\s*:\s*var\(--([\w-]+)\)\s*;/g;
  css = stripComments(css);
  let match: RegExpExecArray | null;
  while ((match = re.exec(css)) !== null) {
    aliases.push({ name: match[1], target: match[2] });
  }
  return aliases;
}

/**
 * True if any .tsx file uses a Tailwind class from the given token's family (e.g.
 * bg-nav, hover:bg-nav, text-nav-foreground, text-nav-foreground/70).
 *
 * The trailing lookahead admits `/` (a Tailwind opacity modifier, e.g. `/70`) in
 * addition to whitespace/quotes/backtick/closing-paren/end-of-string — without it,
 * `text-nav-foreground/70` (AppNav.tsx:110, the ONLY consumer of --nav-foreground once
 * D7 removes ChatPanel.tsx's plain usage) is invisible to this guard and gets reported
 * as a false orphan (design.md Decision 1, `test_has_live_consumer_recognizes_opacity_modifier_and_variant_prefix`).
 */
/**
 * stripComments — moved to `tests/unit/helpers/stripComments.ts` (FIXVAL-002,
 * figma-conversation-chrome slice a, unit 13) so `text-field.test.tsx`'s adoption-debt
 * guard can reuse this exact comment-stripping behaviour instead of keeping a second,
 * potentially drifting copy. Imported above; no local copy lives here anymore.
 */

/**
 * Text-level core of hasLiveConsumer, exposed so the comment-stripping behaviour can be
 * asserted directly instead of through a fixture file.
 */
function hasLiveConsumerInText(tokenName: string, text: string): boolean {
  const classRe = new RegExp(`(?:^|[\\s"'\`:])[\\w-]*-${tokenName}(?=[\\s"'\`)/]|$)`);
  return classRe.test(stripComments(text));
}

function hasLiveConsumer(tokenName: string, files: string[]): boolean {
  return files.some((file) =>
    hasLiveConsumerInText(tokenName, readFileSync(file, "utf-8"))
  );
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
    expect(css).toMatch(/--cta-hover:\s*187\.6\s+100%\s+67\.9%/);
    expect(hasLiveConsumer("cta-hover", tsxFiles)).toBe(true);
  });

  it("test_has_live_consumer_recognizes_opacity_modifier_and_variant_prefix: AppNav.tsx:110 consumes --nav-foreground ONLY as `text-nav-foreground/70` (a Tailwind opacity modifier) — hasLiveConsumer's trailing lookahead MUST admit `/` or this real consumer is reported as a false orphan (design.md Decision 1, spec `no-dead-css-ledger`)", () => {
    const appNavFile = tsxFiles.find((f) => f.endsWith("AppNav.tsx"));
    expect(appNavFile).toBeDefined();
    // Isolated to AppNav.tsx alone: ChatPanel.tsx also consumes --nav-foreground, but
    // WITHOUT an opacity modifier, so checking the full tsxFiles list would already pass
    // today and mask the bug this test exists to catch.
    expect(hasLiveConsumer("nav-foreground", [appNavFile as string])).toBe(true);
  });
});

/**
 * Batch #2a ledger (design.md Decision 2, requirement `m3-batch2a-token-additions`).
 *
 * Of the 13 tokens `figma-context.md` captured that batch #1 missed, 7 land in
 * `globals.css`/`tailwind.config.ts` with a real consumer (or, for `title-lg`, a
 * documented anti-drift seam — same precedent as `body-lg`/`label-lg`/`label-md` in
 * `tokens.test.ts`). The other 6 do NOT land: each is recorded here with the reason,
 * per `no-dead-css-ledger` — a captured token without a real consumer is dead CSS
 * whether it is being removed or being added.
 */
interface Batch2aLedgerEntry {
  token: string;
  capturedValue: string;
  reason: string;
}

const BATCH_2A_LEDGER: Batch2aLedgerEntry[] = [
  {
    token: "Schemes/On Background",
    capturedValue: "#dee4e4",
    reason:
      "indistinguishable from --foreground (#dee3e6); lands once a node proves a genuinely distinct use",
  },
  {
    token: "space-025",
    capturedValue: "2px",
    reason: "Tailwind's default spacing scale already gives 2px (0.5); a custom key would be dead config",
  },
  {
    token: "space-050",
    capturedValue: "4px",
    reason: "Tailwind's default spacing scale already gives 4px (1); a custom key would be dead config",
  },
  {
    token: "space-250",
    capturedValue: "20px",
    reason: "Tailwind's default spacing scale already gives 20px (5); a custom key would be dead config",
  },
  {
    token: "State Layers/On Surface/Opacity-10",
    capturedValue: "#e6e0e91a",
    reason:
      "expressed as bg-foreground/10; #e6e0e9 is M3's baseline on-surface, not this repo's (#dee3e6) — " +
      "declaring it would create a near-duplicate on-surface token, the exact drift the token layer exists to avoid",
  },
  {
    // rebrand-tekiio-ui: landed with batch #2a for the sources drawer, its ONLY consumer.
    // The rebrand moves that drawer to the side shadow `sources-panel`
    // (support-agent-answer-experience §panel-de-fuentes-contrato-visual-del-rebrand), so
    // the key is removed with it — the `m3-xl` rule: orphaned keys go, never exempted.
    token: "M3/Elevation Light/2",
    capturedValue: "0 2px 6px 2px #00000026, 0 1px 2px 0 #0000004D",
    reason:
      "retired by rebrand-tekiio-ui: its only consumer (SourcesDrawer) now uses the sources-panel side shadow",
  },
];

describe("token-ledger — batch #2a additions (design.md Decision 2)", () => {
  let css: string;
  let config: string;

  beforeAll(() => {
    css = readFile("app/globals.css");
    config = readFile("tailwind.config.ts");
  });

  // `Schemes/On Secondary Fixed` LEFT this ledger with rebrand-tekiio-ui: it lands at the
  // rebrand value #041816 (not the captured #10181d) with the General home card as its
  // consumer, so it is now asserted in BATCH_2A_LANDED_KEYS below instead.
  it("test_batch_2a_tokens_without_a_consumer_are_ledgered_not_landed: the tokens without a real consumer are recorded with a non-empty reason, and none of them was landed as a new CSS variable or Tailwind config key", () => {
    expect(BATCH_2A_LEDGER).toHaveLength(6);
    for (const entry of BATCH_2A_LEDGER) {
      expect(entry.reason.length).toBeGreaterThan(0);
    }

    // None of the 6 ledgered tokens leaked into globals.css as a landed CSS variable.
    expect(css).not.toMatch(/--on-background\s*:/);
    expect(css).not.toMatch(/--opacity-10\s*:/);

    // None of the 6 ledgered tokens leaked into tailwind.config.ts as a new config key.
    expect(config).not.toMatch(/space-025|space-050|space-250/);
    expect(config).not.toMatch(/on-background/);
    expect(config).not.toMatch(/"m3-2"/);
  });
});

describe("token-ledger — the guard must not count prose as a consumer (RELI-003)", () => {
  let tsxFiles: string[];

  beforeAll(() => {
    tsxFiles = collectTsxFiles(ROOT);
  });

  it("test_has_live_consumer_ignores_comments: a token named ONLY inside comments is not a live consumer — otherwise the guard reports a live consumer for CSS nothing renders", () => {
    // ChatPanel.tsx mentions `bg-nav` TWICE, both times in prose explaining that it
    // deliberately does NOT use that token: once in the file's JSDoc header and once in
    // a JSX comment above the user-question bubble. It renders no `-nav` class at all.
    // Counting those mentions would let `--nav: var(--card)` survive as dead CSS with
    // this guard green — exactly the failure it exists to prevent.
    const chatPanel = tsxFiles.find((f) => f.endsWith("ChatPanel.tsx"));
    expect(chatPanel).toBeDefined();
    expect(readFileSync(chatPanel!, "utf-8")).toMatch(/bg-nav/); // the prose is really there
    expect(hasLiveConsumer("nav", [chatPanel!])).toBe(false);

    // Positive control: a real class in the same file shape IS still detected, so the
    // fix suppresses comments only — it does not blind the guard.
    expect(hasLiveConsumerInText("nav", '<div className="bg-nav" />')).toBe(true);
    expect(hasLiveConsumerInText("nav", "/* deliberately not bg-nav */")).toBe(false);
    expect(hasLiveConsumerInText("nav", "// avoid bg-nav here")).toBe(false);
    expect(hasLiveConsumerInText("nav", ' * pairs with bg-nav in the header')).toBe(false);
  });

  it("test_extract_aliases_ignores_documented_examples: globals.css documents the `--name: var(--target)` shape INSIDE a comment; extracting it yields a phantom alias that no CSS declares", () => {
    const css = readFile("app/globals.css");
    expect(css).toMatch(/--x: var\(--y\)/); // the documented example is really there
    const names = extractAliases(css).map((a) => a.name);
    expect(names).not.toContain("x");
    // The six real transitional aliases are still extracted.
    expect(names).toEqual(
      expect.arrayContaining([
        "nav",
        "nav-foreground",
        "cta",
        "cta-foreground",
        "danger",
        "danger-foreground",
      ])
    );
  });

  it("test_real_nav_consumers_survive_the_comment_strip: the two genuine consumers of the --nav family are still seen, so the strip did not create a false orphan", () => {
    const appNav = tsxFiles.find((f) => f.endsWith("AppNav.tsx"));
    const userMenu = tsxFiles.find((f) => f.endsWith("UserMenuClient.tsx"));
    expect(appNav).toBeDefined();
    expect(userMenu).toBeDefined();
    expect(hasLiveConsumer("nav-foreground", [appNav!])).toBe(true);
    expect(hasLiveConsumer("nav", [userMenu!])).toBe(true);
  });
});

/**
 * The 7 tokens design.md Decision 2 marked "Aterriza" (rows 1, 4, 5, 9, 10, 11, 12).
 *
 * Each key is also the suffix of the Tailwind utility it produces
 * (`bg-on-secondary-container`, `rounded-m3-xl`, `text-title-lg`, `shadow-m3-2`, ...), so
 * `hasLiveConsumer` — which matches `[\w-]*-<key>` — works unchanged for all seven.
 *
 * `m3-xl` under rebrand-tekiio-ui (spec `m3-batch2a-token-additions`, "Baja de m3-xl"): the
 * chat composer moves to a 4px outlined field, so the spec required dropping the key if
 * that left it orphaned. It does not: on 2026-10-01 `rounded-m3-xl` still had live
 * consumers outside the composer (`components/ui/text-field.tsx`, `MemberSubjectFields`,
 * `PersonalProjectsPanel`, `NewAreaSourceModal`, `ProjectAssistantAnsweredState`,
 * `ProjectAssistantLoadingState`), so the key and this entry STAY. If the last one goes,
 * `test_every_landed_batch_2a_token_has_a_consumer_or_a_recorded_reason` fails and the key
 * is deleted with this entry — never exempted in `LANDED_WITHOUT_CONSUMER`.
 */
const BATCH_2A_LANDED_KEYS = [
  "on-secondary-container",
  // Row 3, landed by rebrand-tekiio-ui at #041816 (General home card).
  "on-secondary-fixed",
  "m3-lg",
  "m3-xl",
  "title-lg",
  "title-md",
  "label-sm",
];

/**
 * Landed keys that deliberately have NO consumer yet, each with the reason on record.
 *
 * The spec (`m3-batch2a-token-additions`) allows a captured token to land only with a real
 * verified consumer, and requires any token without one to be recorded with its reason.
 * `BATCH_2A_LEDGER` covers the tokens that did NOT land; this covers the inverse case.
 */
// "title-lg" landed here as an anti-drift seam with no consumer yet (design.md
// Decision 2, fila 9). The comment that used to live in this map predicted its
// consumer would arrive with "the ModuleCard corrective" — that correction shipped
// using `text-headline-sm` instead (see `ModuleCard.tsx`'s own header note), so the
// prediction was stale. The real first consumer is `ProjectAssistantEmptyState.tsx`
// (figma-migration-ledger.json batch B, item B.1, sub-batch B-ii-a), so this map is
// empty again — every batch #2a landed key now has a live consumer.
const LANDED_WITHOUT_CONSUMER: Record<string, string> = {};

/**
 * Role tokens rebrand-tekiio-ui adds (spec `rebrand-token-set-y-state-layers`). Each lands
 * in the Batch B unit that also lands its consumer, and joins this list then — a token
 * listed here without a consumer is exactly the dead CSS `no-dead-css-ledger` forbids.
 */
const REBRAND_ROLE_TOKENS = [
  "on-primary-container",
  "on-secondary-fixed",
  "success-container",
  "on-success-container",
  "warning-container",
  "on-warning-container",
];

describe("token-ledger — rebrand role tokens", () => {
  let css: string;
  let config: string;
  let tsxFiles: string[];

  beforeAll(() => {
    css = readFile("app/globals.css");
    config = readFile("tailwind.config.ts");
    tsxFiles = collectTsxFiles(ROOT);
  });

  it("test_every_rebrand_token_has_a_live_consumer", () => {
    const report = REBRAND_ROLE_TOKENS.map((token) => ({
      token,
      declared: new RegExp(`--${token}\\s*:`).test(css),
      mapped: config.includes(`hsl(var(--${token}))`),
      consumed: hasLiveConsumer(token, tsxFiles),
    }));
    expect(report).toEqual(
      REBRAND_ROLE_TOKENS.map((token) => ({ token, declared: true, mapped: true, consumed: true }))
    );
  });
});

describe("token-ledger — landed batch #2a tokens (VER-001)", () => {
  let tsxFiles: string[];

  beforeAll(() => {
    tsxFiles = collectTsxFiles(ROOT);
  });

  it("test_every_landed_batch_2a_token_has_a_consumer_or_a_recorded_reason: the ledger guard only ever asserted that the NON-landed tokens stayed out; nothing asserted the converse, so a token could land with no consumer and no ledger entry and every gate stayed green (VER-001)", () => {
    const orphans = BATCH_2A_LANDED_KEYS.filter(
      (key) => !hasLiveConsumer(key, tsxFiles) && !(key in LANDED_WITHOUT_CONSUMER)
    );
    expect(orphans).toEqual([]);
  });

  it("test_landed_without_consumer_exemptions_are_neither_stale_nor_empty: an exemption for a key that HAS gained a consumer is stale bookkeeping, and an empty reason is not a record", () => {
    for (const [key, reason] of Object.entries(LANDED_WITHOUT_CONSUMER)) {
      expect(BATCH_2A_LANDED_KEYS).toContain(key);
      expect(reason.trim().length).toBeGreaterThan(0);
      expect(hasLiveConsumer(key, tsxFiles)).toBe(false);
    }
  });
});
