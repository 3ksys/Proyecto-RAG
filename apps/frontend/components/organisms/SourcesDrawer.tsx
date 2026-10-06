/**
 * SourcesDrawer.tsx — Pure, controlled organism. Fase 6 (WU-7a), design.md Decisión 4.
 *
 * Renders the "Fuentes" panel (`1873:18764`, 489×916) over the existing
 * `components/ui/sheet.tsx` (Radix `Dialog`). Fully controlled: `{ sources, open,
 * onOpenChange }`. The caller (`ChatPanel`, Fase 7/WU-7b) owns WHICH message's sources
 * are shown and WHEN it opens — this component neither fetches nor renders the
 * "Fundamentado en N fuentes ›" affordance itself, because exactly ONE drawer is
 * mounted at `ChatPanel`'s root (a Sheet is modal, so only one can be open at a time)
 * while N messages each have their own affordance button.
 *
 * Cero fetch: `sources` is whatever the caller already has in memory
 * (`msg.response.sources`); this reuses `SourceGroupList`/`groupSources`, the same pure
 * helper `MessageBubble` already uses.
 *
 * Focus return on close (Escape or the X button): Radix's `Dialog.Content` (the modal
 * variant `SheetContent` uses) ALWAYS calls `event.preventDefault()` on its own
 * `onCloseAutoFocus` and then `context.triggerRef.current?.focus()` — but
 * `context.triggerRef` is only populated by an actual `<SheetTrigger>` child, which this
 * component deliberately does not render (no single trigger belongs to a drawer shared
 * by every message). Left alone, closing the drawer would focus nothing. `SheetContent`
 * forwards `onOpenAutoFocus`/`onCloseAutoFocus` straight to Radix's `Dialog.Content`, so
 * this component captures `document.activeElement` at the exact moment Radix's own
 * mount-autofocus event fires (before it moves focus into the dialog) and restores it
 * at the exact moment Radix's own unmount-autofocus event fires — using the same public
 * extension points Radix itself uses for a `<SheetTrigger>`, not a private ref hack.
 * Verified by reading `@radix-ui/react-dialog` and `@radix-ui/react-focus-scope` source
 * directly (this batch has no MCP access to Radix's docs either).
 *
 * Opening on a group (`focusGroup`, fragmentos-en-panel-de-fuentes): when a citation
 * chip `[n]` opens the drawer, `focusGroup = n`. In the same `onOpenAutoFocus` the
 * trigger (the chip) is remembered as usual, and then Radix's default "focus the first
 * tabbable" is prevented in favour of scrolling the group with badge `n` into view and
 * focusing it (the card is `tabIndex={-1}`: focusable, never tabbable). Closing returns
 * focus to the chip through the same `onCloseAutoFocus` path as the pill. The scroll is
 * `block: "nearest"` and the drawer lives in a portal, so no ancestor of the chat
 * transcript is scrolled (frontend-app-shell §el-chat-tiene-un-solo-scroller).
 *
 * Spec: answer-sources-drawer-opens-without-new-fetch,
 *       source-drawer-card-exposes-rest-and-hover-focus-states,
 *       la-cita-inline-abre-el-panel-en-su-grupo,
 *       panel-de-fuentes-contrato-visual-del-rebrand
 */

"use client";

import { useRef } from "react";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { SourceGroupList } from "@/components/molecules/SourceGroupList";
import type { QuerySource } from "@/types/api";

export interface SourcesDrawerProps {
  sources: QuerySource[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** 1-based group (badge number) to scroll to and focus on open; omitted => top. */
  focusGroup?: number;
}

export function SourcesDrawer({ sources, open, onOpenChange, focusGroup }: SourcesDrawerProps) {
  const triggerRef = useRef<HTMLElement | null>(null);
  const listRef = useRef<HTMLDivElement | null>(null);

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        // support-agent-answer-experience §panel-de-fuentes-contrato-visual-del-rebrand:
        // 489 wide on Surface, Surface Variant left border, side shadow. `sm:max-w-none`
        // lifts the primitive's 384px cap, which would otherwise win over the width.
        className="flex w-[489px] max-w-full flex-col gap-5 overflow-y-auto border-muted bg-card px-6 pt-6 shadow-sources-panel sm:max-w-none"
        onOpenAutoFocus={(event) => {
          // Remember what had focus right before Radix moves it (see file header).
          triggerRef.current = document.activeElement as HTMLElement | null;
          if (focusGroup === undefined) return; // Radix's default autofocus stands.
          const group = listRef.current?.querySelector<HTMLElement>(
            `[data-source-index="${focusGroup}"]`
          );
          if (!group) return;
          event.preventDefault();
          group.scrollIntoView({ block: "nearest" });
          group.focus();
        }}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          triggerRef.current?.focus();
        }}
      >
        <SheetHeader>
          <SheetTitle className="text-headline-sm font-medium text-foreground">Fuentes</SheetTitle>
          <SheetDescription>
            Estos son los fragmentos que la IA utilizó para construir la respuesta
          </SheetDescription>
        </SheetHeader>
        <div ref={listRef}>
          {/* showHeading=false: the SheetTitle above already says "Fuentes" */}
          <SourceGroupList sources={sources} showHeading={false} />
        </div>
      </SheetContent>
    </Sheet>
  );
}
