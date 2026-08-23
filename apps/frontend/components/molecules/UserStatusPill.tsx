/**
 * UserStatusPill.tsx — Pure presentation molecule.
 *
 * Figma migration ledger D.2 ("status usuario backoffice", frame 943:23536,
 * openspec/metrics/figma-migration-ledger.json batch D). One component, three
 * variants — verified directly against the design context dump, not assumed:
 * the frame's own code-generated output extracts a single frozen
 * `StatusUsuarioBackoffice` sub-component (its ONLY variant prop, `property1`,
 * always defaults to `"on"` — the generator froze it at the "Activo" state)
 * reused identically at 4 of the "usuarios - page" table's 7 rows; the other 3
 * rows inline a visually distinct "status usuario backoffice" node instead —
 * 2 read "Inactivo", 1 reads "Pendiente". That gives exactly the three
 * variants below, in the exact 4/2/1 proportion `lib/users/mockUsers.ts`
 * reproduces.
 *
 * Token mapping — by M3 ROLE NAME, never by the token's own name or by hex
 * (the Figma file renders light mode; this repo is dark-only, so the same
 * role carries a different hex — see `app/globals.css`'s header):
 *
 *   - Activo    -> M3 Success / On-Success       -> `bg-success text-success-foreground`
 *                  (already a live SOLID-chip consumer: `CreateSourceModal.tsx`'s
 *                  submit button uses this exact pair, not the softer
 *                  `bg-success/10 text-success` `SourceList.tsx` uses elsewhere —
 *                  the Figma "Input chip" here is unambiguously solid-fill, so
 *                  this pill follows the solid precedent.)
 *   - Pendiente -> M3 Secondary / On-Secondary    -> `bg-accent text-accent-foreground`
 *                  NOT `bg-secondary` despite the token's name: this repo labels
 *                  `--accent` as M3 "Secondary" and `--secondary` as M3
 *                  "Secondary Container" (`app/globals.css`'s header;
 *                  `SourcesFilterBar.tsx`'s "Nueva fuente" button documents the
 *                  identical mapping for its own Secondary-role button).
 *   - Inactivo  -> DEVIATES from the frame's literal text role. The frame pairs
 *                  Surface Variant (bg, -> `--muted`) with Outline (text,
 *                  -> `--input`) — but `--input` is documented in
 *                  `app/globals.css` as a NON-TEXT role ("form controls, >=3:1"),
 *                  and computing its real WCAG contrast against `--muted`
 *                  (the same formula `token-contrast.test.ts` uses) gives
 *                  ~2.96:1 — below even that lenient 3:1 floor, let alone the
 *                  4.5:1 text needs. This repo already has the correct role for
 *                  TEXT on a Surface-Variant background — On Surface Variant,
 *                  `--muted-foreground` — and already ships it for an analogous
 *                  "neutral status" chip (`SourceList.tsx`'s `getStatusConfig`,
 *                  "queued"/"pending_transcription" -> `bg-muted
 *                  text-muted-foreground`). Reused here rather than shipping
 *                  the frame's literal, measurably-failing pair.
 *
 * Composition follows the SAME solid-chip recipe `SourceTableRow.tsx` already
 * established (`Badge` primitive, `variant="outline"` so the primitive
 * contributes no color of its own, plus the exact
 * `rounded-full border-transparent px-3 py-1.5 text-sm font-medium` utility
 * string) — that recipe already matches the Figma "Input chip" shape
 * (h-8/rounded-full via px-3/py-1.5 padding, text-sm/14px, font-medium)
 * without inventing a second one.
 *
 * `getUserStatusConfig` is exported (same additive idiom as `SourceList.tsx`'s
 * `getStatusConfig`) so any future row/summary component can reuse this exact
 * mapping instead of re-declaring it. Introduces NO new CSS token: every
 * `bg-*`/`text-*` pair above already has a live consumer elsewhere in this
 * repo.
 */

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { UserStatus } from "@/types/users";

interface UserStatusPillConfig {
  label: string;
  classes: string;
}

/**
 * Pure, total variant-selection function — the exact place a swapped
 * case/return would silently show the wrong status (mutation-test target).
 */
export function getUserStatusConfig(status: UserStatus): UserStatusPillConfig {
  switch (status) {
    case "active":
      return { label: "Activo", classes: "bg-success text-success-foreground" };
    case "inactive":
      return { label: "Inactivo", classes: "bg-muted text-muted-foreground" };
    case "pending":
      return { label: "Pendiente", classes: "bg-accent text-accent-foreground" };
  }
}

export interface UserStatusPillProps {
  status: UserStatus;
}

/**
 * UserStatusPill — pure molecule. Renders the solid status chip for one of
 * the three verified variants. No hooks, no store reads, no HTTP calls.
 */
export function UserStatusPill({ status }: UserStatusPillProps) {
  const config = getUserStatusConfig(status);

  return (
    <Badge
      variant="outline"
      data-testid={`user-status-pill-${status}`}
      className={cn(
        "rounded-full border-transparent px-3 py-1.5 text-sm font-medium",
        config.classes
      )}
    >
      {config.label}
    </Badge>
  );
}
