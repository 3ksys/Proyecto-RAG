/**
 * AppNavClient.tsx — Thin client adapter for AppNav.
 *
 * Calls usePathname (client hook) and passes activePath to the pure
 * AppNav molecule. This keeps AppNav free of hooks (purity boundary).
 *
 * Spec: T1-20 — AppShell organism (layout is the organism; AppNav stays pure)
 */

"use client";

import { usePathname } from "next/navigation";
import { AppNav, type NavItem } from "@/components/molecules/AppNav";

const NAV_ITEMS: NavItem[] = [
  { href: "/chat", label: "Chat" },
  { href: "/sources", label: "Fuentes" },
];

/**
 * AppNavClient — client adapter.
 * Injects activePath from usePathname into the pure AppNav molecule.
 */
export function AppNavClient() {
  const pathname = usePathname();
  return <AppNav items={NAV_ITEMS} activePath={pathname} />;
}
