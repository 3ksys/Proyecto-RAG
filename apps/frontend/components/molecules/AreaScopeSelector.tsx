/**
 * AreaScopeSelector.tsx — the chat's "Área de consulta" control (rebrand-tekiio-ui, B7).
 *
 * A single-select listbox: `Todas` first (scope General, no `area_id`), then one option
 * per granted area, in the order the caller passes — `claims.area_access`, the same order
 * as the home cards. CONTROLLED and PURE: it receives `areas`, `value` and `onSelect`,
 * reads no store and fetches nothing. In particular it MUST NOT ask for `GET /areas`:
 * that catalogue is Admin-gated (a 403 for every Member) and listing it would offer
 * areas the person cannot query (general-query-scope §la-autorizacion-de-scope-...).
 *
 * `Todas` ⇔ `scope_kind: "general"`, both ways (user decision, 2026-10-01). No option is
 * ever labelled `General`; the home card keeps that title on purpose.
 *
 * A `value` naming an area outside `areas` (a stale URL, or a persisted conversation
 * whose area was revoked) shows the neutral "Área no disponible" — never `Todas`, which
 * would claim a scope the query does not carry.
 *
 * Accessibility: button with `aria-haspopup="listbox"`/`aria-expanded`/`aria-controls`;
 * panel `role="listbox"` WITHOUT `aria-multiselectable`; options with `aria-selected`.
 * Keyboard: arrows, Home/End move; Enter/Space choose; Escape closes and returns focus to
 * the trigger; a click outside closes. Style: the user menu's (radius 16, elevation 3,
 * 44px items, 14 Medium); highlights are token state layers.
 *
 * Spec: chat-query §selector-area-de-consulta-single-select
 */

"use client";

import { useEffect, useId, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { useTranslations } from "next-intl";
import { cn } from "@/lib/utils";
import { GENERAL_SCOPE, type ChatScope } from "@/lib/chat/scopeSelection";

export interface AreaScopeOption {
  areaId: string;
  areaName: string;
}

export interface AreaScopeSelectorProps {
  areas: AreaScopeOption[];
  value: ChatScope;
  onSelect: (scope: ChatScope) => void;
  disabled?: boolean;
  /** "muted": an existing conversation — the value reads in Outline, not On Surface. */
  tone?: "default" | "muted";
}

interface Option {
  key: string;
  label: string;
  scope: ChatScope;
}

export function AreaScopeSelector({
  areas,
  value,
  onSelect,
  disabled = false,
  tone = "default",
}: AreaScopeSelectorProps) {
  const t = useTranslations("chat.scope");
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const optionRefs = useRef<(HTMLLIElement | null)[]>([]);
  const listboxId = useId();

  const options: Option[] = [
    { key: "general", label: t("all"), scope: GENERAL_SCOPE },
    ...areas.map(
      (area): Option => ({
        key: area.areaId,
        label: area.areaName,
        scope: { scopeKind: "area", areaId: area.areaId },
      })
    ),
  ];

  const selectedIndex = options.findIndex(
    (o) => o.scope.scopeKind === value.scopeKind && o.scope.areaId === value.areaId
  );
  const valueLabel = selectedIndex >= 0 ? options[selectedIndex].label : t("unavailable");

  // A disabled control cannot stay open (a query started while the menu was showing).
  const isOpen = open && !disabled;

  useEffect(() => {
    if (!isOpen) return;
    optionRefs.current[activeIndex]?.focus();
  }, [isOpen, activeIndex]);

  useEffect(() => {
    if (!isOpen) return;
    function onPointerDown(event: MouseEvent) {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [isOpen]);

  function openMenu() {
    if (disabled) return;
    setActiveIndex(selectedIndex >= 0 ? selectedIndex : 0);
    setOpen(true);
  }

  function close() {
    setOpen(false);
    triggerRef.current?.focus();
  }

  function choose(index: number) {
    close();
    onSelect(options[index].scope);
  }

  function onListKeyDown(event: React.KeyboardEvent) {
    const last = options.length - 1;
    switch (event.key) {
      case "ArrowDown":
        event.preventDefault();
        setActiveIndex((i) => (i >= last ? 0 : i + 1));
        break;
      case "ArrowUp":
        event.preventDefault();
        setActiveIndex((i) => (i <= 0 ? last : i - 1));
        break;
      case "Home":
        event.preventDefault();
        setActiveIndex(0);
        break;
      case "End":
        event.preventDefault();
        setActiveIndex(last);
        break;
      case "Enter":
      case " ":
        event.preventDefault();
        choose(activeIndex);
        break;
      case "Escape":
        event.preventDefault();
        close();
        break;
      case "Tab":
        setOpen(false);
        break;
    }
  }

  return (
    <div ref={rootRef} className="relative">
      <button
        ref={triggerRef}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        aria-controls={isOpen ? listboxId : undefined}
        disabled={disabled}
        onClick={() => (isOpen ? setOpen(false) : openMenu())}
        className="inline-flex items-center gap-1 rounded-lg px-2 py-1 hover:bg-foreground/8 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:hover:bg-transparent"
      >
        <span className="text-title-md text-input">{t("label")}</span>
        <span
          className={cn(
            "text-title-md font-semibold",
            tone === "muted" ? "text-input" : "text-foreground"
          )}
        >
          {valueLabel}
        </span>
        <ChevronDown className="h-6 w-6 text-foreground" aria-hidden="true" />
      </button>

      {isOpen && (
        <ul
          id={listboxId}
          role="listbox"
          aria-label={t("label")}
          onKeyDown={onListKeyDown}
          className="absolute left-0 top-full z-50 mt-1 min-w-[220px] overflow-hidden rounded-m3-lg bg-popover py-2 text-popover-foreground shadow-menu"
        >
          {options.map((option, index) => {
            const isSelected = index === selectedIndex;
            return (
              <li
                key={option.key}
                ref={(el) => {
                  optionRefs.current[index] = el;
                }}
                role="option"
                aria-selected={isSelected}
                tabIndex={-1}
                onClick={() => choose(index)}
                onMouseEnter={() => setActiveIndex(index)}
                className={cn(
                  "flex h-11 cursor-pointer items-center px-3 text-label-lg outline-none",
                  isSelected ? "bg-accent/16" : "hover:bg-foreground/8 focus:bg-foreground/8"
                )}
              >
                {option.label}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
