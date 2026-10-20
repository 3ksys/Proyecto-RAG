/**
 * ProjectAssistantAnsweredState.tsx — Pure molecule component.
 *
 * figma-migration-ledger.json, batch B ("Asistente de Proyecto"), item B.3 ("tus
 * consultas - answered", full-page frame `916:22612`; the answer-block sub-frame this
 * file implements is `922:12598`), sub-batch B-ii-b. Renders the submitted question
 * (same bubble geometry/tokens as `ProjectAssistantLoadingState`, no spinner) followed
 * by the answer block: three paragraphs, a source-count badge carrying the M3 Plain
 * Tooltip (item B.5, frame `1506:25737`), the "Fundamentado en N fuentes" button that
 * opens the sources drawer (item B.4, `SourcesDrawer.tsx` — verified against frame
 * `922:12697` and reused UNCHANGED, mounted by the caller), and the feedback row
 * (`AnswerFeedbackControls`, already built, reused unchanged).
 *
 * Frame-ID note: `922:12598` (this file's answer-block reference) and `916:22612`
 * (the ledger's full-page reference) are consistent, not a fresh discrepancy — the
 * established pattern in this batch (see `ProjectAssistantEmptyState.tsx`'s own
 * frame-ID note) is parent-page vs. sub-node numbering, and the "922:" prefix this
 * frame shares with B.4's drawer (`922:12697`) supports that reading here too.
 *
 * PURE: zero internal hooks. All interactive state (`feedbackValue`, whether the
 * sources drawer is open) is owned by the caller (`ProjectAssistantPanel`), mirroring
 * how `ChatPanel` owns the equivalent state for `MessageBubble`/`AnswerFeedbackControls`/
 * `SourcesDrawer` in the general chat flow. No store reads, no HTTP calls.
 *
 * Mock copy is hardcoded (same convention as `ProjectAssistantEmptyState`/
 * `ProjectAssistantLoadingState`'s TITLE/SUBTITLE/SUGGESTION_PROMPTS) — this is a MOCK
 * screen with fixed sample content, not driven by real query data.
 *
 * Token mapping (resolved from `app/globals.css`'s M3 role comments, by ROLE NAME —
 * never by hex, matching this batch's own precedent):
 *   - "On Surface" (answer paragraphs)                -> --foreground (text-foreground)
 *   - "Secondary" (count badge fill; sources button's
 * KNOWN COLLISION, caused deliberately upstream and recorded here so it does not read
 * as an accident. The question bubble (below) and the count badge both resolve to
 * `bg-accent`/`text-accent-foreground`, but the FRAME distinguishes them: bubble in
 * "Secondary Container", badge in "Secondary". The badge follows its frame role
 * correctly; the bubble does not, because `ProjectAssistantLoadingState`'s header
 * documents a deliberate deviation aligning every user question bubble to the app's
 * accent pair for cross-module consistency (`user-question-bubble-uses-accent-token-pair`).
 *
 * The two survive the collision because they are not confusable in practice: the badge
 * is an h-4 pill with 11px text inside the answer block, the bubble is a large
 * right-aligned pill with 16px text above it. Different size, different position,
 * different role. If a designer would rather keep the frame's distinction, the cheap
 * flip is reverting the bubble deviation -- not repainting the badge, which is the one
 * of the two that matches its frame.
 *
 * NOTE ON ROLE NAMES, because a literal match picks the wrong pair: this repo labels
 * `--accent` as M3 "Secondary" and `--secondary` as M3 "Secondary Container"
 * (`app/globals.css`). Map by ROLE NAME from the frame, never by the word "secondary"
 * appearing in a token name, and never by hex -- the Figma file renders light mode and
 * the same role carries a different hex there.
 *
 *      icon/label/chevron color)                      -> --accent (bg-accent / text-accent)
 *   - "On Secondary" (count badge text)                -> --accent-foreground
 *   - Fragment tooltip: reuses `components/ui/tooltip.tsx` UNMODIFIED —
 *     `bg-popover`/`text-popover-foreground`. This is NOT a literal
 *     "inverse-surface"/"inverse-on-surface" pair (this app never landed those M3
 *     roles as dedicated tokens) — the existing Plain Tooltip primitive already solves
 *     the light-Figma-file inversion problem its own way, with its OWN dedicated
 *     elevated-surface pair (`--popover` #1e1f20 vs. `--background` #0f0f0f — a real,
 *     already contrast-tested difference, NOT a re-derivation of Figma's captured
 *     #2c3133/#ecf1f4 hexes). Reused as-is; not redefined here.
 *   - Radius: `corner/extra-large` 28px -> rounded-m3-xl (already landed). Kept on the
 *     answer-block container for frame fidelity even though it has no background of
 *     its own (per the brief) and so no visible clipping effect today.
 *   - Count badge geometry (min-w 16px / max-w 34px / height 16px / radius 100px): no
 *     Tailwind scale step lands on 34px, so `max-w-[34px]` is an arbitrary value —
 *     same kind of exception `ProjectAssistantLoadingState.tsx` already took for its
 *     27x27 Spinner resize.
 *   - Fragment tooltip geometry (min-h 24px / padding 8px-4px / radius 4px) maps to
 *     Tailwind defaults exactly: `min-h-6` / `px-2 py-1` / `rounded` (4px) — no
 *     arbitrary values needed. `sideOffset={8}` matches the frame's "8px bottom gap on
 *     the wrapper".
 *   - Letter-spacing is deliberately NOT modelled (repo-wide convention, see siblings).
 *
 * OPEN ASSUMPTION (not resolved here, flagged like `SourceGroupList.tsx`'s own Supuesto
 * A/B): the briefing gives the fragment tooltip's own geometry/copy but not its exact
 * anchor within the frame. Attached here to the count badge (B.3 item 2) rather than
 * inside the sources button, reasoned from: (a) the badge is a bare numeral with no
 * explanatory text of its own, while the button already states its count in words;
 * (b) the tooltip's singular copy ("Fragmento...", not "Fragmentos...") matches this
 * mock's singular badge content ("1"); (c) nesting a focusable tooltip trigger inside
 * the sources `<button>` would create a nested-interactive-element violation, which
 * attaching it to the sibling badge avoids entirely. The badge also could not stay
 * "full width" alongside the button (the brief's literal button spec) without
 * overlapping — resolved by making the button `flex-1` within their shared row instead
 * of reproducing Figma's absolute badge offset (the brief explicitly forbids that).
 *
 * Spec: none yet (ledger-tracked batch, no formal sdd-spec artifact — see
 * apply-progress for the artifact-availability note).
 */

