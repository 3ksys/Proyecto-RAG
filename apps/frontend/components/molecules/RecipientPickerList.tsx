/**
 * RecipientPickerList.tsx — Pure presentation molecule.
 *
 * Figma migration ledger F.31 ("Recipient picker for the share modal",
 * frame 1873:18820, openspec/metrics/figma-migration-ledger.json batch F).
 * The ledger's own note, verified against the frame directly: four rows,
 * each a PERSON — name at 14/20 medium plus email at 12/16 regular. This is
 * the recipient picker `ShareConversationModal.tsx`'s "select" step (F.26)
 * needs — not an independent screen.
 *
 * Fed by `GET /users/directory` (`useUsersDirectory`, R10) — this molecule
 * itself does NOT fetch; the caller supplies `recipients`, `isLoading`, and
 * the selection state, same purity boundary every other molecule in this
 * app follows.
 *
 * `role="listbox"`/`role="option"`/`aria-selected` — a single-select list,
 * not a native `<select>`: the Figma row shows two lines of text per person
 * (name + email), which a native `<option>` cannot render.
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 */

import { Spinner } from "@/components/atoms/Spinner";
import { cn } from "@/lib/utils";
import type { UserDirectoryEntry } from "@/types/api";

export interface RecipientPickerListProps {
  recipients: UserDirectoryEntry[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  isLoading?: boolean;
}

export function RecipientPickerList({
  recipients,
  selectedId,
  onSelect,
  isLoading = false,
}: RecipientPickerListProps) {
  if (isLoading) {
    return (
      <div className="flex items-center gap-2 p-4">
        <Spinner label="Cargando destinatarios..." />
        <span className="text-xs text-muted-foreground">Cargando…</span>
      </div>
    );
  }

  if (recipients.length === 0) {
    return (
      <p className="p-4 text-center text-sm text-muted-foreground">
        No hay destinatarios disponibles.
      </p>
    );
  }

  return (
    <div
      role="listbox"
      aria-label="Seleccionar destinatario"
      className="flex max-h-64 flex-col gap-1 overflow-y-auto"
    >
      {recipients.map((recipient) => {
        const isSelected = recipient.id === selectedId;
        return (
          <button
            key={recipient.id}
            type="button"
            role="option"
            aria-selected={isSelected}
            onClick={() => onSelect(recipient.id)}
            className={cn(
              "flex flex-col items-start gap-0.5 rounded-md px-3 py-2 text-left hover:bg-accent hover:text-accent-foreground focus:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              isSelected && "bg-accent text-accent-foreground"
            )}
          >
            <span className="text-sm font-medium leading-5">{recipient.display_name}</span>
            <span
              className={cn(
                "text-xs font-normal leading-4",
                isSelected ? "text-accent-foreground" : "text-muted-foreground"
              )}
            >
              {recipient.email}
            </span>
          </button>
        );
      })}
    </div>
  );
}
