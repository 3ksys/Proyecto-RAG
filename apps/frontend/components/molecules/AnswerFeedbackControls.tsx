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
 * Feedback persistence (streaming-e-hilo-de-conversacion, support-agent-answer-
 * experience §el-voto-se-cambia-se-borra-y-admite-comentario-en-down): still a pure,
 * controlled molecule — it never touches the network. A click calls `onVote` with the
 * NEW vote: the other thumb's value to change it, `null` when the thumb already
 * pressed is clicked again (clears it). The caller persists it (`useAnswerFeedback`
 * in `ChatPanel`). With `down` pressed and `onComment` given, an optional comment
 * field (`TextField`, at most 1000 characters) is offered; it is never offered with
 * `up` or with no vote. `disabled` locks both thumbs and the comment while the
 * caller's PUT for this turn is in flight.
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
import { useState } from "react";
import { FeedbackConfirmation } from "@/components/molecules/FeedbackConfirmation";
import { IconTooltipButton } from "@/components/molecules/IconTooltipButton";
import { TextField } from "@/components/ui/text-field";
import type { QueryUsage } from "@/types/api";

/** The server's limit on a feedback comment (answer-feedback, D6). */
export const FEEDBACK_COMMENT_LIMIT = 1000;

export interface AnswerFeedbackControlsProps {
  confidence: number | null;
  usage: QueryUsage | null;
  value: "up" | "down" | null;
  /** The NEW vote: `null` clears it (the pressed thumb clicked again). */
  onVote: (v: "up" | "down" | null) => void;
  /** Hides the role="status" confirmation even when `value` is set (Fase 7/WU-7b). */
  suppressConfirmation?: boolean;
  /** The persisted comment of a `down` vote, the field's initial text. */
  comment?: string | null;
  /** Sends a comment with the `down` vote. Omitted => no comment field. */
  onComment?: (comment: string) => void;
  /** Locks the controls while this turn's vote is being saved. */
  disabled?: boolean;
}

function FeedbackComment({
  initial,
  disabled,
  onSend,
}: {
  initial: string;
  disabled: boolean;
  onSend: (comment: string) => void;
}) {
  const [draft, setDraft] = useState(initial);
  const trimmed = draft.trim();
  const tooLong = draft.length > FEEDBACK_COMMENT_LIMIT;
  return (
    <form
      className="flex items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (!disabled && trimmed !== "" && !tooLong) onSend(trimmed);
      }}
    >
      <TextField
        label="Comentario (opcional)"
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        disabled={disabled}
        invalid={tooLong}
        supportingText={`${draft.length}/${FEEDBACK_COMMENT_LIMIT}`}
        containerClassName="flex-1"
      />
      <button
        type="submit"
        disabled={disabled || trimmed === "" || tooLong}
        className="rounded-md border border-input px-3 py-1.5 text-sm font-medium text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-50"
      >
        Enviar comentario
      </button>
    </form>
  );
}

export function AnswerFeedbackControls({
  confidence,
  usage,
  value,
  onVote,
  suppressConfirmation = false,
  comment = null,
  onComment,
  disabled = false,
}: AnswerFeedbackControlsProps) {
  // Clicking the pressed thumb clears the vote; the other one switches to it.
  const toggle = (thumb: "up" | "down") => onVote(value === thumb ? null : thumb);
  return (
    <div className="flex flex-col gap-2">
      <div data-testid="feedback-row" className="flex items-center gap-4">
        <IconTooltipButton
          description="Marcar como útil"
          icon={<ThumbsUp className="h-5 w-5" aria-hidden="true" />}
          onClick={() => toggle("up")}
          pressed={value === "up"}
          disabled={disabled}
        />
        <IconTooltipButton
          description="Marcar como no relevante"
          icon={<ThumbsDown className="h-5 w-5" aria-hidden="true" />}
          onClick={() => toggle("down")}
          pressed={value === "down"}
          disabled={disabled}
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
      {/* Only with `down`: `up` clears the comment on the server, so offering it there
          would edit text that is about to disappear. Keyed by the persisted comment so
          a reload or another tab's vote re-seeds the draft. */}
      {value === "down" && onComment && (
        <FeedbackComment key={comment ?? ""} initial={comment ?? ""} disabled={disabled} onSend={onComment} />
      )}
    </div>
  );
}
