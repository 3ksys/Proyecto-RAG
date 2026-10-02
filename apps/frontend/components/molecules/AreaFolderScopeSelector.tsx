/**
 * AreaFolderScopeSelector.tsx — the chat's "Área de consulta" control, multi-select and
 * two-level (consulta-multi-area-coleccion, design.md D12).
 *
 * Options, in order: `Todas` (General), then one option per granted area — the WHOLE
 * area — followed by one option per folder that area enables, labelled by sensitivity
 * (`Público interno`, `Restringido`, `Confidencial`, in that order). The areas come from
 * the caller (`claims.area_access`, the same order as the home cards); this component
 * MUST NOT ask for `GET /areas` (Admin-gated: a 403 for every Member) nor for
 * `GET /collections`: the folders are sensitivities, never collection names or ids (D7).
 *
 * The RULES — Todas exclusive both ways, whole area vs. its folders exclusive, the last
 * uncheck leaving an EMPTY selection that cannot be sent — live in
 * `lib/chat/querySelection.ts`; this component only renders them and reports the next
 * value. CONTROLLED and PURE: `value` in, `onChange` out, no store, no HTTP. The only
 * local state is open/focus.
 *
 * `readOnly` (an existing conversation, P5): the panel still opens, to show every
 * persisted entry with its area and folders, but every option is `aria-disabled` and
 * nothing toggles. Entries named in `unavailableAreaIds` (the detail's
 * `available: false`) are marked as unavailable — never shown as `Todas`.
 *
 * Accessibility — the same contract as `CollectionMultiSelector`: a button with
 * `aria-haspopup="listbox"`/`aria-expanded`/`aria-controls`; a `role="listbox"` WITH
 * `aria-multiselectable="true"`; `role="option"` + `aria-selected` per option; roving
 * focus; decorative check marks (`aria-hidden` spans, NOT `<input type="checkbox">`,
 * so `native-control-themed-background` has nothing to flag). Keyboard: arrows (clamped),
 * Home/End move; Enter/Space toggle the focused option and keep the panel open; Escape
 * closes and returns focus to the trigger; Tab or a click outside closes. Folder options
 * carry `Área · Carpeta` as their accessible name, the label format of P7, so a screen
 * reader never hears a bare "Restringido" without its area.
 *
 * Style: the user menu's (radius 16, elevation 3, 44px items, 14 Medium); the highlight
 * is a token state layer. Token classes only.
 *
 * Spec: chat-query §selector-area-de-consulta-multiseleccion,
 *       §selector-area-de-consulta-en-una-conversacion-existente,
 *       §el-chat-no-ofrece-ningun-control-de-coleccion
 */

"use client";

import { useEffect, useId, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { Check, ChevronDown } from "lucide-react";
import { useTranslations } from "next-intl";
import { cn } from "@/lib/utils";
import {
  SENSITIVITY_ORDER,
  labelScopeFromSelection,
  scopeEntryLabels,
  scopeLabel,
  selectAll,
  toggleFolder,
  toggleWholeArea,
  type QuerySelection,
  type Sensitivity,
} from "@/lib/chat/querySelection";
import { useScopeLabelCatalog } from "@/lib/chat/useScopeLabelCatalog";

export interface AreaFolderOption {
  areaId: string;
  areaName: string;
  /** The folders this area enables for the person (`area_access[].sensitivities`). */
  sensitivities: string[];
}

export interface AreaFolderScopeSelectorProps {
  areas: AreaFolderOption[];
  value: QuerySelection;
  onChange?: (next: QuerySelection) => void;
  disabled?: boolean;
  readOnly?: boolean;
  /** Read-only only: the areas whose entry is no longer available (`available: false`). */
  unavailableAreaIds?: readonly string[];
  /** "muted": an existing conversation — the value reads in Outline, not On Surface. */
  tone?: "default" | "muted";
}

type Option =
  | { kind: "all"; key: string; name: string; selected: boolean }
  | { kind: "area"; key: string; name: string; areaId: string; selected: boolean }
  | {
      kind: "folder";
      key: string;
      name: string;
      text: string;
      areaId: string;
      folder: Sensitivity;
      selected: boolean;
    }
  | { kind: "entry"; key: string; name: string; text: string; unavailable: boolean };

/** Decorative check box. The state a screen reader hears is on the option itself. */
function CheckMark({ checked }: { checked: boolean }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "flex size-4 shrink-0 items-center justify-center rounded-sm border",
        checked ? "border-primary bg-primary text-primary-foreground" : "border-input bg-background"
      )}
    >
      {checked && <Check className="size-3" />}
    </span>
  );
}

