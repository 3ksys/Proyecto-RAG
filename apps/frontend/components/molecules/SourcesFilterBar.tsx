/**
 * SourcesFilterBar.tsx — Pure presentation molecule.
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page",
 * openspec/metrics/figma-migration-ledger.json batch C). The left-hand
 * control group (global search + Proyecto) plus the "Nueva fuente" button,
 * mirroring the Figma row (node `1882:20425`, `justify-between`).
 *
 * CHANGED by `sources-table-column-normalization-and-sorting`, two moves that
 * both remove an inconsistency rather than add a feature:
 *
 *   1. The "Estado" dropdown MOVED OUT of this toolbar into the table's
 *      "Estado" column. Two controls filtering one field is two sources of
 *      truth for one piece of state — the exact shape behind the bugs this
 *      page already paid for. `SourcesFilterBar.test.tsx` now asserts its
 *      ABSENCE, so it cannot creep back silently.
 *   2. The search box became GLOBAL — it matches the name plus the format,
 *      type and status labels. Name-only would have made it an exact
 *      duplicate of the new "Documento" column filter, so the copy and the
 *      `aria-label` say "todas las columnas" instead of "por nombre".
 *
 * Spec requirement: un-solo-control-por-campo-filtrado
 *
 * CORRECTION to the original briefing, verified directly against the design
 * context dump (not re-guessed): there is NO standalone "Todos" filter chip.
 * The frame has exactly 2 dropdown "Text field" controls — "Proyecto"
 * (node 939:22932) and "Estado" (node 939:22948) — each independently
 * showing "Todos" as ITS OWN current value (i.e. "no filter" for that one
 * dimension), plus a THIRD control the briefing never mentioned: a search box
 * (node 939:22428, leading icon, a `Placeholder text container` at
 * `opacity-50` — placeholder text, not a floating label). The search box is
 * implemented here because it is real, visible design content, purely
 * client-side over data already fetched; the frame's "Estado" dropdown now
 * lives in the table column instead (see above).
 *
 * "Proyecto" dropdown: reuses `CollectionSelector` UNCHANGED (pure, already
 * tested, `CollectionSelector.test.tsx` is one of the 8 pinned files). Renders
 * it as a real, working PROJECT SWITCHER rather than a decorative disabled
 * field: `GET /collections/{collection_id}/sources` is per-collection by path, so
 * there is no cross-project list a "filter" could narrow — but switching
 * the active project is real, already-shipped capability (the OLD page's
 * own selector), and reusing it here is strictly more honest than a control
 * that looks like a filter but does nothing.
 *
 * "Nueva fuente" button: `bg-accent text-accent-foreground` — this repo
 * labels `--accent` as M3 "Secondary" and `--secondary` as M3 "Secondary
 * Container" (see app/globals.css's header); the Figma frame's button uses
 * the "Secondary"/"On Secondary" ROLE pair, which maps to `--accent`/
 * `--accent-foreground` here, NOT `--secondary` despite the token's name.
 *
 * `canCreateSource` GATES the "Nueva fuente" button (fix/e2e-mock-me-endpoint,
 * closed a real gap: this component rendered the button UNCONDITIONALLY, so a
 * subject the backend would refuse still saw the affordance). Since
 * admin-acceso-completo-y-shell the backend requires the ADMIN SUBJECT on
 * `POST /collections/{id}/sources` and on the upload (`require_admin_subject()`,
 * `api/routers/sources.py`). REQUIRED, no default: this stays a PURE
 * presentational molecule (no hooks here), so the decision is the caller's —
 * `sources/page.tsx`'s `SourcesPageContent` calls `useIsAdminSubject()` and
 * passes the result down, the same container/presentational split
 * `CreateSourceForm.tsx` follows for the same gate.
 *
 * PURE: no hooks, no store reads, no HTTP calls. `onCollectionSelect` /
 * `onSearchChange` / `onNewSourceClick` are all caller-supplied callbacks —
 * this component owns no state.
 */

import { Plus, Search } from "lucide-react";
import { CollectionSelector } from "@/components/molecules/CollectionSelector";

/**
 * The one place this copy is written. It is BOTH the placeholder and the
 * `aria-label`, so a screen-reader user and a sighted user are told the same
 * thing about what the box searches.
 */
const GLOBAL_SEARCH_LABEL = "Buscar en todas las columnas";

export interface SourcesFilterBarProps {
  /** The GLOBAL search term — matches name, format, type and status labels. */
  searchValue: string;
  onSearchChange: (value: string) => void;
  collectionIds: string[];
  activeCollectionId: string | null;
  collectionNames?: Record<string, string>;
  onCollectionSelect: (id: string) => void;
  onNewSourceClick: () => void;
  /**
   * Whether the subject is the Admin — the only one who uploads by hand
   * (admin-acceso-completo-y-shell) — gates the "Nueva fuente" button. No
   * default on purpose: the caller (a container, per this component's own PURE
   * contract below) must resolve it via `useIsAdminSubject` and pass it
   * explicitly.
   */
  canCreateSource: boolean;
}

export function SourcesFilterBar({
  searchValue,
  onSearchChange,
  collectionIds,
  activeCollectionId,
  collectionNames,
  onCollectionSelect,
  onNewSourceClick,
  canCreateSource,
}: SourcesFilterBarProps) {
  return (
    <div className="flex items-center justify-between gap-6">
      <div className="flex flex-wrap items-end gap-6">
        {/* GLOBAL search — matches every text column (name + format/type/status
            labels), so it is not a duplicate of the "Documento" column filter.
            Client-side over the already-fetched list. */}
        <div className="relative flex h-[50px] w-[280px] items-center">
          <Search
            className="pointer-events-none absolute left-3 size-5 text-muted-foreground"
            aria-hidden="true"
          />
          <input
            type="text"
            value={searchValue}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder={GLOBAL_SEARCH_LABEL}
            aria-label={GLOBAL_SEARCH_LABEL}
            className="h-full w-full rounded-md border border-input bg-background pl-10 pr-3 text-sm text-foreground focus:border-ring focus:outline-none focus:ring-1 focus:ring-ring"
          />
        </div>

        {/* Colección — real collection switcher, see module docstring. */}
        <div className="flex flex-col gap-1">
          <span className="text-xs text-muted-foreground">Colección</span>
          <CollectionSelector
            collectionIds={collectionIds}
            activeCollectionId={activeCollectionId}
            onSelect={onCollectionSelect}
            collectionNames={collectionNames}
          />
        </div>

        {/* NO "Estado" dropdown here — it lives in the table's own "Estado"
            column now. See the module docstring: one control per field. */}
      </div>

      {canCreateSource && (
        <button
          type="button"
          onClick={onNewSourceClick}
          className="flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-accent-foreground hover:bg-accent/90 focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <Plus className="size-5" aria-hidden="true" />
          Nueva fuente
        </button>
      )}
    </div>
  );
}