import { ChevronRight, TextSearch } from "lucide-react";

import { AnswerFeedbackControls } from "@/components/molecules/AnswerFeedbackControls";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

const ANSWER_PARAGRAPHS = [
  "El proyecto Ripio se encuentra en la etapa de Cuestionario en curso. El checklist fue aprobado el 15 de julio y el cuestionario fue habilitado ese mismo día para las localizaciones de Uruguay y Argentina.",
  "Uruguay tiene un avance del 78% y se encuentra en curso. Argentina tiene un avance del 45% y también está en curso. Ninguna de las dos localizaciones fue enviada todavía para revisión.",
  "El equipo asignado a Uruguay es Lucía Fernández como consultora y Martín Fernández como líder de proyecto. Para Argentina, el consultor asignado es Nicolás Herrera.",
];

const SOURCE_COUNT = 1;
const SOURCES_BUTTON_LABEL = "Fundamentado en 1 fuente";
const FRAGMENT_TOOLTIP_TEXT = "Fragmento utilizado para generar esta respuesta";

interface ProjectAssistantAnsweredStateProps {
  question: string;
  feedbackValue: "up" | "down" | null;
  onVote: (value: "up" | "down" | null) => void;
  onOpenSources: () => void;
}

/**
 * ProjectAssistantAnsweredState — pure molecule.
 * Echoes the submitted question, then renders the mock answer block: paragraphs,
 * the sources affordance (with its fragment-count tooltip), and the feedback row.
 */
export function ProjectAssistantAnsweredState({
  question,
  feedbackValue,
  onVote,
  onOpenSources,
}: ProjectAssistantAnsweredStateProps) {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-end">
        <div className="max-w-xl rounded-m3-xl bg-accent px-5 py-2.5 text-base text-accent-foreground">
          {question}
        </div>
      </div>

      <div className="flex flex-col gap-3 rounded-m3-xl px-5 py-2.5">
        {ANSWER_PARAGRAPHS.map((paragraph) => (
          <p key={paragraph} className="text-body-lg text-foreground">
            {paragraph}
          </p>
        ))}

        <div className="flex items-center gap-2">
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger
                type="button"
                aria-label={`${SOURCE_COUNT} fuente utilizada`}
                className="flex h-4 min-w-[16px] max-w-[34px] shrink-0 items-center justify-center rounded-full bg-accent px-1 text-[11px] font-medium text-accent-foreground"
              >
                {SOURCE_COUNT}
              </TooltipTrigger>
              <TooltipContent
                side="top"
                sideOffset={8}
                className="min-h-6 rounded px-2 py-1 font-medium"
              >
                {FRAGMENT_TOOLTIP_TEXT}
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>

          <button
            type="button"
            onClick={onOpenSources}
            className="flex flex-1 items-center gap-1.5 text-accent"
          >
            <TextSearch aria-hidden="true" className="h-5 w-5 shrink-0" />
            <span className="flex-1 text-left text-label-lg">
              {SOURCES_BUTTON_LABEL}
            </span>
            <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0" />
          </button>
        </div>

        <AnswerFeedbackControls
          confidence={null}
          usage={null}
          value={feedbackValue}
          onVote={onVote}
        />
      </div>
    </div>
  );
}
