/**
 * CollectionMultiSelector.tsx — Pure molecule: pick "Todas", one or some collections.
 *
 * Built here, with NO new dependency: `package.json` carries only Radix `dialog`,
 * `hover-card`, `slot` and `tooltip`, none of which is a multi-select listbox. Its
 * accessibility contract is normative
 * (frontend-design-system §selector-multiple-de-colecciones-accesible):
 *
 *   - trigger: a real `<button>` with `aria-haspopup="listbox"`, `aria-expanded` and
 *     `aria-controls`; its accessible name carries the visible label.
 *   - panel: `role="listbox"` + `aria-multiselectable="true"`; every collection is a
 *     `role="option"` with `aria-selected`. The FIRST option is "Todas las colecciones",
 *     whose `aria-checked` is tri-state (`true` / `false` / `mixed`).
 *   - keyboard: roving focus (`tabIndex` 0 only on the focused option). Opening focuses
 *     "Todas"; ArrowDown/ArrowUp move (clamped, no wrap), Home/End jump, Space toggles
 *     the focused option, Escape closes AND returns focus to the trigger, Tab closes and
 *     lets focus move on. ArrowDown on the closed trigger opens it.
 *   - click outside: `mousedown` on `document` outside the container closes, the same
 *     shape as `ConversationListItemClient` / `UserMenuClient`.
 *
 * The checks are decorative `span`s (`aria-hidden`), NOT `<input type="checkbox">`: an
 * interactive control nested inside an `option` is invalid, and there is then no native
 * control here that could fall back to the user agent's white box on a dark screen.
 *
 * PURE over the selection: no data hooks, no store, no HTTP. `selection` comes in,
 * `onSelectionChange` reports the next value; the only local state is open/focus. The
 * selection RULES (resolve, toggle, tri-state) live in `lib/collectionSelection.ts`,
 * shared by `/sources` and the drive sync log; each screen passes its own set.
 *
 * "Todas las colecciones" is shown ONLY for the symbolic `"all"`: a list that happens to
 * cover today's set is labelled as a list ("N colecciones", or the one name), because it
 * does not include the next collection (RELIABILITY-003).
 */

"use client";

import { useEffect, useId, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { Check, ChevronDown, Minus } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  allCollectionsState,
  resolveSelectedCollectionIds,
  toggleAllCollections,
  toggleCollection,
  type CollectionSelection,
} from "@/lib/collectionSelection";

const ALL_LABEL = "Todas las colecciones";

export interface CollectionMultiSelectorProps {
  /** The resolved set (`GET /collections`), in its order. */
  collectionIds: string[];
  collectionNames?: Record<string, string>;
  selection: CollectionSelection;
  onSelectionChange: (next: CollectionSelection) => void;
}

/**
 * "Todas las colecciones" (symbolic `"all"` only) / the one name / "N colecciones" /
 * "Ninguna colección".
 */
function triggerLabel(
  selection: CollectionSelection,
  selectedIds: string[],
  nameOf: (id: string) => string
): string {
  if (selectedIds.length === 0) return "Ninguna colección";
  if (selection === "all") return ALL_LABEL;
  if (selectedIds.length === 1) return nameOf(selectedIds[0]);
  return `${selectedIds.length} colecciones`;
}

interface CheckMarkProps {
  state: "true" | "false" | "mixed";
}

/** Decorative check box. The state a screen reader hears is on the option itself. */
function CheckMark({ state }: CheckMarkProps) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "flex size-4 shrink-0 items-center justify-center rounded-sm border",
        state === "false"
          ? "border-input bg-background"
          : "border-primary bg-primary text-primary-foreground"
      )}
    >
      {state === "true" && <Check className="size-3" />}
      {state === "mixed" && <Minus className="size-3" />}
    </span>
  );
}

