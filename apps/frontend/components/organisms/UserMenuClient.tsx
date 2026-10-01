/**
 * UserMenuClient.tsx — Logged-in user indicator + logout, client component.
 *
 * Reads useAuth(); if !isAuthed → returns null (nothing rendered).
 * Shows a circular avatar button with the two-character INITIALS of
 * (name ?? email local part ?? sub) (Fase 6 task 6.12 — `getInitial` -> `getInitials`,
 * avatar "MR" per Figma's render). Clicking toggles a dropdown (align-right) showing
 * display name, email, the navigation entries the subject may use, and logout.
 *
 * EL ORDEN DE LAS CINCO ENTRADAS ES NORMATIVO
 * (`frontend-app-shell §el-orden-de-las-entradas-del-menu-de-usuario-es-normativo`):
 * `/areas`, `/users`, `/roles-permissions`, `/sources`, `/drive-sync-log`. Las dos
 * gateadas por el SUJETO ADMIN van AL FINAL, y el orden MUST sobrevivir a los
 * gates: un sujeto que no ve una entrada gateada ve las restantes en el mismo
 * orden relativo. Un Miembro de área no ve ninguna entrada de navegación, sólo
 * "Cerrar sesión" (admin-acceso-completo-y-shell). Mover un bloque de acá sin mover su `onClick` deja el dropdown
 * tapando la pantalla destino; eso lo guarda
 * `test_every_user_menu_entry_closes_the_menu_on_navigation`.
 *
 * Design constraints:
 *  - Self-contained: useState + useRef + useEffect (no external dropdown lib)
 *  - No new dependencies (no shadcn add, no new radix pkg)
 *  - Styled with Tekiio tokens: dropdown bg-popover
 *  - Accessible: button, aria-expanded, aria-haspopup="menu", role="menu", focus-visible
 *  - Escape-to-close, click-outside closes
 *
 * `getDisplayName` is imported from `lib/auth/displayName.ts` (Fase 6 task 6.12) so
 * this component and the shell topbar (`UserIdentityBlock`) never fork their own
 * copy of the same derivation (design.md Decision 3).
 *
 * Lote 10 (corrective batch — the Figma frame with the user menu OPEN revealed it is a
 * NAVIGATION surface, not just an identity card):
 *
 * D1 — the menu gains a "Gestión de fuentes" entry (`/sources`, leading `FileSearch`
 * icon). This RELOCATES the 4R finding-C2 guard that used to live on
 * `AppSidebarClient.tsx`'s unconditional `/sources` link — the Figma sidebar carries
 * ONLY the two modules, so that link moved here instead of being deleted outright. The
 * Figma frame also shows `Usuarios` and `Roles y permisos` in this same menu, but their
 * routes do not exist yet (they land with batches #4/#5) — DELIBERATELY NOT ADDED here;
 * a menu item pointing at a 404 is worse than an absent one.
 * D3 — role gating of this menu was explicitly NOT done in this batch (product
 * decision, temporary). CLOSED by admin-acceso-completo-y-shell: "Gestión de fuentes"
 * and "Sincronización de documentos" are shown ONLY to the Admin subject
 * (`isAdminSubject(claims)`), and a Área+Nivel member deliberately stops seeing them.
 * D4 — "Cerrar sesión" is neutral (`text-destructive` removed) with a trailing `LogOut`
 * icon — logging out is not a destructive action.
 * D5 — the avatar reuses the SAME M3 container pair the module-card icon chip already
 * uses (`bg-secondary`/`text-secondary-foreground`), replacing the previous
 * light-on-dark-text `bg-accent`/`text-accent-foreground` fill — two consistent
 * treatments instead of a third ad-hoc one, verified >=4.5:1 in `token-contrast.test.ts`.
 *
 * Lote 12 (correctivo, `review-reliability` F1) — the "Gestión de fuentes" link now
 * closes the menu on click (`onClick={() => setOpen(false)}`). Before this, the only
 * auto-close paths were click-outside and Escape; a same-route-group client-side
 * transition (`/sources` shares `(app)` with every other page) does NOT remount
 * `app/(app)/layout.tsx` -> `AppTopBarClient` -> `UserMenuClient`, so `open === true`
 * survived the navigation and the dropdown overlaid the destination page. Guarded by
 * `test_user_menu_closes_after_clicking_gestion_de_fuentes`.
 *
 * Spec: T1-20 + user-menu task (feat/frontend-user-menu); frontend-app-shell
 * `navbar-replaces-legacy-header`
 */

