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
 * A 403 means the share was refused — PR5: the recipient's Area and Nivel do
 * not match the sharer's exactly (`conversation-sharing-area-level`), or the
 * caller does not hold `compartir_conversaciones`. Mapped to tailored copy here,
 * not a generic failure; any other status/timeout gets a generic retry message.
 *
 * THE COPY CANNOT NAME WHICH OF THE TWO, and that is a backend decision rather
 * than a shortcut taken here: `rbac-authorization §forbidden-error-bien-definido`
 * makes every 403 body the generic `"Forbidden"`, so the exact cause is not on
 * the wire to read. The wording therefore states the RULE — same area and level
 * — which is true in both cases and actionable, instead of asserting a specific
 * cause the client cannot actually distinguish.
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
  conversationId: string;
  conversationTitle: string;
  /** Called on cancel, AND after a confirmed success — the caller applies
   *  this to its own dialog-open state. */
  onClose: () => void;
}

export function ShareConversationFlow({
  conversationId,
  conversationTitle,
  onClose,
}: ShareConversationFlowProps) {
  const { data: recipients, isLoading } = useUsersDirectory();
  // A3: the hook lost its `projectId` and this component MUST NOT reintroduce
  // one. For the titleholder whose authorized set is empty (§5.3) there is no
  // value to pass, and demanding one would put reaching their OWN conversation
  // behind a project they do not have.
  const shareMutation = useShareConversation();

  async function handleShare(recipientUserId: string) {
    try {
      await shareMutation.mutateAsync({ conversationId, recipientUserId });
    } catch (err) {
      const status = (err as { status?: number } | null)?.status;
      if (status === 403) {
        throw new Error(
          "Solo se puede compartir con personas de tu misma área y nivel."
        );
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
