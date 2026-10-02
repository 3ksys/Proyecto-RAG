/**
 * ConversationListItemClient.tsx — Client molecule: the sidebar conversation
 * row's chevron/kebab menu wrapper (F.25/F.30, "Compartir" wired in
 * identity-authz-and-areas, task 5.9).
 *
 * `AppSidebar.tsx` now renders THIS component instead of `ConversationListItem`
 * directly, with the identical `id`/`title`/`isSelected` props — `AppSidebar`
 * itself needed no other change and stays hook-free (it is not adding a hook,
 * only delegating each row to a richer child, exactly as it already delegates
 * `AppNav` for module items). `ConversationListItem` itself is UNCHANGED (still
 * pure, still fully covered by its own existing test file) — this wrapper
 * renders it for the default row and overlays an absolutely-positioned kebab
 * trigger on its right edge, so the Link's full-width box and its selected/hover
 * treatment are never touched.
 *
 * Interaction model is REUSED, not reinvented: click-outside and Escape-to-close
 * are copied verbatim from `UserMenuClient.tsx`'s own dropdown (per F.25's
 * explicit instruction not to invent a second interaction model for the same
 * affordance), scoped to this row's own `containerRef` so N independent rows can
 * each open/close their own menu without interfering with one another.
 *
 * `ConversationInlineRenameField` and `ConversationDeleteFlow` are mounted ONLY
 * while `isEditing`/`isDeleteDialogOpen` are true — deliberately, not
 * incidentally: both call mutation hooks (`useQueryClient()` internally) and one
 * also calls `useRouter()`. Keeping them out of this component's OWN always-
 * mounted body means every row that is never renamed or deleted needs neither a
 * `QueryClientProvider` ancestor nor a `next/navigation` mock covering
 * `useRouter` — exactly what lets `AppSidebarClient.test.tsx`'s existing suite
 * (which mocks only `usePathname`, no `QueryClientProvider` anywhere) keep
 * rendering conversation rows completely unmodified.
 *
 * `optimisticTitle` mirrors `ConversationTitleClient.tsx`'s own override for the
 * identical reason: the row's `title` prop only catches up once the rename
 * mutation's invalidation-driven refetch resolves, which nothing here awaits.
 *
 * Spec: F.25 conversation chevron/kebab menu.
 */

"use client";

import { useEffect, useRef, useState } from "react";
import { MoreVertical } from "lucide-react";
import { ConversationListItem } from "@/components/molecules/ConversationListItem";
import { ConversationRowMenu } from "@/components/molecules/ConversationRowMenu";
import { ConversationInlineRenameField } from "@/components/molecules/ConversationInlineRenameField";
import { ConversationDeleteFlow } from "@/components/molecules/ConversationDeleteFlow";
import { ShareConversationFlow } from "@/components/molecules/ShareConversationFlow";
import { ConversationProjectPickerFlow } from "@/components/molecules/ConversationProjectPickerFlow";
import { ConversationRemoveFromProjectFlow } from "@/components/molecules/ConversationRemoveFromProjectFlow";
import { useCan } from "@/lib/auth/useCan";
import type { AccessState, ConversationScopeEntry, ScopeKind } from "@/types/api";

export interface ConversationListItemClientProps {
  /** Conversation id — used both as the route target and the selection key. */
  id: string;
  /** Rendered verbatim, including the backend's literal fallback string. */
  title: string;
  /** Whether this row's id matches the active route's conversation id. */
  isSelected: boolean;
  /**
   * The personal project grouping this conversation, straight from the row's
   * own `Conversation.project_id`. `null` means NOT GROUPED.
   *
   * REQUIRED, not optional, and deliberately NOT read from `collectionStore`.
   * Reaching for the ACTIVE project here would be the lying row: *"La UI MUST
   * NOT derivar el proyecto de una conversacion del 'proyecto activo' del
   * cliente"* — the same defect already rejected for the area label. The two are
   * not even the same kind of thing; one is a collection, the other a personal
   * grouper.
   *
   * A3 removed the OTHER reader of the active project in this file. The three
   * flows (rename/delete/share) used to be nested under `/projects/{collection}`
   * and were handed `activeProjectId ?? ""`; that `?? ""` was the tell — there
   * was no honest value for a caller with no active project, and an empty string
   * is not one. The routes lost the segment, so the fallback went with it.
   */
  projectId: string | null;
  /**
   * The row's own scope axis and access state, forwarded verbatim to
   * `ConversationListItem` (P7, Q3,
   * `chat-query §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve`).
   * Same non-derivation rule as `projectId` above: this wrapper stays pure and
   * only passes the row's own fields through. The blocked marker is the row's
   * presentation; the rename field still starts from the ORIGINAL `title`.
   */
  scopeKind: ScopeKind;
  scopeEntries: ConversationScopeEntry[];
  accessState: AccessState;
}

