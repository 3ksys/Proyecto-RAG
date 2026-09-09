/**
 * AppTopBarClient.tsx — Thin client adapter for AppTopBar.
 *
 * Reads `authStore.claims` (via `useAuth()`) and `collectionStore.activeCollectionId`,
 * derives `name` (`lib/auth/displayName.ts`) and `roleLabel` (`lib/auth/roleLabel.ts`
 * — the real role, never Figma's mock "Soporte técnico" copy), and passes both into
 * the pure `AppTopBar`. Mirrors `AppSidebarClient`'s role for `AppSidebar`.
 *
 * figma-conversation-chrome, slice a, unit 9 (navbar-conversation-title-renders-in-
 * left-slot): on a conversation route (`pathname.startsWith("/chat")`, mirroring
 * `AppSidebarClient`'s own `isChatRoute` gate for the identical prefix), composes
 * `ConversationTitleClient` into `AppTopBar.leftSlot`.
 *
 * B.8 (figma-migration-ledger.json, batch B "Asistente de Proyecto", frame
 * `1873:17376`, "navbar tipo=solo proyecto"): on the project-assistant route
 * (`pathname.startsWith("/project-assistant")`, same shape as the /chat gate
 * above), composes `ProjectTitleClient` instead — "Proyecto: {name}" with no
 * conversation title. Off both routes, `leftSlot` stays `undefined` —
 * `AppTopBar` already renders nothing when it is falsy.
 *
 * Spec requirement: navbar-replaces-legacy-header, navbar-conversation-title-renders-in-left-slot
 * Design: design.md Decision 3, Decision 4
 */

"use client";

import { useStore } from "zustand";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth/useAuth";
import { collectionStore } from "@/stores/collectionStore";
import { getDisplayName } from "@/lib/auth/displayName";
import { roleLabel as deriveRoleLabel } from "@/lib/auth/roleLabel";
import { AppTopBar } from "@/components/organisms/AppTopBar";
import { ConversationTitleClient } from "@/components/organisms/ConversationTitleClient";
import { ProjectTitleClient } from "@/components/organisms/ProjectTitleClient";

export function AppTopBarClient() {
  const { claims } = useAuth();
  const activeCollectionId = useStore(collectionStore, (s) => s.activeCollectionId);
  const pathname = usePathname();

  const name = getDisplayName(claims?.name, claims?.email, claims?.sub);
  const label = deriveRoleLabel(claims, activeCollectionId);
  const isChatRoute = pathname.startsWith("/chat");
  // B.8 (figma-migration-ledger.json, batch B): mirrors `isChatRoute`'s own shape
  // for the project-assistant route's "tipo=solo proyecto" navbar variant.
  const isProjectAssistantRoute = pathname.startsWith("/project-assistant");

  let leftSlot: React.ReactNode;
  if (isChatRoute) {
    leftSlot = <ConversationTitleClient />;
  } else if (isProjectAssistantRoute) {
    leftSlot = <ProjectTitleClient />;
  }

  return <AppTopBar name={name} roleLabel={label} leftSlot={leftSlot} />;
}
