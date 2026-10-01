/**
 * AnswerFeedbackControls.tsx — Pure, controlled molecule.
 *
 * Thumb-up / thumb-down / info (ⓘ) row for an answer (`1873:18676`). Fully
 * controlled: `value`/`onVote` are owned by the caller (`ChatPanel`, Fase 7)
 * — this component has no internal vote state, only the confirmation's
 * mount is local to rendering `value`.
 *
 * Copy verbatim (`reference/figma-context.md`):
 *   thumb up   -> "Marcar como útil"         (1873:18807)
 *   thumb down -> "Marcar como no relevante" (1873:18811)
 *
 * The ⓘ control needs NO new data: its tooltip re-presents `ConfidenceBadge`
 * + `UsageBadge` verbatim (design.md Decision 6) — confidence, input/output
 * tokens, estimated cost and model id are exactly what those two atoms
 * already expose from the answer already in memory. Zero fetch.
 *
 * Accessible name of ⓘ: "Confianza y consumo" — INTERIM (design.md Decision
 * 6). The captured string for `1873:18809` ("info consumo tooltip") is
 * character-for-character identical to `1873:18805` ("fragmento tooltip"),
 * even though the frame name says it should describe consumption — read as
 * a design-file slip (duplicated variant, copy never updated: Supuesto C /
 * Open Assumption, NOT resolved here). No replacement copy is invented; the
 * interim name is traceable to `confidence-badge` (`ConfidenceBadge.tsx`)
 * and to the "info consumo" frame name itself.
 *
 * Feedback persistence (design.md Decision 7): a click only calls `onVote`
 * (state in the caller) and renders `FeedbackConfirmation`. NOTHING is sent
 * over the network, stored in `localStorage`, or logged — there is no
 * feedback endpoint in the backend. This is a declared limitation, not a
 * silent one: `FeedbackConfirmation`'s own file carries the same note.
 *
 * Fase 7 (WU-7b) additive prop — `suppressConfirmation?`. Real defect this batch
 * found once `ChatPanel` actually wires this molecule alongside the transcript's
 * processing Spinner: design.md's "exactly one role=status per phase" invariant
 * (`ChatPanel.test.tsx`'s `getByRole("status")`) is scoped to `isPending === true`,
 * but nothing previously stopped an EARLIER message's persisted confirmation
 * (Decision 7: never auto-dismisses) from staying mounted while a NEW question enters
 * the processing phase — two unrelated `role="status"` elements at once. `ChatPanel`
 * passes `suppressConfirmation={queryPhase === "processing"}` for every message so the
 * confirmation hides itself for that one window; the thumbs/info controls stay
 * interactive (`aria-pressed` unaffected). Default `false` keeps every existing
 * consumer unchanged — a real consumer exists (`ChatPanel`), unlike the `dimmed` prop
 * design.md explicitly rejected for `SourceGroupList`'s card (see that file).
 *
 * Spec requirements:
 *   feedback-icon-controls-have-a-permanent-accessible-description
 *   feedback-confirmation-is-an-announced-live-region-not-a-tooltip
 *   spinner-durante-loading (at most one role="status" while isPending)
 * Design: design.md Decisions 5, 6, 7
 */

import { Info, ThumbsDown, ThumbsUp } from "lucide-react";

import { ConfidenceBadge } from "@/components/atoms/ConfidenceBadge";
import { UsageBadge } from "@/components/atoms/UsageBadge";
import { FeedbackConfirmation } from "@/components/molecules/FeedbackConfirmation";
import { IconTooltipButton } from "@/components/molecules/IconTooltipButton";
import type { QueryUsage } from "@/types/api";

export interface AnswerFeedbackControlsProps {
  confidence: number | null;
  usage: QueryUsage | null;
  value: "up" | "down" | null;
  onVote: (v: "up" | "down") => void;
  /** Hides the role="status" confirmation even when `value` is set (Fase 7/WU-7b). */
  suppressConfirmation?: boolean;
}

export function AnswerFeedbackControls({
  confidence,
  usage,
  value,
  onVote,
  suppressConfirmation = false,
}: AnswerFeedbackControlsProps) {
  return (
    <div className="flex flex-col gap-2">
      <div data-testid="feedback-row" className="flex items-center gap-4">
        <IconTooltipButton
          description="Marcar como útil"
          icon={<ThumbsUp className="h-5 w-5" aria-hidden="true" />}
          onClick={() => onVote("up")}
          pressed={value === "up"}
        />
        <IconTooltipButton
          description="Marcar como no relevante"
          icon={<ThumbsDown className="h-5 w-5" aria-hidden="true" />}
          onClick={() => onVote("down")}
          pressed={value === "down"}
        />
        <IconTooltipButton
          description="Confianza y consumo"
          icon={<Info className="h-5 w-5" aria-hidden="true" />}
          tooltipContent={
            <div className="flex flex-col gap-1">
              <ConfidenceBadge confidence={confidence} />
              <UsageBadge usage={usage} />
            </div>
          }
        />
      </div>
      {value !== null && !suppressConfirmation && <FeedbackConfirmation />}
    </div>
  );
}
