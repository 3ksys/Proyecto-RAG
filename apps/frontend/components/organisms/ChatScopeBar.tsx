/**
 * ChatScopeBar.tsx — the chat routes' top row: "Área de consulta" (rebrand-tekiio-ui, B7;
 * multi-select since consulta-multi-area-coleccion, design.md D12).
 *
 * PURE: both chat pages render it through `ChatPanel`'s `renderScopeControl`, which
 * hands them the panel's scope state; the page passes the values and the handler in.
 * The control is `AreaFolderScopeSelector`: editable on a new query (the draft in
 * `chatQueryDraftStore`), read-only on an existing conversation (P5), where it lists the
 * persisted entries and marks the ones no longer available.
 *
 * READ-ONLY LABELS COME FROM THE ROW. A persisted entry keeps the `area_name` the server
 * sent with it, so an area revoked from `area_access` still reads by its name (with the
 * unavailable mark), never as "Área no disponible" and never as `Todas`.
 *
 * hide-chat-collection-selector: this row used to carry a "Colección" control too (a
 * dropdown with more than one collection, a plain label with one). It was removed, not
 * moved: `collection_id` never leaves the client (`lib/api/useQueryKnowledge.ts`), and
 * the folders of the selector are sensitivities, never collection names or ids (D7).
 *
 * Spec: chat-query §selector-area-de-consulta-multiseleccion,
 *       §selector-area-de-consulta-en-una-consulta-nueva,
 *       §selector-area-de-consulta-en-una-conversacion-existente,
 *       §el-chat-no-ofrece-ningun-control-de-coleccion
 */

import {
  AreaFolderScopeSelector,
  type AreaFolderOption,
} from "@/components/molecules/AreaFolderScopeSelector";
import type { QuerySelection } from "@/lib/chat/querySelection";

export interface ChatScopeBarProps {
  /** The granted areas (`claims.area_access`): the options of an editable selector. */
  areas: AreaFolderOption[];
  value: QuerySelection;
  readOnly: boolean;
  /** Read-only: the persisted entries' own names (see the header). */
  entryNames?: ReadonlyArray<{ areaId: string; areaName: string }>;
  unavailableAreaIds?: readonly string[];
  disabled: boolean;
  onChange?: (next: QuerySelection) => void;
}

export function ChatScopeBar({
  areas,
  value,
  readOnly,
  entryNames = [],
  unavailableAreaIds = [],
  disabled,
  onChange,
}: ChatScopeBarProps) {
  // The persisted names win over `area_access` for a read-only entry; the granted list
  // still names everything else (and is all an editable selector needs).
  const persisted = new Map(entryNames.map((e) => [e.areaId, e.areaName]));
  const options: AreaFolderOption[] = readOnly
    ? [
        ...entryNames.map((e) => ({ areaId: e.areaId, areaName: e.areaName, sensitivities: [] })),
        ...areas.filter((a) => !persisted.has(a.areaId)),
      ]
    : areas;

  return (
    <div data-testid="chat-scope-bar" className="flex shrink-0 flex-wrap items-center gap-4">
      <AreaFolderScopeSelector
        areas={options}
        value={value}
        onChange={readOnly ? undefined : onChange}
        readOnly={readOnly}
        unavailableAreaIds={unavailableAreaIds}
        disabled={disabled}
        tone={readOnly ? "muted" : "default"}
      />
    </div>
  );
}
