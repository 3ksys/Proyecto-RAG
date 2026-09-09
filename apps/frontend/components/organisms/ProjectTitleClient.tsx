/**
 * ProjectTitleClient.tsx — Client organism: the navbar's project label.
 *
 * B.8 (figma-migration-ledger.json, batch B "Asistente de Proyecto", frame
 * `1873:17376`, "navbar tipo=solo proyecto"). Composed into `AppTopBar.leftSlot`
 * by `AppTopBarClient` on the project-assistant route
 * (`pathname.startsWith("/project-assistant")`, mirroring `AppTopBarClient`'s own
 * `isChatRoute` gate for `ConversationTitleClient`). CONSUMER: the `tus consultas`
 * screens for this module show "Proyecto: Ripio ⌄" with NO conversation title —
 * unlike `ConversationTitleClient` (`tipo=solo nombre`/`tipo=editar nombre`), which
 * this variant does not replace or extend; the two are siblings selected by route.
 *
 * Reuses the exact hooks `app/(app)/chat/page.tsx` already calls for its own
 * "Proyecto: {name}" label (`useActiveCollectionId`, `useCollections`) — relocating an
 * already-shipped capability into chrome, not adding a new one. Falls back to the
 * raw id if the name has not resolved yet (`useCollections` still loading, or the
 * active id is not in the list), mirroring `chat/page.tsx`'s own
 * `collectionNames[activeCollectionId] ?? activeCollectionId` fallback.
 *
 * ASSUMPTION FLAG (ok to revisit, cheap to change): the trailing chevron is
 * rendered as a DECORATIVE, non-interactive affordance (`aria-hidden`, no
 * `onClick`) — this sub-batch is chrome/navigation only, no mutations
 * (explicit user decision), so switching the active project from here is out of
 * scope. If Figma's "⌄" is later confirmed to be a real dropdown, swapping this
 * span for `CollectionSelector` is a small, local change isolated to this file.
 *
 * Spec: none yet — see this batch's apply-progress note on artifact availability.
 */

"use client";

import { ChevronDown } from "lucide-react";
import { useActiveCollectionId } from "@/stores/collectionStore";
import { useCollections } from "@/lib/api/useCollections";

export function ProjectTitleClient() {
  const activeCollectionId = useActiveCollectionId();
  const { data: projects } = useCollections();

  if (!activeCollectionId) return null;

  const name =
    projects?.find((project) => project.id === activeCollectionId)?.name ??
    activeCollectionId;

  return (
    <span className="flex items-center gap-1 text-sm text-muted-foreground">
      Proyecto: <span className="font-medium text-foreground">{name}</span>
      <ChevronDown className="h-4 w-4" aria-hidden="true" />
    </span>
  );
}
