/**
 * ProjectAssistantEmptyState.tsx — Pure molecule component.
 *
 * figma-migration-ledger.json, batch B ("Asistente de Proyecto"), item B.1 ("tus
 * consultas - empty / project picker", frame `909:22129`/`932:22321`), sub-batch
 * B-ii-a. Renders when the project-assistant panel has no submitted question yet: an
 * icon chip, two lines of copy, and 3 suggestion chips.
 *
 * NOT a reuse of `EmptyQueryState.tsx` (the general chat's own empty state): different
 * copy, a different icon-chip token PAIR (that one is `bg-secondary`/
 * `text-secondary-foreground` — M3 "Secondary Container"/"Secondary" — in a
 * `rounded-full` circle; this frame's icon chip is a different M3 role pair in a
 * rounded SQUARE, `corner/medium`). Same structural pattern, deliberately not the
 * same component or the same tokens.
 *
 * Token mapping (resolved from `app/globals.css`'s M3 role comments, by ROLE NAME —
 * never by hex; see `no-light-mode-tokens.test.ts`'s docstring on why a hex-only
 * mapping is unsafe in this exact file):
 *   - "On Secondary" (icon chip fill; renders white in Figma's light source, inverts
 *     to a dark tone in this dark-only app, same direction as the landed
 *     `--primary`/`--primary-foreground` pair) -> --accent-foreground
 *   - "Secondary" (icon glyph; the token `--accent-foreground` is already paired with
 *     in `tailwind.config.ts`'s `accent.DEFAULT`/`accent.foreground`)     -> --accent
 *   - "Secondary Container" (chip fill)                                  -> --secondary
 *   - "On Secondary Container" (chip text; landed batch #2a)   -> --on-secondary-container
 *   - M3/title/large-emphasized (22px/28px/500)                          -> text-title-lg
 *     (landed in batch #2a as an anti-drift seam with no consumer yet — this is its
 *     first real consumer; `token-ledger.test.ts`'s `LANDED_WITHOUT_CONSUMER` entry
 *     for "title-lg" is removed in this same change)
 *
 * `manage_search` (per the design brief: "a magnifier over horizontal lines") is
 * lucide-react's `TextSearch` — verified against the icon's own SVG path data (three
 * horizontal lines + an overlapping magnifying glass), not assumed. `SearchCheck` (a
 * checkmark inside a magnifying glass — what `EmptyQueryState.tsx` uses for this same
 * Figma icon name) does not actually match `manage_search`'s real glyph; that mismatch
 * lives in a different, already-shipped screen and is out of scope here.
 *
 * Letter-spacing (Figma: title tracking 0, subtitle +0.1px, chip text +0.15px) is
 * deliberately NOT modelled — `tailwind.config.ts`'s own fontSize comment documents
 * that this repo's type scale never models tracking, so no `tracking-*` utility is
 * introduced here either.
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 *
 * Spec: none yet (ledger-tracked batch, no formal sdd-spec artifact — see
 * apply-progress for the artifact-availability note).
 */

import { TextSearch } from "lucide-react";

const TITLE = "Elegí un proyecto para empezar";
const SUBTITLE =
  "Consultá el estado, equipo y avance de cualquier proyecto asignado.";

const SUGGESTION_PROMPTS = [
  "¿Qué configuraciones se definieron para la localización de Uruguay?",
  "¿Cuándo se aprobó el checklist de este proyecto?",
  "¿Qué dice el contrato sobre el alcance de Solo Localización?",
];

interface ProjectAssistantEmptyStateProps {
  onSubmit: (question: string) => void;
}

function SuggestionChip({
  prompt,
  onPick,
}: {
  prompt: string;
  onPick: (prompt: string) => void;
}) {
  return (
    <button
      type="button"
      onClick={() => onPick(prompt)}
      className="h-8 rounded-2xl bg-secondary px-3 py-1.5 text-base text-on-secondary-container transition-colors hover:bg-secondary/80 text-left"
    >
      {prompt}
    </button>
  );
}

/**
 * ProjectAssistantEmptyState — pure molecule.
 * Renders the project-assistant "elegí un proyecto" welcome copy and its three
 * suggestion chips. Clicking a chip calls onSubmit with that chip's own prompt text.
 */
export function ProjectAssistantEmptyState({
  onSubmit,
}: ProjectAssistantEmptyStateProps) {
  return (
    <div className="flex flex-col items-center gap-4 text-center">
      <span
        data-testid="project-assistant-empty-icon"
        aria-hidden="true"
        className="flex items-center justify-center rounded-xl bg-accent-foreground p-2.5 text-accent"
      >
        <TextSearch className="h-6 w-6" />
      </span>

      <div className="flex flex-col gap-[5px]">
        <p className="text-title-lg text-foreground">{TITLE}</p>
        <p className="text-sm text-muted-foreground">{SUBTITLE}</p>
      </div>

      <div className="flex max-w-[1190px] flex-wrap justify-center gap-x-5 gap-y-3 px-5">
        {SUGGESTION_PROMPTS.map((prompt) => (
          <SuggestionChip key={prompt} prompt={prompt} onPick={onSubmit} />
        ))}
      </div>
    </div>
  );
}