export function AreaFolderScopeSelector({
  areas,
  value,
  onChange,
  disabled = false,
  readOnly = false,
  unavailableAreaIds = [],
  tone = "default",
}: AreaFolderScopeSelectorProps) {
  const t = useTranslations("chat.scope");
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const optionRefs = useRef<Array<HTMLLIElement | null>>([]);
  const listboxId = useId();

  const labels = useScopeLabelCatalog();
  const nameById = new Map(areas.map((a) => [a.areaId, a.areaName]));
  const labelScope = labelScopeFromSelection(value, (id) => nameById.get(id) ?? null);
  const valueLabel = scopeLabel(labelScope, labels);
  const entries = value.kind === "selection" ? value.entries : [];
  const isEmptySelection = value.kind === "selection" && entries.length === 0;

  const options: Option[] = readOnly
    ? readOnlyOptions()
    : [
        { kind: "all", key: "all", name: labels.all, selected: value.kind === "general" },
        ...areas.flatMap((area): Option[] => {
          const entry = entries.find((e) => e.areaId === area.areaId);
          const folders = SENSITIVITY_ORDER.filter((s) => area.sensitivities.includes(s));
          return [
            {
              kind: "area",
              key: area.areaId,
              name: area.areaName,
              areaId: area.areaId,
              selected: entry?.sensitivities === "all",
            },
            ...folders.map(
              (folder): Option => ({
                kind: "folder",
                key: `${area.areaId}:${folder}`,
                name: `${area.areaName} · ${labels.folders[folder]}`,
                text: labels.folders[folder],
                areaId: area.areaId,
                folder,
                selected:
                  entry !== undefined &&
                  entry.sensitivities !== "all" &&
                  entry.sensitivities.includes(folder),
              })
            ),
          ];
        }),
      ];

  function readOnlyOptions(): Option[] {
    if (value.kind === "general") {
      return [{ kind: "all", key: "all", name: labels.all, selected: true }];
    }
    const texts = scopeEntryLabels(labelScope, labels);
    return entries.map((entry, i): Option => {
      const unavailable = unavailableAreaIds.includes(entry.areaId);
      return {
        kind: "entry",
        key: entry.areaId,
        text: texts[i],
        name: unavailable ? `${texts[i]} ${t("entryUnavailable")}` : texts[i],
        unavailable,
      };
    });
  }

  const lastIndex = options.length - 1;
  // A disabled control cannot stay open (a query started while the panel was showing).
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

  function openPanel() {
    if (disabled) return;
    setActiveIndex(0);
    setOpen(true);
  }

  function closeAndReturnFocus() {
    setOpen(false);
    triggerRef.current?.focus();
  }

  function toggleAt(index: number) {
    if (readOnly || !onChange) return;
    const option = options[index];
    switch (option.kind) {
      case "all":
        onChange(selectAll());
        break;
      case "area":
        onChange(toggleWholeArea(value, option.areaId));
        break;
      case "folder":
        onChange(toggleFolder(value, option.areaId, option.folder));
        break;
      case "entry":
        break;
    }
  }

  function handleTriggerKeyDown(e: KeyboardEvent<HTMLButtonElement>) {
    if (e.key === "ArrowDown" && !isOpen) {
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
      case "Enter":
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

  return (
    <div ref={rootRef} className="relative">
      <button
        ref={triggerRef}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        aria-controls={isOpen ? listboxId : undefined}
        disabled={disabled}
        onClick={() => (isOpen ? setOpen(false) : openPanel())}
        onKeyDown={handleTriggerKeyDown}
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

      {isEmptySelection && !readOnly && (
        <p className="mt-1 px-2 text-body-sm text-destructive">{t("emptySelection")}</p>
      )}

      {isOpen && (
        <ul
          id={listboxId}
          role="listbox"
          aria-multiselectable="true"
          aria-label={t("label")}
          onKeyDown={handleListKeyDown}
          className="absolute left-0 top-full z-50 mt-1 max-h-96 min-w-[260px] overflow-y-auto rounded-m3-lg bg-popover py-2 text-popover-foreground shadow-menu"
        >
          {options.map((option, index) => {
            const selected = option.kind === "entry" ? true : option.selected;
            return (
              <li
                key={option.key}
                ref={(el) => {
                  optionRefs.current[index] = el;
                }}
                role="option"
                aria-selected={selected}
                aria-disabled={readOnly ? true : undefined}
                aria-label={option.kind === "folder" || option.kind === "entry" ? option.name : undefined}
                tabIndex={activeIndex === index ? 0 : -1}
                onClick={() => {
                  setActiveIndex(index);
                  toggleAt(index);
                }}
                onMouseEnter={() => setActiveIndex(index)}
                className={cn(
                  "flex h-11 items-center gap-2 px-3 text-label-lg outline-none",
                  readOnly ? "cursor-default" : "cursor-pointer",
                  option.kind === "folder" && "pl-9",
                  option.kind === "all" && !readOnly && "border-b border-border",
                  selected && !readOnly
                    ? "bg-accent/16"
                    : "hover:bg-foreground/8 focus:bg-foreground/8"
                )}
              >
                {!readOnly && <CheckMark checked={selected} />}
                {option.kind === "folder" || option.kind === "entry" ? option.text : option.name}
                {option.kind === "entry" && option.unavailable && (
                  <span className="text-input">{t("entryUnavailable")}</span>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