"use client";

import { useState, useEffect, useRef } from "react";
import Link from "next/link";
import { Users, FileSearch, LogOut, Building2, ShieldCheck, ScrollText } from "lucide-react";
import { useAuth } from "@/lib/auth/useAuth";
import { getDisplayName } from "@/lib/auth/displayName";
import { canDo, isAdminSubject } from "@/lib/auth/useCan";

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
          // Circle: Secondary Container pair (D5) — same treatment as the module-card
          // icon chip (`ModuleCard.tsx`), not a third ad-hoc fill.
          // 36px circle, 14 Semibold initials (rebrand-tekiio-ui).
          "w-9 h-9 rounded-full flex items-center justify-center",
          "bg-secondary text-secondary-foreground",
          "text-title-sm select-none cursor-pointer",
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

          <div className="px-2 pt-2">
            {/* Áreas / Roles y permisos — PR6-C (Bloque C). Their routes existed
                since `ff92cbd`/`9f899ae`; this closes the LAST navigation-surface
                debt `figma-conversation-chrome` deferred. Gated per
                `frontend-app-shell §user-menu-navigation-surface`: Áreas with ANY
                of the three permissions its screen actually needs, Roles y
                permisos with `configurar_roles_y_permisos`.

                The Áreas gate was `asignar_area_subarea_nivel` for one commit,
                because the orchestrator's brief named it while also saying the
                spec wins — a contradiction the executing agent reported rather
                than resolved. The spec's OR is the correct rule and this now
                matches it: `asignar_area_subarea_nivel` only authorizes READING
                the assignable catalog (`GET /areas`), so a subject holding just
                that would see this entry and then take a 403 on the area detail,
                which `get-detalle-de-area` gates with
                `crear_editar_eliminar_areas`. Today every Admin holds all six
                admin keys because the seed writes them all, so the two gates are
                indistinguishable in practice — the difference only appears once
                admins hold subsets, which is exactly when a wrong gate is
                hardest to trace back to here. */}
            {(canDo("crear_editar_eliminar_areas", claims) ||
              canDo("crear_editar_subareas", claims) ||
              canDo("vincular_carpetas_drive", claims)) && (
              <Link
                href="/areas"
                role="menuitem"
                onClick={() => setOpen(false)}
                className={[
                  "w-full flex items-center gap-2 text-left text-sm px-2 py-1.5 rounded",
                  "text-popover-foreground hover:bg-accent/10",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  "cursor-pointer",
                ].join(" ")}
              >
                <Building2
                  className="h-4 w-4"
                  aria-hidden="true"
                  data-testid="user-menu-areas-icon"
                />
                Áreas
              </Link>
            )}

            {/* Usuarios — PR6-C closes the debt this same comment used to declare
                pending: "MUST be gated before a real users endpoint lands". The
                endpoint landed in PR2b (`PATCH/POST /users`), gated with
                `crear_editar_desactivar_usuarios` — the same permission gates the
                menu entry now, closing the fail-open window the screen's mock-data
                era made harmless but that a real endpoint does not. */}
            {canDo("crear_editar_desactivar_usuarios", claims) && (
              <Link
                href="/users"
                role="menuitem"
                onClick={() => setOpen(false)}
                className={[
                  "w-full flex items-center gap-2 text-left text-sm px-2 py-1.5 rounded",
                  "text-popover-foreground hover:bg-accent/10",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  "cursor-pointer",
                ].join(" ")}
              >
                <Users
                  className="h-4 w-4"
                  aria-hidden="true"
                  data-testid="user-menu-users-icon"
                />
                Usuarios
              </Link>
            )}

            {canDo("configurar_roles_y_permisos", claims) && (
              <Link
                href="/roles-permissions"
                role="menuitem"
                onClick={() => setOpen(false)}
                className={[
                  "w-full flex items-center gap-2 text-left text-sm px-2 py-1.5 rounded",
                  "text-popover-foreground hover:bg-accent/10",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  "cursor-pointer",
                ].join(" ")}
              >
                <ShieldCheck
                  className="h-4 w-4"
                  aria-hidden="true"
                  data-testid="user-menu-roles-icon"
                />
                Roles y permisos
              </Link>
            )}

            {/* Gestión de fuentes — D1, relocated C2 guard (see file header), scoped
                to the ADMIN SUBJECT by admin-acceso-completo-y-shell. Gated by the
                SUBJECT SHAPE, the same criterion the server applies to the sources
                routes (`require_admin_subject()`), and NOT by a named permission: no
                admin key names this screen and one MUST NOT be invented. Hiding the
                entry is not authorizing: `/sources` carries `AdminSubjectGate` and the
                endpoints their own gate. */}
            {isAdminSubject(claims) && (
              <Link
                href="/sources"
                role="menuitem"
                onClick={() => setOpen(false)}
                className={[
                  "w-full flex items-center gap-2 text-left text-sm px-2 py-1.5 rounded",
                  "text-popover-foreground hover:bg-accent/10",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  "cursor-pointer",
                ].join(" ")}
              >
                <FileSearch
                  className="h-4 w-4"
                  aria-hidden="true"
                  data-testid="user-menu-sources-icon"
                />
                Gestión de fuentes
              </Link>
            )}

            {/* Sincronización de documentos — drive-sync-event-log, D7/D12.
                RENOMBRADA desde "Bitácora de sincronización" y movida AL FINAL por
                `frontend-app-shell §entrada-de-menu-a-la-bitacora-de-sincronizacion`.
                LA RUTA NO CAMBIA: sigue siendo `/drive-sync-log`, y tampoco cambian
                el directorio de la página ni ninguna clave de query.
                Gate por la FORMA DEL SUJETO (`isAdminSubject`), exactamente igual
                que "Gestión de fuentes", y SIN `canDo`: el endpoint de la bitácora
                y el de fuentes tienen el mismo alcance —ahora, el del sujeto
                Admin—, ninguna clave de administración nombra esta pantalla y
                MUST NOT inventarse una. Las dos entradas siguen yendo juntas
                (admin-acceso-completo-y-shell).
                El `onClick` que cierra el menú NO es opcional, por el mismo
                motivo que el de arriba: `(app)` es un grupo de rutas compartido,
                la transición no remonta este componente, y un `open === true`
                sobreviviente deja el dropdown tapando la pantalla destino.
                Guardado por `test_user_menu_closes_when_navigating_to_the_drive_sync_log`. */}
            {isAdminSubject(claims) && (
              <Link
                href="/drive-sync-log"
                role="menuitem"
                onClick={() => setOpen(false)}
                className={[
                  "w-full flex items-center gap-2 text-left text-sm px-2 py-1.5 rounded",
                  "text-popover-foreground hover:bg-accent/10",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  "cursor-pointer",
                ].join(" ")}
              >
                <ScrollText
                  className="h-4 w-4"
                  aria-hidden="true"
                  data-testid="user-menu-drive-sync-log-icon"
                />
                Sincronización de documentos
              </Link>
            )}
          </div>

          {/* Separator — D1: matches the Figma menu's divider above "Cerrar sesión" */}
          <div className="my-1 border-t border-border" />

          {/* Logout — D4: neutral colour (not destructive), trailing exit icon */}
          <div className="px-2 pb-2">
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                void logout();
              }}
              className={[
                "w-full flex items-center justify-between gap-2 text-left text-sm px-2 py-1.5 rounded",
                "text-popover-foreground hover:bg-accent/10",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                "cursor-pointer",
              ].join(" ")}
            >
              Cerrar sesión
              <LogOut
                className="h-4 w-4"
                aria-hidden="true"
                data-testid="user-menu-logout-icon"
              />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
