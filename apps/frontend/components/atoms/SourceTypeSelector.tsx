/**
 * SourceTypeSelector.tsx — Pure presentation atom.
 *
 * Renders a <select> with exactly 5 source types matching the backend discriminated union.
 * Props in, events out. MUST NOT import lib/api, lib/auth, or any global store.
 *
 * Design §5 (AD-B6-5): type values mirror source_config.py discriminator values.
 * Spec requirement: source-type-selector-renderiza-cinco-tipos
 */

import type { SourceType } from "@/types/api";

// ---------------------------------------------------------------------------
// Exported constants (used by tests for static analysis)
// ---------------------------------------------------------------------------

export const SOURCE_TYPES: SourceType[] = [
  "google_drive",
  "openproject",
  "transcript",
  "video",
  "manual",
];

export const SOURCE_TYPE_LABELS: Record<SourceType, string> = {
  google_drive: "Google Drive",
  openproject: "OpenProject",
  transcript: "Transcript",
  video: "Video",
  manual: "Manual",
};

// ---------------------------------------------------------------------------
// Component props
// ---------------------------------------------------------------------------

export interface SourceTypeSelectorProps {
  /** Currently selected source type (controlled component). */
  value: SourceType;
  /** Called when the user selects a different type. */
  onTypeChange: (type: SourceType) => void;
}

// ---------------------------------------------------------------------------
// SourceTypeSelector — pure atom
// ---------------------------------------------------------------------------

/**
 * Controlled <select> for source type selection.
 * Renders exactly 5 options, one per backend discriminator value.
 */
export function SourceTypeSelector({ value, onTypeChange }: SourceTypeSelectorProps) {
  return (
    <div className="flex flex-col gap-1">
      <label
        htmlFor="source-type-select"
        className="text-sm font-medium text-foreground"
      >
        Source Type
      </label>
      <select
        id="source-type-select"
        role="combobox"
        value={value}
        onChange={(e) => onTypeChange(e.target.value as SourceType)}
        className="block w-full rounded-md border border-input bg-background px-3 py-2 text-sm shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
      >
        {SOURCE_TYPES.map((type) => (
          <option key={type} value={type}>
            {SOURCE_TYPE_LABELS[type]}
          </option>
        ))}
      </select>
    </div>
  );
}
