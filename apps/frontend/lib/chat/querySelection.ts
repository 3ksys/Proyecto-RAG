/**
 * querySelection.ts — the pure client model of a query's scope
 * (consulta-multi-area-coleccion, design.md D12).
 *
 * A scope is General — every area the person can read, dynamic — or an ORDERED
 * selection of area entries. An entry is either the WHOLE area (`"all"`, dynamic: it
 * follows the area's current grants, P2) or an explicit, static list of its folders
 * (P8). The folders are SENSITIVITIES (`publico_interno` | `restringido` |
 * `confidencial`, the DDL literals), never collection names or ids: the client has
 * no collection ids for an area (D7) and none ever travels (P1).
 *
 * THE RULES (chat-query §selector-area-de-consulta-multiseleccion)
 * ---------------------------------------------------------------------------
 * - `Todas` is exclusive both ways (P6): choosing it yields General with nothing
 *   else; marking any area or folder leaves General.
 * - The whole area and loose folders of THAT area exclude each other: an entry is
 *   never both. Marking a folder of a whole-area entry turns it into `{folder}`;
 *   marking the whole area over explicit folders replaces them in place.
 * - Unchecking the last entry leaves an EMPTY selection, which cannot be sent —
 *   it NEVER falls back to General on its own: a General nobody chose is wider
 *   than the scope the person meant.
 * - Marking every area by hand stays a selection (same principle as P6).
 * - Entry order is the order of marking: it is the persisted `position` and the
 *   "first" entry the label names (P7).
 *
 * Which areas and folders may be OFFERED is the selector's concern (only
 * `/me.area_access` and each area's own `sensitivities`); this module is total over
 * whatever it is given.
 *
 * Spec: chat-query §selector-area-de-consulta-multiseleccion,
 *       §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve,
 *       query-scope-selection §la-seleccion-viaja-como-pares-area-sensibilidad-y-nunca-como-colecciones
 */

import type { ChatScope } from "@/lib/chat/scopeSelection";
import type { ConversationScopeEntry, ScopeEntryIn, ScopeKind } from "@/types/api";

/** The folder sensitivities, in the order every list and label uses. */
export const SENSITIVITY_ORDER = ["publico_interno", "restringido", "confidencial"] as const;

/** A client alias over the DDL literals (D2) — the wire still types them `string[]`. */
export type Sensitivity = (typeof SENSITIVITY_ORDER)[number];

export interface SelectionEntry {
  areaId: string;
  /** `"all"`: the whole area. Otherwise a non-empty list in `SENSITIVITY_ORDER`. */
  sensitivities: "all" | Sensitivity[];
}

export type QuerySelection =
  | { kind: "general" }
  | { kind: "selection"; entries: SelectionEntry[] };

export const GENERAL_SELECTION: QuerySelection = { kind: "general" };

export function isSensitivity(value: string): value is Sensitivity {
  return (SENSITIVITY_ORDER as readonly string[]).includes(value);
}

function sortFolders(folders: Sensitivity[]): Sensitivity[] {
  return SENSITIVITY_ORDER.filter((s) => folders.includes(s));
}

function entriesOf(selection: QuerySelection): SelectionEntry[] {
  return selection.kind === "general" ? [] : selection.entries;
}

/** `Todas`: General, with every area and folder cleared. */
export function selectAll(): QuerySelection {
  return GENERAL_SELECTION;
}

/** Marks or unmarks the WHOLE area. Over explicit folders it replaces them in place. */
export function toggleWholeArea(selection: QuerySelection, areaId: string): QuerySelection {
  const entries = entriesOf(selection);
  const index = entries.findIndex((e) => e.areaId === areaId);
  if (index === -1) {
    return { kind: "selection", entries: [...entries, { areaId, sensitivities: "all" }] };
  }
  if (entries[index].sensitivities === "all") {
    return { kind: "selection", entries: entries.filter((_, i) => i !== index) };
  }
  return {
    kind: "selection",
    entries: entries.map((e, i) => (i === index ? { areaId, sensitivities: "all" } : e)),
  };
}

/**
 * Marks or unmarks one folder of an area. Over a whole-area entry it turns the entry
 * into that single folder; unmarking the last folder of an entry removes the entry.
 */
export function toggleFolder(
  selection: QuerySelection,
  areaId: string,
  folder: Sensitivity
): QuerySelection {
  const entries = entriesOf(selection);
  const index = entries.findIndex((e) => e.areaId === areaId);
  if (index === -1) {
    return { kind: "selection", entries: [...entries, { areaId, sensitivities: [folder] }] };
  }
  const current = entries[index].sensitivities;
  let nextFolders: Sensitivity[];
  if (current === "all") {
    nextFolders = [folder];
  } else if (current.includes(folder)) {
    nextFolders = current.filter((s) => s !== folder);
  } else {
    nextFolders = sortFolders([...current, folder]);
  }
  if (nextFolders.length === 0) {
    return { kind: "selection", entries: entries.filter((_, i) => i !== index) };
  }
  return {
    kind: "selection",
    entries: entries.map((e, i) => (i === index ? { areaId, sensitivities: nextFolders } : e)),
  };
}

/** General is always sendable; a selection only with at least one entry. */
export function isSelectionSendable(selection: QuerySelection): boolean {
  return selection.kind === "general" || selection.entries.length > 0;
}

