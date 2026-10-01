/**
 * ChatScopeBar.tsx — the chat routes' top row: "Área de consulta" (rebrand-tekiio-ui, B7).
 *
 * PURE: both chat pages render it through `ChatPanel`'s `renderScopeControl`, which
 * hands them the panel's effective scope and query state; the page passes the values
 * and the handler in.
 *
 * hide-chat-collection-selector: this row used to carry a "Colección" control too (a
 * dropdown with more than one collection, a plain label with one). It was removed, not
 * moved: `collection_id` never leaves the client (`lib/api/useQueryKnowledge.ts`), and
 * `POST /query` retrieves from every folder of the chosen scope, so a collection
 * control next to "Área de consulta" read as a retrieval filter and was not one. Area +
 * multi-collection filtering is a separate, later design.
 *
 * Spec: chat-query §selector-area-de-consulta-single-select,
 *       §el-chat-no-ofrece-ningun-control-de-coleccion
 */

import { AreaScopeSelector, type AreaScopeOption } from "@/components/molecules/AreaScopeSelector";
import type { ChatScope } from "@/lib/chat/scopeSelection";

export interface ChatScopeBarProps {
  areas: AreaScopeOption[];
  scope: ChatScope;
  scopeTone: "default" | "muted";
  scopeDisabled: boolean;
  onScopeSelect: (scope: ChatScope) => void;
}

export function ChatScopeBar({
  areas,
  scope,
  scopeTone,
  scopeDisabled,
  onScopeSelect,
}: ChatScopeBarProps) {
  return (
    <div data-testid="chat-scope-bar" className="flex shrink-0 flex-wrap items-center gap-4">
      <AreaScopeSelector
        areas={areas}
        value={scope}
        onSelect={onScopeSelect}
        disabled={scopeDisabled}
        tone={scopeTone}
      />
    </div>
  );
}
