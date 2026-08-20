/**
 * FeedbackConfirmation.tsx — Pure molecule.
 *
 * `1873:18815` ("toast feedback") is NOT a toast/snackbar despite the frame
 * name, and it is NOT a `Plain Tooltip` either even though its inner Figma
 * instance is called "Rich Tooltip": it fires AFTER the thumb click — not on
 * hover/focus of the thumb — and MUST remain visible regardless of focus.
 * Implemented as a `role="status"` live region, announced once on mount by
 * assistive tech, using tokens that already exist (`bg-accent` /
 * `text-accent-foreground`) — zero new dependency.
 *
 * No autodismiss: it persists as long as the parent
 * (`AnswerFeedbackControls`/`ChatPanel`, Fase 7) keeps it mounted. A timer
 * would add behaviour Figma does not specify and would require fake timers
 * to test (design.md Decision 7).
 *
 * Declared limitation (design.md Decision 7): this feedback is VISUAL ONLY.
 * There is no `/query` feedback endpoint in the backend (routers are `auth`,
 * `generate`, `projects`, `query`, `sources`, `validate`) and no persistence
 * layer for it — the click that renders this confirmation does not send,
 * store, or log anything. The copy below ("tu feedback nos ayuda a mejorar
 * las respuestas") is Figma's verbatim string; it is a product claim this
 * batch cannot back with actual storage. Tracked as a declared, not silent,
 * limitation — the #2b batch owns the real endpoint/persistence decision.
 *
 * Spec requirement: feedback-confirmation-is-an-announced-live-region-not-a-tooltip
 * Design: design.md Decision 7
 */

export function FeedbackConfirmation() {
  return (
    <p
      role="status"
      className="rounded-md bg-accent px-3 py-2 text-sm text-accent-foreground"
    >
      Gracias, tu feedback nos ayuda a mejorar las respuestas
    </p>
  );
}
