/**
 * ProjectAssistantLoadingState.tsx — Pure molecule component.
 *
 * figma-migration-ledger.json, batch B ("Asistente de Proyecto"), item B.2 ("tus
 * consultas - loading", frame `916:22428`/`916:22452`), sub-batch B-ii-a. Renders the
 * submitted question, right-aligned, plus a centered "Procesando..." indicator below
 * it.
 *
 * DECLARED DEVIATION FROM THE FRAME, on COLOUR only. Split by who governs what: the
 * token PAIR is governed by a requirement, the GEOMETRY by the frame.
 *
 * Colour follows the app, not the frame. `user-question-bubble-uses-accent-token-pair`
 * (`chat-query` spec) mandates `bg-accent`/`text-accent-foreground` for the user question
 * bubble, resolved by hex against figma-context.md to #9fcbf2/#09293b. THIS frame
 * specifies Secondary Container #c7e1f1 instead: a different hex for the same UI element
 * doing the same job in a second module. Two question bubbles that change colour as the
 * user moves between modules is worse than departing from one frame, so this uses the
 * app's pair. That requirement is scoped to `ChatPanel`, so this is a deliberate
 * alignment, not a compliance obligation.
 *
 * Reinforcing the "Figma accident" reading: #c7e1f1 is the very hex this repo landed as
 * `--on-secondary-container`. Figma calls it a BACKGROUND role ("Secondary Container")
 * while the repo landed it as a FOREGROUND one ("On ..."), a collision documented in
 * `no-light-mode-tokens.test.ts`'s header. A hex whose role the two systems disagree
 * about is a poor thing to pin a surface on.
 *
 * Geometry follows the frame: padding 20px/10px and radius `corner/extra-large`/28px,
 * which differ from ChatPanel's px-4/py-2 and rounded-2xl/16px. The requirement governs
 * the token pair and says nothing about geometry, so the frame stays authoritative there.
 *
 * REVERSIBLE, and a designer may overrule it: if the per-module colour difference is
 * intentional, restore `bg-secondary`/`text-foreground` and the deviation disappears.
 *
 * Token mapping (resolved from `app/globals.css`'s M3 role comments, by ROLE NAME —
 * see `ProjectAssistantEmptyState.tsx`'s header for why hex-matching is unsafe here):
 *   - "Secondary Container" (bubble fill)      -> --secondary       (bg-secondary)
 *   - "On Surface" (bubble text)                -> --foreground      (text-foreground)
 *   - "On Primary Container" (Procesando text)  -> NOT landed in `app/globals.css` —
 *     no `--primary-container`/`--on-primary-container` var exists yet. Nearest
 *     existing role kept: `--primary` ("Primary", same teal family as the captured
 *     #198d99, and legible against the app's near-black `--background`; the ALSO
 *     teal-family `--primary-foreground`, "On Primary", is #11646c — too dark to read
 *     on this background, since it is designed to sit ON a light `--primary` fill,
 *     not on the app's own background). Flagged as a best-fit placeholder, not a
 *     captured value — revisit if a real "On Primary Container" token ever lands.
 *
 * The spinner reuses `components/atoms/Spinner.tsx`, resized to the frame's 27x27 (no
 * existing Tailwind step lands on 27 — Figma component padding does not always sit on
 * the 4px grid) via `className`; it is not given its own color class, so it inherits
 * `text-primary` from this row and its `border-current` ring matches the adjacent
 * label instead of introducing a second, undocumented color choice.
 *
 * Letter-spacing (Figma: bubble +0.5px, Procesando +0.5px) is deliberately NOT
 * modelled — see `ProjectAssistantEmptyState.tsx`'s header note for the repo-wide
 * precedent (`tailwind.config.ts`'s fontSize comment).
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 *
 * Spec: none yet (ledger-tracked batch, no formal sdd-spec artifact — see
 * apply-progress for the artifact-availability note).
 */

import { Spinner } from "@/components/atoms/Spinner";

interface ProjectAssistantLoadingStateProps {
  question: string;
}

/**
 * ProjectAssistantLoadingState — pure molecule.
 * Echoes the just-submitted question in a right-aligned bubble, with a "Procesando..."
 * indicator centered below it.
 */
export function ProjectAssistantLoadingState({
  question,
}: ProjectAssistantLoadingStateProps) {
  return (
    <div className="flex flex-col items-end gap-4 pb-6">
      <div className="max-w-xl rounded-m3-xl bg-accent px-5 py-2.5 text-base text-accent-foreground">
        {question}
      </div>

      <div className="flex w-full items-center justify-center gap-2 text-primary">
        <Spinner label="Procesando consulta..." className="h-[27px] w-[27px]" />
        <span className="text-base font-medium">Procesando...</span>
      </div>
    </div>
  );
}
