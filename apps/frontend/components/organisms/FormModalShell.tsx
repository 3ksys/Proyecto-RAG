/**
 * FormModalShell.tsx — Organism: the shared modal chrome for every Figma "form modal"
 * in this app (Dialog + header + content wrapper), extracted FROM `CreateSourceModal.tsx`
 * (ledger C.3) so `NewUserModal.tsx` (D.3) and `EditUserModal.tsx` (D.4/D.5) reuse the
 * EXACT SAME surface/radius/elevation/header/content-padding recipe instead of each
 * forking its own copy of identical chrome — D.3's own ledger note confirms "Same shell
 * as C.3's 'Cargar nueva fuente' modal: surface, radius, elevation, header and actions
 * patterns are identical."
 *
 * `CreateSourceModal.tsx` itself is refactored to consume this shell (behavior-
 * preserving — same DOM/classes, verified against its own pre-existing, UNMODIFIED
 * test suite, `CreateSourceModal.test.tsx`).
 *
 * Recipe:
 *   - `DialogContent`: `max-w-lg gap-0 rounded-xl bg-card p-0 shadow-m3-1 sm:rounded-xl`,
 *     24×24 close icon (`closeIconClassName="h-6 w-6"`).
 *   - Header: `px-8 pt-6` (32/24px), title `text-2xl font-medium leading-8 text-card-foreground`.
 *   - Content wrapper: `flex flex-col gap-5 px-8 pb-6 pt-4` (20px gap, 32/24/16px padding)
 *     — holds everything below the header, INCLUDING the actions row. The actions row's
 *     own smaller `pt-[14px]` gap (vs. the general 20px between fields) is the CALLER's
 *     responsibility, exactly as it already was inside `CreateSourceForm`'s
 *     `renderActions` before this extraction — this shell does not own a separate
 *     `actions` slot, since callers' content shapes vary too much to force one.
 */

"use client";

import type { ReactNode } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

export interface FormModalShellProps {
  /** Controlled open state — the caller owns it. */
  open: boolean;
  /** Called with `false` on Cancelar/overlay/Escape/header X. */
  onOpenChange: (open: boolean) => void;
  /** Rendered as the `DialogTitle`, verbatim. */
  title: string;
  /** Everything below the header — fields, switches, and the actions row. */
  children: ReactNode;
}

export function FormModalShell({ open, onOpenChange, title, children }: FormModalShellProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        closeIconClassName="h-6 w-6"
        className="max-w-lg gap-0 rounded-xl bg-card p-0 shadow-m3-1 sm:rounded-xl"
      >
        <DialogHeader className="space-y-0 px-8 pt-6">
          <DialogTitle className="text-2xl font-medium leading-8 text-card-foreground">
            {title}
          </DialogTitle>
        </DialogHeader>

        <div className="flex flex-col gap-5 px-8 pb-6 pt-4">{children}</div>
      </DialogContent>
    </Dialog>
  );
}
