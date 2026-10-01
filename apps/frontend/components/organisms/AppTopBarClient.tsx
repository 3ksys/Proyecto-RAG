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
 * Off the conversation route, `leftSlot` stays `undefined` — `AppTopBar` already
 * renders nothing when it is falsy.
 *
 * hide-chat-collection-selector: the project-assistant route used to compose
 * `ProjectTitleClient` here ("Proyecto: {name}", B.8, "navbar tipo=solo proyecto"),
 * named from `activeCollectionId`. It was removed together with its component: it named
 * a collection that changes nothing on that screen (`ProjectAssistantPanel` is a mock),
 * and the only control that could change it was the chat "Colección" dropdown, removed
 * in the same change. `activeCollectionId` is still read below for `roleLabel`, which
 * ignores it by design (see `lib/auth/roleLabel.ts`).
 *
 * Spec requirement: navbar-replaces-legacy-header, navbar-conversation-title-renders-in-left-slot,
 *   la-barra-superior-del-asistente-de-proyecto-no-nombra-una-coleccion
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

export function AppTopBarClient() {
  const { claims } = useAuth();
  const activeCollectionId = useStore(collectionStore, (s) => s.activeCollectionId);
  const pathname = usePathname();

  const name = getDisplayName(claims?.name, claims?.email, claims?.sub);
  const label = deriveRoleLabel(claims, activeCollectionId);
  const isChatRoute = pathname.startsWith("/chat");

  const leftSlot: React.ReactNode = isChatRoute ? <ConversationTitleClient /> : undefined;

  return <AppTopBar name={name} roleLabel={label} leftSlot={leftSlot} />;
}
