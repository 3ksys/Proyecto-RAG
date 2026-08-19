/**
 * AppTopBarClient.tsx — Thin client adapter for AppTopBar.
 *
 * Reads `authStore.claims` (via `useAuth()`) and `projectStore.activeProjectId`,
 * derives `name` (`lib/auth/displayName.ts`) and `roleLabel` (`lib/auth/roleLabel.ts`
 * — the real role, never Figma's mock "Soporte técnico" copy), and passes both into
 * the pure `AppTopBar`. Mirrors `AppSidebarClient`'s role for `AppSidebar`.
 *
 * Spec requirement: navbar-replaces-legacy-header
 * Design: design.md Decision 3, Decision 4
 */

"use client";

import { useStore } from "zustand";
import { useAuth } from "@/lib/auth/useAuth";
import { projectStore } from "@/stores/projectStore";
import { getDisplayName } from "@/lib/auth/displayName";
import { roleLabel as deriveRoleLabel } from "@/lib/auth/roleLabel";
import { AppTopBar } from "@/components/organisms/AppTopBar";

export function AppTopBarClient() {
  const { claims } = useAuth();
  const activeProjectId = useStore(projectStore, (s) => s.activeProjectId);

  const name = getDisplayName(claims?.name, claims?.email, claims?.sub);
  const label = deriveRoleLabel(claims, activeProjectId);

  return <AppTopBar name={name} roleLabel={label} />;
}
