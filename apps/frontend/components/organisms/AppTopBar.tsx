/**
 * AppTopBar.tsx — Pure(-ish) `navbar` organism, `h-[54px]`.
 *
 * Replaces the legacy 56px navy header hardcoded in `app/(app)/layout.tsx` (design.md
 * Decision 3). Mounts `UserIdentityBlock` (pure, receives `name`/`roleLabel` as props)
 * plus the already-token-driven `UserMenuClient` reused UNCHANGED. Takes no hooks of
 * its own — `AppTopBarClient` derives `name`/`roleLabel` from the real stores and
 * passes them in, the same purity boundary `AppNav`/`AppNavClient` use. `UserMenuClient`
 * is a self-contained client component (reads its own `useAuth()`), so composing it
 * here does not require this file to declare `"use client"`.
 *
 * Spec requirement: navbar-replaces-legacy-header
 * Design: design.md Decision 3
 */

import { UserIdentityBlock } from "@/components/molecules/UserIdentityBlock";
import { UserMenuClient } from "@/components/organisms/UserMenuClient";
import { cn } from "@/lib/utils";

interface AppTopBarProps {
  name: string;
  roleLabel: string | null;
  className?: string;
}

export function AppTopBar({ name, roleLabel, className }: AppTopBarProps) {
  return (
    <header
      className={cn(
        "flex h-[54px] shrink-0 items-center justify-between border-b border-border bg-card px-6",
        className
      )}
    >
      <UserIdentityBlock name={name} roleLabel={roleLabel} />
      <UserMenuClient />
    </header>
  );
}
