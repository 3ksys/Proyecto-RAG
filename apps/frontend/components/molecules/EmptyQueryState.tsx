/**
 * EmptyQueryState.tsx — Pure molecule component.
 *
 * Fase 5 (WU-6). Renders when `ChatPanel` has no history and no pending question. Copy and
 * chips migrated to the V2 Figma frame `2402:26727` (PR6-D, unidad E.3 — `1873:18619` was
 * the OLD frame this component originally cited; `2402:26727` is a duplicated frame, not a
 * second unit): an icon chip, two lines of copy, and 3 suggestion chips laid out 2-over-1
 * via `FollowUpChips`'s `layout="two-plus-one"` (design.md Decision 3 reuse table — this
 * molecule composes it rather than building a parallel chip). The icon, `two-plus-one`
 * layout and composer are unchanged from V1 — only the copy moved.
 *
 * CORRECTED. The previous version of this comment claimed `manage_search` is "a
 * magnifying glass with a checkmark" with "no lucide-react match", and used
 * `SearchCheck`. Both claims are wrong. Material's `manage_search` is a magnifier over
 * horizontal LINES, and lucide ships exactly that as `TextSearch` -- three horizontal
 * line paths plus an overlapping magnifier, confirmed by comparing the two icons' SVG
 * path data. `SearchCheck` is a checkmark inside a plain circle: a different glyph.
 *
 * Found while migrating the project-assistant empty state, which renders the SAME Figma
 * glyph. Leaving this as-is would have shipped two different icons for one design
 * element, which is the inconsistency worth more than the churn of this fix.
 *
 * PURE: no hooks, no store reads, no HTTP calls. Wiring this into `ChatPanel`'s empty
 * phase is Fase 7 (WU-7b) — out of scope here; this batch lands the molecule with its own
 * tests only.
 *
 * Spec: empty-state-renders-icon-copy-and-suggestion-chips
 */

import { TextSearch } from "lucide-react";
import { FollowUpChips } from "@/components/molecules/FollowUpChips";

const SUGGESTION_PROMPTS = [
  "¿Tenemos algo armado sobre conciliación bancaria?",
  "¿Qué documentación tenemos del proyecto Ripio?",
  "¿Cuál es el proceso de onboarding de un nuevo cliente?",
];

interface EmptyQueryStateProps {
  onSubmit: (question: string) => void;
}

export function EmptyQueryState({ onSubmit }: EmptyQueryStateProps) {
  return (
    <div className="flex flex-col items-center gap-4 py-10 text-center">
      <span
        data-testid="empty-state-icon"
        aria-hidden="true"
        className="flex h-11 w-11 items-center justify-center rounded-full bg-secondary text-secondary-foreground"
      >
        <TextSearch className="h-5 w-5" />
      </span>

      <div className="flex flex-col gap-1">
        <p className="text-sm font-medium text-foreground">
          Escribí tu consulta para empezar
        </p>
        <p className="text-sm text-muted-foreground">
          Preguntá lo que quieras sobre la información a la que tenés acceso.
        </p>
      </div>

      <FollowUpChips
        prompts={SUGGESTION_PROMPTS}
        onPick={onSubmit}
        layout="two-plus-one"
      />
    </div>
  );
}
