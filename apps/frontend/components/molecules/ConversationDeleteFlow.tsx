/**
 * ConversationDeleteFlow.tsx — Client molecule: wires useDeleteConversation +
 * useRouter to DeleteConversationDialog (F.25).
 *
 * Mounted ONLY while the row's delete dialog is open (the caller conditionally
 * mounts it) — same reasoning as ConversationInlineRenameField.tsx: it keeps
 * useDeleteConversation's useQueryClient() call, and useRouter(), out of the
 * row's default render path, so a row that is never deleted never requires a
 * QueryClientProvider ancestor or a next/navigation mock covering useRouter
 * (AppSidebarClient.test.tsx's existing suite mocks only usePathname).
 *
 * Reads `.status`/`.timeout` off the mutation's error via a structural cast,
 * WITHOUT importing lib/api/client.ts — mirrors SourcesPanel.tsx's own comment
 * ("Read .status/.timeout without importing lib/api/client.ts's ApiError") and
 * the architectural boundary ApiError's own JSDoc states: components/ MUST NOT
 * import that module, including type-only imports (enforced repo-wide by
 * useQueryKnowledge.test.ts's test_no_component_imports_api_client_directly).
 *
 * Navigates away only when the deleted conversation WAS the active one
 * (`isActiveConversation`, mirroring the row's own `isSelected` — the caller
 * already resolves this from the route, no second derivation needed here).
 * Target is bare `/chat`, which resumes whatever is now the most recently
 * updated conversation (bare-chat-resumes-latest-conversation) — and degrades
 * gracefully to its own empty state if none are left, rather than forcing a
 * `?new=1` composer that would be more opinionated than necessary.
 *
 * Spec: F.25 conversation chevron/kebab menu — delete capability wiring.
 */

"use client";

import { useRouter } from "next/navigation";
import { useDeleteConversation } from "@/lib/api/useDeleteConversation";
import { DeleteConversationDialog } from "@/components/molecules/DeleteConversationDialog";

export interface ConversationDeleteFlowProps {
  conversationId: string;
  conversationTitle: string;
  /** Whether this row IS the conversation the current route has open. */
  isActiveConversation: boolean;
  /** Called on cancel, AND after a confirmed success (following any navigation
   *  decision) — the caller applies this to its own dialog-open state. */
  onClose: () => void;
}

export function ConversationDeleteFlow({
  conversationId,
  conversationTitle,
  isActiveConversation,
  onClose,
}: ConversationDeleteFlowProps) {
  const router = useRouter();
  // A3: the hook lost its `projectId` and this component MUST NOT reintroduce
  // one. For the titleholder whose authorized set is empty (§5.3) there is no
  // value to pass, and demanding one would put reaching their OWN conversation
  // behind a project they do not have.
  const deleteMutation = useDeleteConversation();

  const errorStatus = deleteMutation.isError
    ? (deleteMutation.error as { status?: number } | null)?.status ?? null
    : null;
  const isTimeout = (deleteMutation.error as { timeout?: boolean } | null)?.timeout === true;

  function handleConfirm() {
    deleteMutation.mutate(
      { conversationId },
      {
        onSuccess: () => {
          onClose();
          if (isActiveConversation) {
            router.push("/chat");
          }
        },
      }
    );
  }

  return (
    <DeleteConversationDialog
      open
      conversationTitle={conversationTitle}
      onConfirm={handleConfirm}
      onOpenChange={(nextOpen) => {
        if (!nextOpen) onClose();
      }}
      isPending={deleteMutation.isPending}
      hasError={deleteMutation.isError}
      errorStatus={errorStatus}
      isTimeout={isTimeout}
    />
  );
}