/** The scope half of a NEW conversation's `POST /query` body (D2). */
export type WireScope =
  | { scope_kind: "general" }
  | { scope_kind: "selection"; entries: [ScopeEntryIn, ...ScopeEntryIn[]] };

/**
 * The wire form of a selection, or `null` for an empty one — which MUST NOT be sent.
 * General carries no `entries` key at all, even if the caller's object had one.
 */
export function toWire(selection: QuerySelection): WireScope | null {
  if (selection.kind === "general") return { scope_kind: "general" };
  const [first, ...rest] = selection.entries.map(
    (e): ScopeEntryIn => ({
      area_id: e.areaId,
      sensitivities: e.sensitivities === "all" ? null : [...e.sensitivities],
    })
  );
  if (first === undefined) return null;
  return { scope_kind: "selection", entries: [first, ...rest] };
}

/**
 * The URL entry of a new chat (`?scope=general` or `?scope=area&area_id=`, P9) as a
 * selection: a home card preselects its area as ONE whole-area entry.
 */
export function fromEntryScope(scope: ChatScope): QuerySelection {
  return scope.scopeKind === "area"
    ? { kind: "selection", entries: [{ areaId: scope.areaId, sensitivities: "all" }] }
    : GENERAL_SELECTION;
}

/**
 * A persisted scope — a listing row (`scope_kind` + `scope_entries`) or a detail
 * (`scope.kind` + `scope.entries`) — as a selection, in persisted order. A folder
 * literal this client does not know is dropped from the model (it can neither offer
 * nor label it); an entry left without folders reads as the whole area only if the
 * server said so (`null`).
 */
export function fromPersistedScope(
  kind: ScopeKind,
  entries: ReadonlyArray<{ area_id: string; sensitivities: string[] | null }>
): QuerySelection {
  if (kind === "general") return GENERAL_SELECTION;
  return {
    kind: "selection",
    entries: entries.map(
      (e): SelectionEntry => ({
        areaId: e.area_id,
        sensitivities:
          e.sensitivities === null ? "all" : sortFolders(e.sensitivities.filter(isSensitivity)),
      })
    ),
  };
}

// ---------------------------------------------------------------------------
// scopeLabel (P7) — the ONE rule the history row and the selector share
// ---------------------------------------------------------------------------

/** The catalogue strings the label needs; the caller resolves them from i18n. */
export interface ScopeLabelCatalog {
  /** General: `Todas`, never `General`. */
  all: string;
  /** An empty selection (nothing marked yet). */
  none: string;
  /** An entry whose area name the caller cannot resolve — never shown as `Todas`. */
  unavailable: string;
  folders: Record<Sensitivity, string>;
}

/** A scope with its area names already resolved (`null` = unknown to the caller). */
export type LabelScope =
  | { kind: "general" }
  | {
      kind: "selection";
      entries: Array<{ areaName: string | null; sensitivities: "all" | string[] }>;
    };

/** A listing row's own scope axis — names resolved server-side, zero requests. */
export function labelScopeFromRow(
  kind: ScopeKind,
  entries: ReadonlyArray<ConversationScopeEntry>
): LabelScope {
  if (kind === "general") return { kind: "general" };
  return {
    kind: "selection",
    entries: entries.map((e) => ({
      areaName: e.area_name,
      sensitivities: e.sensitivities ?? "all",
    })),
  };
}

/** A client selection, naming each area through the caller's lookup. */
export function labelScopeFromSelection(
  selection: QuerySelection,
  nameOf: (areaId: string) => string | null
): LabelScope {
  if (selection.kind === "general") return { kind: "general" };
  return {
    kind: "selection",
    entries: selection.entries.map((e) => ({
      areaName: nameOf(e.areaId),
      sensitivities: e.sensitivities,
    })),
  };
}

function entryLabel(
  entry: { areaName: string | null; sensitivities: "all" | string[] },
  labels: ScopeLabelCatalog
): string {
  const name = entry.areaName ?? labels.unavailable;
  if (entry.sensitivities === "all") return name;
  const known = SENSITIVITY_ORDER.filter((s) => (entry.sensitivities as string[]).includes(s));
  const unknown = entry.sensitivities.filter((s) => !isSensitivity(s));
  const folders = [...known.map((s) => labels.folders[s]), ...unknown];
  return `${name} · ${folders.join(", ")}`;
}

/** One label per entry, in order — the tooltip and the read-only detail. */
export function scopeEntryLabels(scope: LabelScope, labels: ScopeLabelCatalog): string[] {
  if (scope.kind === "general") return [labels.all];
  return scope.entries.map((e) => entryLabel(e, labels));
}

/**
 * General → `Todas`; one whole area → its name; one entry of explicit folders →
 * `Área · Carpeta[, Carpeta]`; two or more → the FIRST entry's area name + ` + {N-1}`.
 */
export function scopeLabel(scope: LabelScope, labels: ScopeLabelCatalog): string {
  if (scope.kind === "general") return labels.all;
  const [first] = scope.entries;
  if (first === undefined) return labels.none;
  if (scope.entries.length === 1) return entryLabel(first, labels);
  return `${first.areaName ?? labels.unavailable} + ${scope.entries.length - 1}`;
}
