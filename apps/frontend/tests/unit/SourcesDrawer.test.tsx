/**
 * SourcesDrawer.test.tsx — Strict TDD (RED first). Fase 6 (WU-7a) task 6.2.
 *
 * `SourcesDrawer` is a PURE, fully controlled organism (design.md Decisión 4):
 * `{ sources, open, onOpenChange }`, over `components/ui/sheet.tsx` (Radix Dialog).
 * It owns NEITHER the "Fundamentado en N fuentes ›" affordance (that lives in
 * `MessageBubble`, wired by `ChatPanel` in Fase 7) NOR any fetch — `sources` is
 * whatever the caller already has in memory (`msg.response.sources`). Because only
 * ONE `SourcesDrawer` is mounted at `ChatPanel`'s root (Decisión 4: a Sheet is modal,
 * so at most one can be open), these tests exercise it exactly the way `ChatPanel`
 * will: an external trigger button flips a local `open` boolean.
 *
 * Focus return (`test_source_drawer_closes_on_escape_or_close_button_and_returns_focus`):
 * Radix's `Dialog.Content` (modal variant) ALWAYS calls `event.preventDefault()` on its
 * `onCloseAutoFocus` handler and then `context.triggerRef.current?.focus()` — but
 * `context.triggerRef` is only populated by rendering `<SheetTrigger>`, which
 * `SourcesDrawer` deliberately does NOT do (no single trigger belongs to it — see file
 * header of `SourcesDrawer.tsx`). Verified against `node_modules/@radix-ui/react-dialog`
 * and `@radix-ui/react-focus-scope` source before writing this test — see
 * apply-progress.md for the exact call chain. `SourcesDrawer` restores focus itself via
 * `onOpenAutoFocus`/`onCloseAutoFocus` passed to `SheetContent`.
 *
 * Tests:
 *   test_fundamentado_affordance_opens_drawer_with_current_answer_sources_no_fetch
 *   test_source_drawer_closes_on_escape_or_close_button_and_returns_focus
 *
 * Spec: answer-sources-drawer-opens-without-new-fetch
 */

import { useState } from "react";
import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, cleanup, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { MessageBubble } from "@/components/molecules/MessageBubble";
import { SourcesDrawer } from "@/components/organisms/SourcesDrawer";
import type { QuerySource } from "@/types/api";

const THREE_SOURCES: QuerySource[] = [
  { source_url: "s3://bucket/a.pdf", chunk_index: 0 },
  { source_url: "s3://bucket/b.pdf", chunk_index: 1 },
  { source_url: "s3://bucket/c.pdf", chunk_index: 2 },
];

