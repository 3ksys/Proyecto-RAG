/**
 * ShareConversationFlow.tsx — Client molecule: wires `useUsersDirectory` +
 * `useShareConversation` + `toastStore` to `ShareConversationModal`
 * (identity-authz-and-areas, design.md §7 S3b, F.26/F.27/F.28, task 5.9).
 *
 * Mounted ONLY while the row's share dialog is open — same reasoning as
 * `ConversationDeleteFlow.tsx`: it keeps both hooks' `useQueryClient()`/HTTP
 * calls out of the row's default render path, so a row that is never shared
 * never requires their mocks (mirrors `AppSidebarClient.test.tsx`'s existing
 * suite staying unmodified).
 *
 * Reads `.status` off the mutation's rejected error via a STRUCTURAL cast —
 * never imports `ApiError` — same idiom `ConversationDeleteFlow.tsx` already
 * uses and the same architectural boundary reason (components/ MUST NOT
 * import `lib/api/client.ts`, including type-only imports).
 *
 * A 403 means the recipient does not have the collection in their effective
 * grant set (R11) — mapped to tailored copy here, not a generic failure; any
 * other status/timeout gets a generic retry message.
 *
 * On success: shows the toast (F.28) naming the recipient — "Compartida con
 * X", never anything implying live/synced access (D10). Does NOT call
 * `onClose` itself here — `ShareConversationModal` already closes itself
 * (calls `onOpenChange(false)`) once its own `onShare` promise resolves;
 * calling `onClose` a second time from here double-invoked it (caught by
 * this file's own test).
 */

"use client";

import { useUsersDirectory } from "@/lib/api/useUsersDirectory";
import { useShareConversation } from "@/lib/api/useShareConversation";
import { toastStore } from "@/stores/toastStore";
import { ShareConversationModal } from "@/components/organisms/ShareConversationModal";

export interface ShareConversationFlowProps {
  projectId: string;
  conversationId: string;
  conversationTitle: string;
  /** Called on cancel, AND after a confirmed success — the caller applies
   *  this to its own dialog-open state. */
  onClose: () => void;
}

export function ShareConversationFlow({
  projectId,
  conversationId,
  conversationTitle,
  onClose,
}: ShareConversationFlowProps) {
  const { data: recipients, isLoading } = useUsersDirectory();
  const shareMutation = useShareConversation(projectId);

  async function handleShare(recipientUserId: string) {
    try {
      await shareMutation.mutateAsync({ conversationId, recipientUserId });
    } catch (err) {
      const status = (err as { status?: number } | null)?.status;
      if (status === 403) {
        throw new Error("El destinatario no tiene acceso a esta colección.");
      }
      throw new Error("No se pudo compartir la conversación. Intentá de nuevo.");
    }

    const recipient = (recipients ?? []).find((r) => r.id === recipientUserId);
    toastStore
      .getState()
      .show(
        recipient
          ? `Conversación compartida con ${recipient.display_name}.`
          : "Conversación compartida."
      );
  }

  return (
    <ShareConversationModal
      open
      onOpenChange={(nextOpen) => {
        if (!nextOpen) onClose();
      }}
      conversationTitle={conversationTitle}
      recipients={recipients ?? []}
      isLoadingRecipients={isLoading}
      onShare={handleShare}
    />
  );
}