export function ConversationListItemClient({
  id,
  title,
  isSelected,
  projectId,
  scopeKind,
  scopeEntries,
  accessState,
}: ConversationListItemClientProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  const [isDeleteDialogOpen, setIsDeleteDialogOpen] = useState(false);
  const [isShareDialogOpen, setIsShareDialogOpen] = useState(false);
  // PR4/UC-P2. Mounted only while open, exactly like the three flows above:
  // `ConversationProjectPickerFlow` calls `useQueryClient()` and a list query,
  // so keeping it out of the default render path is what lets the sidebar test
  // files keep rendering rows without a provider.
  const [isProjectPickerOpen, setIsProjectPickerOpen] = useState(false);
  // PR3c/UC-P3. Same mount-only-while-open rule as the four flows above.
  const [isRemoveFromProjectOpen, setIsRemoveFromProjectOpen] = useState(false);
  const [optimisticTitle, setOptimisticTitle] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  // level-access-grants §gating-de-controles-por-permiso-en-dos-capas
  // (UC-R5): "Compartir" is gated by the named permission
  // `compartir_conversaciones`. Resolved HERE, not inside ConversationRowMenu,
  // which keeps its documented "no hooks" contract.
  const canShare = useCan("compartir_conversaciones");

  // Click-outside handler — verbatim shape from UserMenuClient.tsx.
  useEffect(() => {
    if (!menuOpen) return;

    function handleMouseDown(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    }

    document.addEventListener("mousedown", handleMouseDown);
    return () => document.removeEventListener("mousedown", handleMouseDown);
  }, [menuOpen]);

  // Escape-to-close — verbatim shape from UserMenuClient.tsx.
  useEffect(() => {
    if (!menuOpen) return;

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setMenuOpen(false);
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [menuOpen]);

  const displayTitle = optimisticTitle ?? title;

  function handleRenameDone(committedTitle?: string) {
    if (committedTitle !== undefined) {
      setOptimisticTitle(committedTitle);
    }
    setIsEditing(false);
  }

  return (
    <div ref={containerRef} className="relative">
      {isEditing ? (
        <ConversationInlineRenameField
          conversationId={id}
          initialTitle={displayTitle}
          onDone={handleRenameDone}
        />
      ) : (
        <>
          <ConversationListItem
            id={id}
            title={displayTitle}
            isSelected={isSelected}
            scopeKind={scopeKind}
            scopeEntries={scopeEntries}
            accessState={accessState}
          />
          <button
            type="button"
            onClick={() => setMenuOpen((prev) => !prev)}
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            aria-label={`Más opciones para "${displayTitle}"`}
            className={
              "absolute right-1 top-1/2 -translate-y-1/2 rounded p-1 " +
              "text-nav-foreground/70 hover:bg-accent/10 hover:text-foreground " +
              "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            }
          >
            <MoreVertical className="h-4 w-4" aria-hidden="true" />
          </button>
          {menuOpen && (
            <ConversationRowMenu
              title={displayTitle}
              projectId={projectId}
              onRemoveFromProject={() => {
                setMenuOpen(false);
                setIsRemoveFromProjectOpen(true);
              }}
              onRename={() => {
                setMenuOpen(false);
                setIsEditing(true);
              }}
              onAddToProject={() => {
                setMenuOpen(false);
                setIsProjectPickerOpen(true);
              }}
              onShare={() => {
                setMenuOpen(false);
                setIsShareDialogOpen(true);
              }}
              onDelete={() => {
                setMenuOpen(false);
                setIsDeleteDialogOpen(true);
              }}
              canShare={canShare}
            />
          )}
        </>
      )}
      {isDeleteDialogOpen && (
        <ConversationDeleteFlow
          conversationId={id}
          conversationTitle={displayTitle}
          isActiveConversation={isSelected}
          onClose={() => setIsDeleteDialogOpen(false)}
        />
      )}
      {isProjectPickerOpen && (
        <ConversationProjectPickerFlow
          conversationId={id}
          conversationTitle={displayTitle}
          onClose={() => setIsProjectPickerOpen(false)}
        />
      )}
      {/*
        `projectId !== null` is re-checked here and it is NOT redundant with the
        menu's own condition. The menu decides what to OFFER; this decides what
        to MOUNT, and the flow's `projectId` prop is non-nullable precisely so
        the "is it grouped?" question is answered before the flow exists rather
        than defended inside it. Without the narrowing this would not typecheck,
        which is the point.
      */}
      {isRemoveFromProjectOpen && projectId !== null && (
        <ConversationRemoveFromProjectFlow
          projectId={projectId}
          conversationId={id}
          conversationTitle={displayTitle}
          onClose={() => setIsRemoveFromProjectOpen(false)}
        />
      )}
      {isShareDialogOpen && (
        <ShareConversationFlow
          conversationId={id}
          conversationTitle={displayTitle}
          onClose={() => setIsShareDialogOpen(false)}
        />
      )}
    </div>
  );
}
