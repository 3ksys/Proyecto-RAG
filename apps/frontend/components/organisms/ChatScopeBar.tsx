/**
 * ChatScopeBar.tsx — the chat routes' top row: "Área de consulta" + "Colección"
 * (rebrand-tekiio-ui, B7).
 *
 * PURE: both chat pages render it through `ChatPanel`'s `renderScopeControl`, which
 * hands them the panel's effective scope and query state; the page passes the values
 * and the handlers in. The two controls are independent — each has its own handler and
 * neither reads the other's value (chat-query §selector-de-coleccion-...: "cambiar uno
 * MUST NOT cambiar el valor del otro").
 *
 * The collection half moved here VERBATIM in behaviour from the two pages' old header
 * row (shown only with more than one collection; a single one is a plain label), and
 * adopts the rebrand type scale.
 *
 * Spec: chat-query §selector-area-de-consulta-single-select,
 *       §selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat
 */

import { AreaScopeSelector, type AreaScopeOption } from "@/components/molecules/AreaScopeSelector";
import { CollectionSelector } from "@/components/molecules/CollectionSelector";
import type { ChatScope } from "@/lib/chat/scopeSelection";

export interface ChatScopeBarProps {
  areas: AreaScopeOption[];
  scope: ChatScope;
  scopeTone: "default" | "muted";
  scopeDisabled: boolean;
  onScopeSelect: (scope: ChatScope) => void;
  collectionIds: string[];
  activeCollectionId: string | null;
  collectionNames: Record<string, string>;
  onCollectionSelect: (id: string) => void;
}

export function ChatScopeBar({
  areas,
  scope,
  scopeTone,
  scopeDisabled,
  onScopeSelect,
  collectionIds,
  activeCollectionId,
  collectionNames,
  onCollectionSelect,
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

      {/* Collection selector — shown when multiple collections */}
      {collectionIds.length > 1 && (
        <section aria-label="Selección de colección" className="flex items-center gap-2">
          <label className="whitespace-nowrap text-title-md text-input">Colección:</label>
          <CollectionSelector
            collectionIds={collectionIds}
            activeCollectionId={activeCollectionId}
            onSelect={onCollectionSelect}
            collectionNames={collectionNames}
          />
        </section>
      )}

      {/* Single collection label */}
      {activeCollectionId && collectionIds.length === 1 && (
        <p className="text-title-md text-input">
          Colección:{" "}
          <span className="font-semibold text-foreground">
            {collectionNames[activeCollectionId] ?? activeCollectionId}
          </span>
        </p>
      )}
    </div>
  );
}
