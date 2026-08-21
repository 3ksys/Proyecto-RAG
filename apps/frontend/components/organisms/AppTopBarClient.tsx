/**
 * AppTopBarClient.tsx — Thin client adapter for AppTopBar.
 *
 * Reads `authStore.claims` (via `useAuth()`) and `projectStore.activeProjectId`,
 * derives `name` (`lib/auth/displayName.ts`) and `roleLabel` (`lib/auth/roleLabel.ts`
 * — the real role, never Figma's mock "Soporte técnico" copy), and passes both into
 * the pure `AppTopBar`. Mirrors `AppSidebarClient`'s role for `AppSidebar`.
 *
 * figma-conversation-chrome, slice a, unit 9 (navbar-conversation-title-renders-in-
 * left-slot): on a conversation route (`pathname.startsWith("/chat")`, mirroring
 * `AppSidebarClient`'s own `isChatRoute` gate for the identical prefix), composes
 * `ConversationTitleClient` into `AppTopBar.leftSlot`. Off that route, `leftSlot` is
 * `undefined` — `AppTopBar` already renders nothing when it is falsy.
 *
 * Spec requirement: navbar-replaces-legacy-header, navbar-conversation-title-renders-in-left-slot
 * Design: design.md Decision 3, Decision 4
 */

"use client";

import { useStore } from "zustand";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth/useAuth";
import { projectStore } from "@/stores/projectStore";
import { getDisplayName } from "@/lib/auth/displayName";
import { roleLabel as deriveRoleLabel } from "@/lib/auth/roleLabel";
import { AppTopBar } from "@/components/organisms/AppTopBar";
import { ConversationTitleClient } from "@/components/organisms/ConversationTitleClient";

export function AppTopBarClient() {
  const { claims } = useAuth();
  const activeProjectId = useStore(projectStore, (s) => s.activeProjectId);
  const pathname = usePathname();

  const name = getDisplayName(claims?.name, claims?.email, claims?.sub);
  const label = deriveRoleLabel(claims, activeProjectId);
  const isChatRoute = pathname.startsWith("/chat");

  return (
    <AppTopBar
      name={name}
      roleLabel={label}
      leftSlot={isChatRoute ? <ConversationTitleClient /> : undefined}
    />
  );
}