export function CollectionMultiSelector({
  collectionIds,
  collectionNames,
  selection,
  onSelectionChange,
}: CollectionMultiSelectorProps) {
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const optionRefs = useRef<Array<HTMLLIElement | null>>([]);
  const listboxId = useId();

  const nameOf = (id: string) => collectionNames?.[id] ?? id;
  const selectedIds = resolveSelectedCollectionIds(selection, collectionIds);
  const selectedSet = new Set(selectedIds);
  const allState = allCollectionsState(selection, collectionIds);
  const label = triggerLabel(selection, selectedIds, nameOf);
  // Option 0 is "Todas"; option i (i >= 1) is collectionIds[i - 1].
  const lastIndex = collectionIds.length;

  // Focus follows `activeIndex` while the panel is open (roving focus).
  useEffect(() => {
    if (!open) return;
    optionRefs.current[activeIndex]?.focus();
  }, [open, activeIndex]);

  // Click-outside-to-close — the `mousedown` shape of `ConversationListItemClient`.
  useEffect(() => {
    if (!open) return;

    function handleMouseDown(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }

    document.addEventListener("mousedown", handleMouseDown);
    return () => document.removeEventListener("mousedown", handleMouseDown);
  }, [open]);

  function openPanel() {
    setActiveIndex(0);
    setOpen(true);
  }

  function closeAndReturnFocus() {
    setOpen(false);
    triggerRef.current?.focus();
  }

  function toggleAt(index: number) {
    if (index === 0) {
      onSelectionChange(toggleAllCollections(selection, collectionIds));
    } else {
      onSelectionChange(toggleCollection(selection, collectionIds[index - 1], collectionIds));
    }
  }

  function handleTriggerKeyDown(e: KeyboardEvent<HTMLButtonElement>) {
    if (e.key === "ArrowDown" && !open) {
      e.preventDefault();
      openPanel();
    }
  }

  function handleListKeyDown(e: KeyboardEvent<HTMLUListElement>) {
    switch (e.key) {
      case "ArrowDown":
        e.preventDefault();
        setActiveIndex((i) => Math.min(i + 1, lastIndex));
        break;
      case "ArrowUp":
        e.preventDefault();
        setActiveIndex((i) => Math.max(i - 1, 0));
        break;
      case "Home":
        e.preventDefault();
        setActiveIndex(0);
        break;
      case "End":
        e.preventDefault();
        setActiveIndex(lastIndex);
        break;
      case " ":
        e.preventDefault();
        toggleAt(activeIndex);
        break;
      case "Escape":
        e.preventDefault();
        closeAndReturnFocus();
        break;
      case "Tab":
        // Not prevented: focus moves on naturally, the panel just closes behind it.
        setOpen(false);
        break;
    }
  }

  // Empty resolved set: the same informative copy as `CollectionSelector`, not a
  // trigger that opens onto a listbox with nothing but "Todas" in it.
  if (collectionIds.length === 0) {
    return <p className="text-sm text-muted-foreground italic">No hay colecciones asignadas</p>;
  }

  const optionClasses =
    "flex cursor-pointer items-center gap-2 px-3 py-2 text-sm text-popover-foreground hover:bg-accent hover:text-accent-foreground focus:outline-none focus-visible:bg-accent focus-visible:text-accent-foreground";

  return (
    <div ref={containerRef} className="relative">
      <button
        ref={triggerRef}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? listboxId : undefined}
        aria-label={`Seleccionar colecciones: ${label}`}
        onClick={() => (open ? setOpen(false) : openPanel())}
        onKeyDown={handleTriggerKeyDown}
        className="flex min-w-[220px] items-center justify-between gap-2 rounded-md border border-input bg-background px-3 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
      >
        <span className="truncate">{label}</span>
        <ChevronDown className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
      </button>

      {open && (
        <ul
          id={listboxId}
          role="listbox"
          aria-multiselectable="true"
          aria-label="Colecciones"
          onKeyDown={handleListKeyDown}
          className="absolute left-0 z-50 mt-1 max-h-72 min-w-[260px] overflow-y-auto rounded-md border border-border bg-popover py-1 text-popover-foreground shadow-md"
        >
          <li
            ref={(el) => {
              optionRefs.current[0] = el;
            }}
            role="option"
            aria-selected={allState === "true"}
            aria-checked={allState}
            tabIndex={activeIndex === 0 ? 0 : -1}
            onClick={() => {
              setActiveIndex(0);
              toggleAt(0);
            }}
            className={cn(optionClasses, "border-b border-border font-medium")}
          >
            <CheckMark state={allState} />
            {ALL_LABEL}
          </li>
          {collectionIds.map((id, i) => {
            const index = i + 1;
            const isSelected = selectedSet.has(id);
            return (
              <li
                key={id}
                ref={(el) => {
                  optionRefs.current[index] = el;
                }}
                role="option"
                aria-selected={isSelected}
                tabIndex={activeIndex === index ? 0 : -1}
                onClick={() => {
                  setActiveIndex(index);
                  toggleAt(index);
                }}
                className={optionClasses}
              >
                <CheckMark state={isSelected ? "true" : "false"} />
                {nameOf(id)}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
