/**
 * FollowUpChips.tsx — Pure molecule component.
 *
 * Tasks: T3-08, Fase 5 (WU-6)
 * Spec: follow-up suggestion chips below the latest answer;
 *       empty-state-renders-icon-copy-and-suggestion-chips (layout="two-plus-one" reuse)
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 * Props:
 *   prompts: string[]                       — list of suggestion prompts to display
 *   onPick: (prompt: string)                — called when the user clicks a chip; passes the prompt text
 *   layout?: "wrap" | "two-plus-one"         — default "wrap" (single flex-wrap grouping)
 *
 * `layout="two-plus-one"` splits the chips into two DOM groupings — the first two prompts,
 * then the rest — matching Figma's empty-state chip row (Frame 1000003129: two chips on
 * the first row, one centred below). This is a structural split, not a layout-engine
 * simulation: jsdom cannot verify the actual on-screen 2-over-1 arrangement, only that the
 * markup is split into two groupings as designed.
 *
 * Empty prompts → renders nothing.
 */

interface FollowUpChipsProps {
  prompts: string[];
  onPick: (prompt: string) => void;
  layout?: "wrap" | "centered";
}

function Chip({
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
      className="h-8 rounded-[20px] bg-secondary px-3 py-1.5 text-left text-title-md text-on-secondary-container transition-colors hover:bg-on-secondary-container/8 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {prompt}
    </button>
  );
}

/**
 * FollowUpChips — pure molecule.
 * Renders a row of clickable suggestion chips below the latest assistant answer.
 * Clicking a chip calls onPick with the prompt text (to be submitted via the existing send path).
 */
export function FollowUpChips({
  prompts,
  onPick,
  layout = "wrap",
}: FollowUpChipsProps) {
  if (prompts.length === 0) return null;

  // "centered" (rebrand-tekiio-ui): ONE wrapping group, centered, gap 12 vertical / 20
  // horizontal, max 1190 wide — the empty state's suggestions. Replaces the retired
  // "two-plus-one" (two DOM rows), whose only consumer was that same empty state.
  if (layout === "centered") {
    return (
      <div className="mt-2 flex max-w-[1190px] flex-wrap justify-center gap-x-5 gap-y-3">
        {prompts.map((prompt) => (
          <Chip key={prompt} prompt={prompt} onPick={onPick} />
        ))}
      </div>
    );
  }

  return (
    <div className="flex flex-wrap gap-2 mt-2">
      {prompts.map((prompt) => (
        <Chip key={prompt} prompt={prompt} onPick={onPick} />
      ))}
    </div>
  );
}
