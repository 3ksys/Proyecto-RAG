/**
 * FollowUpChips.tsx — Pure molecule component.
 *
 * Tasks: T3-08
 * Spec: follow-up suggestion chips below the latest answer.
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 * Props:
 *   prompts: string[]          — list of suggestion prompts to display
 *   onPick: (prompt: string)   — called when the user clicks a chip; passes the prompt text
 *
 * Empty prompts → renders nothing.
 */

interface FollowUpChipsProps {
  prompts: string[];
  onPick: (prompt: string) => void;
}

/**
 * FollowUpChips — pure molecule.
 * Renders a row of clickable suggestion chips below the latest assistant answer.
 * Clicking a chip calls onPick with the prompt text (to be submitted via the existing send path).
 */
export function FollowUpChips({ prompts, onPick }: FollowUpChipsProps) {
  if (prompts.length === 0) return null;

  return (
    <div className="flex flex-wrap gap-2 mt-2">
      {prompts.map((prompt) => (
        <button
          key={prompt}
          type="button"
          onClick={() => onPick(prompt)}
          className="rounded-full border border-primary/30 bg-primary/5 px-3 py-1.5 text-xs text-primary hover:bg-primary/15 hover:border-primary/50 transition-colors text-left"
        >
          {prompt}
        </button>
      ))}
    </div>
  );
}
