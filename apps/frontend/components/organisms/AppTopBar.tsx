/**
 * AppTopBar.tsx — Pure(-ish) `navbar` organism, `h-[54px]`.
 *
 * Replaces the legacy 56px navy header hardcoded in `app/(app)/layout.tsx` (design.md
 * Decision 3). Mounts `UserIdentityBlock` (pure, receives `name`/`roleLabel` as props)
 * plus the already-token-driven `UserMenuClient` reused UNCHANGED. Takes no hooks of
 * its own — `AppTopBarClient` derives `name`/`roleLabel` from the real stores and
 * passes them in, the same purity boundary `AppSidebar`/`AppSidebarClient` use (see
 * that still-open pair for a live example). `UserMenuClient`
 * is a self-contained client component (reads its own `useAuth()`), so composing it
 * here does not require this file to declare `"use client"`.
 *
 * Lote 9 (visual-fidelity correction against Figma `1868:2726`, no behaviour change):
 * `UserIdentityBlock` and `UserMenuClient` are grouped together at the topbar's right
 * edge (`justify-end gap-3`) — Figma renders the identity block immediately left of
 * the avatar, both right-aligned, not spread to opposite ends (`justify-between`, the
 * prior layout, which put the identity block on the far LEFT with nothing else there).
 *
 * figma-conversation-chrome, slice a, unit 8 (navbar-topbar-presentation): adds the
 * optional `leftSlot` prop (e.g. the conversation title, unit 9). It is wrapped with
 * `mr-auto` so it is pushed to the far left while the container KEEPS `justify-end` —
 * switching to `justify-between` would regress the Lote 9 correction above by pushing
 * `leftSlot` and the identity block to opposite ends again. `mr-auto` on the slot,
 * combined with `justify-end` on the container, is the mechanism that lets a left slot
 * exist while the identity block and avatar stay grouped at the right.
 *
 * Spec requirement: navbar-replaces-legacy-header, navbar-topbar-presentation
 * Design: design.md Decision 3
 */

import { UserIdentityBlock } from "@/components/molecules/UserIdentityBlock";
import { UserMenuClient } from "@/components/organisms/UserMenuClient";
import { cn } from "@/lib/utils";

interface AppTopBarProps {
  name: string;
  roleLabel: string | null;
  className?: string;
  /** Optional left-aligned content (e.g. the conversation title, unit 9). Rendered
   *  with `mr-auto` — see the file header for why that, not `justify-between`, is the
   *  mechanism that keeps the identity block grouped at the right. */
  leftSlot?: React.ReactNode;
}

export function AppTopBar({ name, roleLabel, className, leftSlot }: AppTopBarProps) {
  return (
    <header
      className={cn(
        // No surface of its own: in Figma the topbar is transparent over the page
        // background, not a distinct bar. The `bg-card` + `border-b` it used to carry
        // made it read as a separate band the design does not have. Height and inset
        // come from the frame geometry — see the header comment.
        "flex h-[54px] shrink-0 items-center justify-end gap-3",
        className
      )}
    >
      {leftSlot && <div className="mr-auto">{leftSlot}</div>}
      <UserIdentityBlock name={name} roleLabel={roleLabel} />
      <UserMenuClient />
    </header>
  );
}
