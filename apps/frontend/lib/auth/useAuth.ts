/**
 * useAuth.ts — Public React hook for authentication state.
 *
 * Exposes: claims, isAuthed, login, logout.
 * Components use this hook; they MUST NOT import oidc.ts or authStore directly
 * (architectural boundary: components/ are pure — AD-B6-1, design §0).
 */

"use client";

import { useStore } from "zustand";
import { authStore } from "@/stores/authStore";
import { login, logout } from "@/lib/auth/oidc";
import type { Claims } from "@/types/api";

export interface UseAuthReturn {
  claims: Claims | null;
  isAuthed: boolean;
  status: "anon" | "authenticating" | "resolving" | "authed";
  login: () => Promise<void>;
  logout: () => Promise<void>;
}

/**
 * useAuth — subscribes to authStore and exposes auth state + actions.
 *
 * Usage:
 *   const { claims, isAuthed, login, logout } = useAuth();
 */
export function useAuth(): UseAuthReturn {
  const claims = useStore(authStore, (s) => s.claims);
  const status = useStore(authStore, (s) => s.status);

  return {
    claims,
    isAuthed: status === "authed",
    status,
    login,
    logout,
  };
}
