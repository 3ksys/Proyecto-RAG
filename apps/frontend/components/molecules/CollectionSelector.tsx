/**
 * CollectionSelector.tsx — Pure molecule component.
 *
 * Dropdown populated from collectionIds, which the page reads from `GET /collections` —
 * the set RESOLVED on the server, the same source the page already used for the NAMES.
 * Pure component: receives all data as props, emits events via onSelect.
 * MUST NOT read the store or make HTTP calls internally.
 *
 * AN AFFORDANCE, NOT A GATE (A5). With an empty list this molecule informs and does
 * nothing else: it MUST NOT disable the question's submit, and MUST NOT hide the
 * conversation. An empty set is a LEGAL configuration — a Member whose Level enables
 * no folder — and a General-mode question needs no collection. The clause that used
 * to demand the opposite was the normative source of the closed chat screen; the
 * page-wide rule now lives in
 * `las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`.
 *
 * Spec: selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat
 *   (RENAMED by adr-040-rename-restante from
 *   `selector-de-proyecto-se-pobla-del-conjunto-resuelto-y-no-gatea-el-chat`, itself
 *   RENAMED by Addendum 5 from `project-selector-populado-desde-claims`: PR2b retired
 *   `project_ids` from `MeResponse` and from `Claims`, so the old slug named a source
 *   that no longer exists.)
 * Props:
 *   collectionIds: string[]           — the resolved set from `GET /collections`
 *   activeCollectionId: string|null   — currently selected collection
 *   onSelect: (id: string) => void    — called when user selects a collection
 */

interface CollectionSelectorProps {
  collectionIds: string[];
  activeCollectionId: string | null;
  onSelect: (id: string) => void;
  /** Optional map of collection_id → display name */
  collectionNames?: Record<string, string>;
}

/**
 * CollectionSelector — pure molecule.
 * No store reads, no HTTP calls, no side effects.
 */
export function CollectionSelector({
  collectionIds,
  activeCollectionId,
  onSelect,
  collectionNames = {},
}: CollectionSelectorProps) {
  if (collectionIds.length === 0) {
    return (
      <p className="text-sm text-muted-foreground italic">
        No hay colecciones asignadas
      </p>
    );
  }

  // NO SELECTION MUST LOOK LIKE NO SELECTION. A native `<select>` whose `value` matches
  // no option displays its FIRST option, and picking the option already displayed fires
  // no `change` — so the user saw a collection that was not chosen and could not choose
  // it. "No selection" is a null id OR an id absent from the list (a persisted id the
  // screen filters out). Then an empty, `disabled` placeholder is the displayed option;
  // `disabled` stops the mouse, and the `onChange` guard stops the keyboard and an
  // altered DOM. With a selection, the options are exactly the collections.
  const hasSelection =
    activeCollectionId !== null && collectionIds.includes(activeCollectionId);

  return (
    <select
      className="h-10 rounded-sm border border-input bg-background px-3 text-label-lg text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
      value={hasSelection ? (activeCollectionId as string) : ""}
      onChange={(e) => {
        if (e.target.value !== "") onSelect(e.target.value);
      }}
      aria-label="Seleccionar colección"
    >
      {!hasSelection && (
        <option value="" disabled>
          Elegí una colección
        </option>
      )}
      {collectionIds.map((id) => (
        <option key={id} value={id}>
          {collectionNames[id] ?? id}
        </option>
      ))}
    </select>
  );
}
