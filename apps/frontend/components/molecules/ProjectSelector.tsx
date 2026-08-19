/**
 * ProjectSelector.tsx — Pure molecule component.
 *
 * Dropdown populated from projectIds (from claims.project_ids via the page).
 * Pure component: receives all data as props, emits events via onSelect.
 * MUST NOT read the store or make HTTP calls internally.
 *
 * Spec: project-selector-populado-desde-claims
 * Props:
 *   projectIds: string[]          — from claims.project_ids
 *   activeProjectId: string|null  — currently selected project
 *   onSelect: (id: string) => void — called when user selects a project
 */

interface ProjectSelectorProps {
  projectIds: string[];
  activeProjectId: string | null;
  onSelect: (id: string) => void;
  /** Optional map of project_id → display name */
  projectNames?: Record<string, string>;
}

/**
 * ProjectSelector — pure molecule.
 * No store reads, no HTTP calls, no side effects.
 */
export function ProjectSelector({
  projectIds,
  activeProjectId,
  onSelect,
  projectNames = {},
}: ProjectSelectorProps) {
  if (projectIds.length === 0) {
    return (
      <p className="text-sm text-muted-foreground italic">
        No hay proyectos asignados
      </p>
    );
  }

  return (
    <select
      className="rounded-md border border-input bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
      value={activeProjectId ?? ""}
      onChange={(e) => onSelect(e.target.value)}
      aria-label="Seleccionar proyecto"
    >
      {projectIds.map((id) => (
        <option key={id} value={id}>
          {projectNames[id] ?? id}
        </option>
      ))}
    </select>
  );
}
