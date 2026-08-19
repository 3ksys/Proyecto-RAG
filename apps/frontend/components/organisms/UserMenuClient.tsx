/**
 * UserMenuClient.tsx — Logged-in user indicator + logout, client component.
 *
 * Reads useAuth(); if !isAuthed → returns null (nothing rendered).
 * Shows a circular avatar button with the two-character INITIALS of
 * (name ?? email ?? sub) (Fase 6 task 6.12 — `getInitial` -> `getInitials`, avatar
 * "MR" per Figma's render). Clicking toggles a dropdown (align-right) showing
 * display name, email, + logout.
 *
 * Design constraints:
 *  - Self-contained: useState + useRef + useEffect (no external dropdown lib)
 *  - No new dependencies (no shadcn add, no new radix pkg)
 *  - Styled with Tekiio tokens: avatar bg-accent on navy header; dropdown bg-popover
 *  - Accessible: button, aria-expanded, aria-haspopup="menu", role="menu", focus-visible
 *  - Escape-to-close, click-outside closes
 *
 * `getDisplayName` is imported from `lib/auth/displayName.ts` (Fase 6 task 6.12) so
 * this component and the shell topbar (`UserIdentityBlock`) never fork their own
 * copy of the same derivation (design.md Decision 3).
 *
 * Spec: T1-20 + user-menu task (feat/frontend-user-menu); frontend-app-shell
 * `navbar-replaces-legacy-header`
 */

"use client";

import { useState, useEffect, useRef } from "react";
import { useAuth } from "@/lib/auth/useAuth";
import { getDisplayName } from "@/lib/auth/displayName";

/**
 * Derive the two-character avatar initials from a display string.
 *
 * Two-or-more words (a name): first letter of the first two words (e.g.
 * "María Rodríguez" -> "MR"). A single "word" (an email local part, a sub, or a
 * one-word name): its first two characters (e.g. "zeus@tekiio.com" -> "ZE").
 */
function getInitials(displayName: string): string {
  const trimmed = displayName.trim();
  if (!trimmed) return "?";

  const words = trimmed.split(/\s+/).filter(Boolean);
  if (words.length >= 2) {
    return (words[0].charAt(0) + words[1].charAt(0)).toUpperCase();
  }
  return trimmed.slice(0, 2).toUpperCase();
}

export function UserMenuClient() {
  const { isAuthed, claims, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  // Click-outside handler
  useEffect(() => {
    if (!open) return;

    function handleMouseDown(e: MouseEvent) {
      if (
        containerRef.current &&
        !containerRef.current.contains(e.target as Node)
      ) {
        setOpen(false);
      }
    }

    document.addEventListener("mousedown", handleMouseDown);
    return () => document.removeEventListener("mousedown", handleMouseDown);
  }, [open]);

  // Escape-to-close
  useEffect(() => {
    if (!open) return;

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setOpen(false);
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [open]);

  if (!isAuthed || !claims) return null;

  const displayName = getDisplayName(claims.name, claims.email, claims.sub);
  const initials = getInitials(displayName);

  return (
    <div ref={containerRef} className="relative">
      {/* Avatar button */}
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label="Abrir menú de usuario"
        className={[
          // Circle: teal/accent background on the navy header
          "w-8 h-8 rounded-full flex items-center justify-center",
          "bg-accent text-accent-foreground",
          "font-semibold text-sm select-none cursor-pointer",
          // Focus ring
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2",
          "focus-visible:ring-accent focus-visible:ring-offset-nav",
        ].join(" ")}
      >
        {initials}
      </button>

      {/* Dropdown panel */}
      {open && (
        <div
          role="menu"
          aria-label="Menú de usuario"
          className={[
            // Position: right-aligned, below the avatar
            "absolute right-0 mt-2 z-50",
            "min-w-[200px]",
            // Tekiio tokens
            "bg-popover text-popover-foreground",
            "border border-border rounded-md shadow-md",
            "py-2",
          ].join(" ")}
        >
          {/* User info */}
          <div className="px-4 py-2 border-b border-border">
            <p className="text-sm font-semibold leading-tight truncate">
              {displayName}
            </p>
            {/* Show email as secondary line when it is present */}
            {claims.email && (
              <p className="text-xs text-muted-foreground truncate mt-0.5">
                {claims.email}
              </p>
            )}
          </div>

          {/* Logout */}
          <div className="px-2 pt-2">
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                void logout();
              }}
              className={[
                "w-full text-left text-sm px-2 py-1.5 rounded",
                "text-destructive hover:bg-destructive/10",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-destructive",
                "cursor-pointer",
              ].join(" ")}
            >
              Cerrar sesión
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