/** Mirrors how ChatPanel (Fase 7) will own `open`: an external button flips it. */
function Harness({ sources }: { sources: QuerySource[] }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Fundamentado en {sources.length} fuentes ›
      </button>
      <SourcesDrawer sources={sources} open={open} onOpenChange={setOpen} />
    </>
  );
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("SourcesDrawer — pure, controlled organism", () => {
  it("test_fundamentado_affordance_opens_drawer_with_current_answer_sources_no_fetch", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const user = userEvent.setup();
    render(<Harness sources={THREE_SOURCES} />);

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /fundamentado en 3 fuentes/i }));

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toBeInTheDocument();
    expect(screen.getByText("Fuentes")).toBeInTheDocument();
    // `getByText("Fuentes")` matches the SheetTitle by EXACT string, so on its own it
    // passes with showHeading either way. This is the assertion that actually pins
    // showHeading={false}: the list must NOT add its own "Fuentes (N)" label under the
    // drawer's title (RELI-005).
    expect(screen.queryByText(/^Fuentes \(\d+\)$/)).not.toBeInTheDocument();
    expect(
      screen.getByText(
        "Estos son los fragmentos que la IA utilizó para construir la respuesta"
      )
    ).toBeInTheDocument();

    // Exactly the current answer's sources — no new fetch triggered by opening it.
    expect(screen.getAllByTestId("source-group")).toHaveLength(3);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  // rebrand-tekiio-ui — support-agent-answer-experience §panel-de-fuentes-contrato-visual-del-rebrand
  // Scenario: el título del panel usa headline-sm display
  it("test_sources_drawer_title_uses_headline_sm_display", async () => {
    const user = userEvent.setup();
    render(<Harness sources={THREE_SOURCES} />);
    await user.click(screen.getByRole("button", { name: /fundamentado/i }));
    const dialog = await screen.findByRole("dialog");

    const title = screen.getByText("Fuentes");
    expect(title).toHaveClass("text-headline-sm", "text-foreground");
    expect(title.className).not.toMatch(/\btext-lg\b|font-semibold/);

    // The panel: 489 wide on Surface, Surface Variant left border, side shadow; the
    // primitive's sm:max-w-sm cap would otherwise clamp it to 384px.
    expect(dialog).toHaveClass("w-[489px]", "bg-card", "border-muted", "shadow-sources-panel");
    expect(dialog).not.toHaveClass("sm:max-w-sm");
    expect(dialog).not.toHaveClass("bg-background");
  });

  // Scenario: cada ítem lleva borde Outline y su conteo de fragmentos
  it("test_sources_drawer_items_have_outline_border_and_fragment_count", async () => {
    const user = userEvent.setup();
    const sources: QuerySource[] = [
      { source_url: "s3://bucket/uno.pdf", chunk_index: 0 },
      { source_url: "s3://bucket/tres.pdf", chunk_index: 0 },
      { source_url: "s3://bucket/tres.pdf", chunk_index: 1 },
      { source_url: "s3://bucket/tres.pdf", chunk_index: 2 },
    ];
    render(<Harness sources={sources} />);
    await user.click(screen.getByRole("button", { name: /fundamentado/i }));
    await screen.findByRole("dialog");

    const items = screen.getAllByTestId("source-group");
    expect(items).toHaveLength(2);
    for (const item of items) {
      expect(item).toHaveClass("border", "border-input", "rounded-lg");
    }
    for (const label of ["1 fragmento", "3 fragmentos"]) {
      expect(screen.getByText(label)).toHaveClass("text-body-sm", "text-muted-foreground");
    }
  });

  // fragmentos-en-panel-de-fuentes — Scenario: ningún ítem del panel es enlace ni lleva
  // ícono de enlace (source_url is a file name, not a navigable URL).
  it("test_sources_drawer_items_are_not_links", async () => {
    const user = userEvent.setup();
    const sources: QuerySource[] = [
      { source_url: "s3://bucket/uno.pdf", chunk_index: 0, text: "primero" },
      { source_url: "s3://bucket/dos.pdf", chunk_index: 3, text: "segundo" },
    ];
    render(<Harness sources={sources} />);
    await user.click(screen.getByRole("button", { name: /fundamentado/i }));
    const dialog = await screen.findByRole("dialog");

    const items = screen.getAllByTestId("source-group");
    expect(items).toHaveLength(2);
    for (const item of items) {
      expect(item.tagName).not.toBe("A");
      expect(item).not.toHaveAttribute("href");
      expect(item).not.toHaveAttribute("target");
      expect(item.querySelector("a, [href], [target]")).toBeNull();
      // The retired link icon was lucide's ExternalLink; the card carries no icon now.
      expect(item.querySelector("svg")).toBeNull();
    }
    expect(dialog.querySelector('[target="_blank"]')).toBeNull();
    expect(within(dialog).queryAllByRole("link")).toHaveLength(0);
  });

  it("test_source_drawer_closes_on_escape_or_close_button_and_returns_focus", async () => {
    const user = userEvent.setup();
    render(<Harness sources={THREE_SOURCES} />);
    const trigger = screen.getByRole("button", { name: /fundamentado/i });

    // Escape path
    await user.click(trigger);
    await screen.findByRole("dialog");
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(trigger).toHaveFocus();

    // Close-button path
    await user.click(trigger);
    await screen.findByRole("dialog");
    await user.click(screen.getByRole("button", { name: /close/i }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(trigger).toHaveFocus();
  });
});

/**
 * paralelo-retrieval-y-conteo-fuentes — the `Harness` above builds its own trigger
 * from `sources.length`, so it never exercised the real pill. This wires the REAL
 * `MessageBubble` pill to the drawer, with several fragments per document.
 */
function BubbleWithDrawer({ sources }: { sources: QuerySource[] }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <MessageBubble
        answer="Answer."
        sources={sources}
        confidence={0.8}
        onOpenSources={() => setOpen(true)}
      />
      <SourcesDrawer sources={sources} open={open} onOpenChange={setOpen} />
    </>
  );
}

describe("SourcesDrawer — opened from the real MessageBubble pill", () => {
  it("test_pill_and_drawer_agree_on_document_count_with_several_fragments_per_document", async () => {
    const user = userEvent.setup();
    const sources: QuerySource[] = [
      { source_url: "s3://bucket/a.pdf", chunk_index: 0 },
      { source_url: "s3://bucket/a.pdf", chunk_index: 1 },
      { source_url: "s3://bucket/a.pdf", chunk_index: 2 },
      { source_url: "s3://bucket/b.pdf", chunk_index: 0 },
      { source_url: "s3://bucket/b.pdf", chunk_index: 1 },
      { source_url: "s3://bucket/b.pdf", chunk_index: 2 },
      { source_url: "s3://bucket/c.pdf", chunk_index: 0 },
    ];
    render(<BubbleWithDrawer sources={sources} />);

    await user.click(screen.getByRole("button", { name: /^Fundamentado en 3 fuentes$/ }));
    const dialog = await screen.findByRole("dialog");

    expect(within(dialog).getAllByTestId("source-group")).toHaveLength(3);
    expect(within(dialog).getAllByText("3 fragmentos")).toHaveLength(2);
    expect(within(dialog).getAllByText("1 fragmento")).toHaveLength(1);
  });
});
