/**
 * PersonalProjectRow.tsx — one project on the "Proyectos" screen, as a CARD.
 *
 * Figma `2392:16824`'s card (373×118) — REPLACES the previous `<li>` full-
 * width row with two always-visible icon buttons (Pin/PinOff, Trash2) with a
 * card: name + pin glyph beside it (ONLY when pinned) + a single kebab
 * (top-right) opening `PersonalProjectCardMenu` (Desfijar|Fijar · Renombrar ·
 * Eliminar) + `LastUpdatedLabel` below. E.9/E.11/E.12 — depends on E.14
 * (`RenamePersonalProjectModal`, wired by the caller via `onRequestRename`):
 * without "Renombrar" in the kebab, the design does not close.
 *
 * THE NAME IS A LINK TO `/projects/{id}` — see the git history of this file
 * for why (`el-par-que-uc-p3-necesita-viaja-en-la-respuesta`,
 * `app/(app)/projects/[projectId]`).
 *
 * `/projects/{id}` in the FRONT is a personal project. In the API that same
 * text no longer means anything (adr-040-rename-restante renamed the
 * collection route to `/collections/{id}`) — the two route spaces are
 * disjoint, a decision `app/(app)/projects/page.tsx` already took and
 * documented.
 *
 * THE KEBAB AND ITS MENU STAY OUTSIDE THE LINK, same reasoning as the two old
 * icon buttons: nesting them would make every menu action navigate as well as
 * act.
 *
 * MENU OPEN/CLOSE IS LOCAL, EPHEMERAL UI STATE — same split
 * `ConversationListItemClient.tsx` already uses for its own kebab: click-
 * outside and Escape-to-close, scoped to this card's own `containerRef` so N
 * independent cards can each open/close their own menu without interfering.
 *
 * ACCESSIBLE NAMES CARRY THE PROJECT NAME on the kebab trigger, for the same
 * reason the old row's icon buttons did: N cards on one screen each have a
 * "más opciones" control, and a name-less label is indistinguishable to a
 * screen-reader user AND to a test.
 *
 * Spec: personal-projects
 *   §fijar-proyecto-es-personal-y-observable
 *   §quitar-o-eliminar-no-destruye-conversaciones
 */

"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { MoreVertical, Pin } from "lucide-react";
import { LastUpdatedLabel } from "@/components/atoms/LastUpdatedLabel";
import { PersonalProjectCardMenu } from "@/components/molecules/PersonalProjectCardMenu";
import type { PersonalProject } from "@/types/api";

export interface PersonalProjectRowProps {
  project: PersonalProject;
  /** Called with the pin state the user asked for — `false` is a real value. */
  onTogglePin: (pinned: boolean) => void;
  onRequestDelete: () => void;
  onRequestRename: () => void;
  /** Disables the kebab while a write for THIS card is in flight. */
  isBusy?: boolean;
}

export function PersonalProjectRow({
  project,
  onTogglePin,
  onRequestDelete,
  onRequestRename,
  isBusy = false,
}: PersonalProjectRowProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  // Click-outside handler — verbatim shape from UserMenuClient.tsx /
  // ConversationListItemClient.tsx's own kebab menu.
  useEffect(() => {
    if (!menuOpen) return;

    function handleMouseDown(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    }

    document.addEventListener("mousedown", handleMouseDown);
    return () => document.removeEventListener("mousedown", handleMouseDown);
  }, [menuOpen]);

  // Escape-to-close — verbatim shape from the same precedent.
  useEffect(() => {
    if (!menuOpen) return;

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") setMenuOpen(false);
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [menuOpen]);

  return (
    <div
      ref={containerRef}
      // rebrand-tekiio-ui: Surface, 1px On Secondary border, radius 12, px20 py24 gap 16.
      className="relative flex flex-col gap-4 rounded-xl border border-accent-foreground bg-card px-5 py-6"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5">
          <Link
            href={`/projects/${project.id}`}
            data-testid="personal-project-name"
            className="min-w-0 truncate rounded-sm text-title-lg text-card-foreground hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {project.name}
          </Link>
          {project.pinned && (
            <Pin
              data-testid="personal-project-pin-glyph"
              className="h-5 w-5 shrink-0 text-muted-foreground"
              aria-hidden="true"
            />
          )}
        </div>

        <button
          type="button"
          onClick={() => setMenuOpen((prev) => !prev)}
          disabled={isBusy}
          aria-haspopup="menu"
          aria-expanded={menuOpen}
          aria-label={`Más opciones para "${project.name}"`}
          className="shrink-0 rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60"
        >
          <MoreVertical className="h-6 w-6" aria-hidden="true" />
        </button>

        {menuOpen && (
          <PersonalProjectCardMenu
            projectName={project.name}
            pinned={project.pinned}
            onTogglePin={(pinned) => {
              setMenuOpen(false);
              onTogglePin(pinned);
            }}
            onRename={() => {
              setMenuOpen(false);
              onRequestRename();
            }}
            onDelete={() => {
              setMenuOpen(false);
              onRequestDelete();
            }}
          />
        )}
      </div>

      <LastUpdatedLabel
        updatedAt={project.updated_at}
        className="text-body-lg text-input"
      />
    </div>
  );
}
