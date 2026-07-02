/**
 * DocSearchInput.tsx — Pure molecule component.
 *
 * Tasks: T3-05
 * Spec: two-pane layout — client-side search input for DocumentsSidebar.
 *
 * PURE: controlled input only. No hooks, no store reads, no HTTP calls.
 * Props:
 *   value: string          — current search text (controlled)
 *   onChange: (v: string) — called on every keystroke with the new string
 */

interface DocSearchInputProps {
  value: string;
  onChange: (value: string) => void;
}

/**
 * DocSearchInput — pure molecule.
 * Controlled text input for filtering the document list by name.
 */
export function DocSearchInput({ value, onChange }: DocSearchInputProps) {
  return (
    <input
      type="text"
      role="textbox"
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder="Buscar documentos…"
      className="w-full rounded-md border border-border bg-background px-3 py-1.5 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
    />
  );
}
