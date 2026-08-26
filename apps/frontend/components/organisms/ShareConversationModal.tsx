/**
 * ShareConversationModal.tsx — Organism: the "Compartir" modal (ledger F.26/
 * F.27, frames 1873:18821/1873:18841, openspec/metrics/figma-migration-ledger.json
 * batch F — identity-authz-and-areas, design.md §7 S3b, task 5.9).
 *
 * TWO states of ONE modal, diffed — same idiom `EditUserModal.tsx` already
 * established for its own pristine/dirty pair, since neither Figma frame
 * alone shows the interaction contract; it is only visible across the pair:
 *
 *   - "select" (F.26): `RecipientPickerList` (F.31) + Cancelar/Siguiente.
 *     Siguiente is disabled until a recipient is chosen.
 *   - "confirm" (F.27): "¿Compartir con X?" + Atrás/Compartir.
 *
 * Shell: `FormModalShell` (same recipe as `NewUserModal`/`EditUserModal`/
 * `DeactivateUserModal`).
 *
 * D10 (design.md — sharing is a COPY/snapshot, not shared access): the
 * confirm step's copy explicitly says the recipient gets their OWN copy of
 * the turns that exist right now, and that new messages are not shared
 * automatically. This is a deliberate product decision, not a limitation to
 * paper over — wording that implied live/synced access would promise
 * something the backend deliberately does not do (`useShareConversation.ts`'s
 * own docstring).
 *
 * Real wiring, explicit states:
 *   - select: `recipients`/`isLoadingRecipients` come from the caller
 *     (`ShareConversationFlow.tsx`, backed by `useUsersDirectory`) — this
 *     component does not fetch.
 *   - confirm/submitting: `onShare`'s promise is in flight — Compartir AND
 *     Atrás are both disabled (same unmounted-component-write rationale as
 *     `NewUserModal`/`DeactivateUserModal`).
 *   - error: the promise rejected — inline `role="alert"`, stays on the
 *     confirm step. The CALLER is responsible for turning a 403 (R11 — the
 *     recipient lacks access to the collection) or any other HTTP status
 *     into tailored copy before it reaches here — this component stays
 *     unaware of `ApiError`/HTTP status (architectural boundary: components/
 *     MUST NOT import `lib/api/client.ts`).
 *
 * Resets to the "select" step (cleared selection, no error) every time the
 * modal transitions from closed to open — same re-arm-on-open rationale as
 * every sibling modal in this app.
 */

"use client";

import { useEffect, useState } from "react";
import { Check, ChevronLeft } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { RecipientPickerList } from "@/components/molecules/RecipientPickerList";
import type { UserDirectoryEntry } from "@/types/api";

export interface ShareConversationModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Rendered verbatim in the confirm step's copy. */
  conversationTitle: string;
  recipients: UserDirectoryEntry[];
  isLoadingRecipients?: boolean;
  /** Called with the selected recipient's `users.id` on "Compartir". */
  onShare: (recipientUserId: string) => Promise<void>;
}

type Step = "select" | "confirm";

export function ShareConversationModal({
  open,
  onOpenChange,
  conversationTitle,
  recipients,
  isLoadingRecipients = false,
  onShare,
}: ShareConversationModalProps) {
  const [step, setStep] = useState<Step>("select");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [status, setStatus] = useState<"idle" | "pending" | "error">("idle");
  const [error, setError] = useState<string | null>(null);

  // Re-arm to the select step every time the modal (re)opens — mirrors every
  // sibling modal's own reopen rationale (NewUserModal, EditUserModal, ...).
  useEffect(() => {
    if (open) {
      setStep("select");
      setSelectedId(null);
      setStatus("idle");
      setError(null);
    }
  }, [open]);

  const isPending = status === "pending";
  const selectedRecipient = recipients.find((r) => r.id === selectedId) ?? null;

  async function handleShare() {
    if (!selectedRecipient) return;
    setStatus("pending");
    setError(null);
    try {
      await onShare(selectedRecipient.id);
      setStatus("idle");
      onOpenChange(false);
    } catch (err) {
      setStatus("error");
      setError(err instanceof Error ? err.message : "No se pudo compartir la conversación.");
    }
  }

  return (
    <FormModalShell open={open} onOpenChange={onOpenChange} title="Compartir conversación">
      {step === "select" ? (
        <div className="flex flex-col gap-4">
          <RecipientPickerList
            recipients={recipients}
            selectedId={selectedId}
            onSelect={setSelectedId}
            isLoading={isLoadingRecipients}
          />

          <div className="flex justify-end gap-[10px] pt-[14px]">
            <button
              type="button"
              onClick={() => onOpenChange(false)}
              className="rounded-xl px-4 py-2 text-sm font-medium leading-5 text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring"
            >
              Cancelar
            </button>
            <button
              type="button"
              onClick={() => setStep("confirm")}
              disabled={!selectedId}
              className="flex items-center gap-2 rounded-xl bg-accent px-4 py-2 text-sm font-medium text-accent-foreground disabled:cursor-not-allowed disabled:opacity-60"
            >
              Siguiente
            </button>
          </div>
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          <p className="text-base font-medium leading-6 text-foreground">
            {`¿Compartir "${conversationTitle}" con ${selectedRecipient?.display_name ?? ""} (${
              selectedRecipient?.email ?? ""
            })?`}
          </p>
          <p className="text-xs text-muted-foreground">
            {selectedRecipient?.display_name} recibirá su propia copia de esta conversación
            tal como está ahora. Los mensajes que agregues después no se agregan a esa
            copia, y lo que esa persona escriba después no aparece en la tuya.
          </p>

          {status === "error" && (
            <p className="text-xs text-destructive" role="alert">
              {error}
            </p>
          )}

          <div className="flex justify-end gap-[10px] pt-[14px]">
            <button
              type="button"
              onClick={() => setStep("select")}
              disabled={isPending}
              className="flex items-center gap-1 rounded-xl px-4 py-2 text-sm font-medium leading-5 text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
              Atrás
            </button>
            <button
              type="button"
              onClick={handleShare}
              disabled={isPending}
              aria-busy={isPending}
              data-testid="share-conversation-modal-submit-btn"
              className="flex items-center gap-2 rounded-xl bg-success px-4 py-2 text-sm font-medium text-success-foreground hover:bg-success/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Check className="h-5 w-5" aria-hidden="true" />
              {isPending ? "Compartiendo..." : "Compartir"}
            </button>
          </div>
        </div>
      )}
    </FormModalShell>
  );
}
