/**
 * FailureReasonDisclosure.tsx — the «Fallido» chip of a failed `/sources` table
 * row, as the trigger of a popover that shows WHY the source failed and its
 * correlation id.
 *
 * Spec: sources-management §fila-fallida-de-la-tabla-expone-motivo-y-codigo
 * (resiliencia-throttling-embeddings). Before it, the table row never said why a
 * source failed — only the legacy `SourceRow` in `SourceList.tsx` did, and the
 * page no longer renders that one.
 *
 * WHY A SEPARATE COMPONENT. `SourceTableRow` documents itself as PURE (no hooks,
 * no store reads, no HTTP). The popover owns open/closed state, so it lives HERE
 * and the row only decides whether to mount it (`status === "failed"`). Every
 * non-failed row renders exactly as before, with no trigger at all.
 *
 * ONE COPY, TWO SURFACES. The reason text comes from `failureReasonFor`, the same
 * function the legacy row uses — the map is never duplicated.
 *
 * POSITIONING — FLOATING, through a portal (`components/ui/popover`). The Estado
 * cell is 150 px wide: an in-flow panel turned the ~45-word copy into a tall
 * narrow column and stretched the row, and an `absolute` panel would be clipped
 * by the two overflow boxes around the table (`SourcesTable`'s `overflow-hidden`
 * and `components/ui/table`'s `overflow-auto`). The portal escapes both; the
 * width is capped by Radix's available-width variable so it fits small
 * viewports, and `collisionPadding` keeps it off the screen edge.
 *
 * INTERACTION — owned by Radix, not hand-written: click and Enter/Space open it
 * (not hover), Escape and an outside pointer-down close it, focus returns to the
 * chip on close, and the chip carries `aria-expanded`/`aria-controls`. Radix
 * registers and removes its own document listeners; when filtering, sorting or
 * paginating unmounts a row with its popover open, the portal unmounts with it.
 * There is no async work here, so nothing can resolve after unmount.
 */

"use client";

import { badgeVariants } from "@/components/ui/badge";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { failureReasonFor, getStatusConfig } from "@/components/molecules/SourceList";
import { cn } from "@/lib/utils";
import type { SourceSummary } from "@/types/api";

export interface FailureReasonDisclosureProps {
  /** A source whose `status` is `failed`; only `id`, `name` and `failure_code` are read. */
  source: Pick<SourceSummary, "id" | "name" | "failure_code">;
}

export function FailureReasonDisclosure({ source }: FailureReasonDisclosureProps) {
  const statusConfig = getStatusConfig("failed");

  return (
    <div className="flex h-8 items-center justify-center">
      <Popover>
        <PopoverTrigger asChild>
          <button
            type="button"
            aria-label={`${statusConfig.label}: ver el motivo del fallo de ${source.name}`}
            data-testid="status-badge-failed"
            className={cn(
              badgeVariants({ variant: "outline" }),
              "cursor-pointer rounded-full border-transparent px-3 py-1.5 text-sm font-medium",
              "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              statusConfig.classes
            )}
          >
            {statusConfig.label}
          </button>
        </PopoverTrigger>
        <PopoverContent
          side="bottom"
          align="start"
          collisionPadding={16}
          data-testid="failure-reason-panel"
          className="w-80 max-w-[var(--radix-popover-content-available-width)] border-border p-3 text-left text-xs"
        >
          <p data-testid="failure-reason-panel-copy">{failureReasonFor(source.failure_code)}</p>
          <p className="mt-2">
            <span title={source.id} className="font-mono">
              Código: {source.id.slice(0, 8)}
            </span>
          </p>
        </PopoverContent>
      </Popover>
    </div>
  );
}
