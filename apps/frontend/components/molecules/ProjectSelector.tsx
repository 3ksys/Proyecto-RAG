/**
 * ProjectSelector.tsx — Pure molecule component.
 *
 * Dropdown populated from projectIds, which the page reads from `GET /projects` — the
 * set RESOLVED on the server, the same source the page already used for the NAMES.
 * Pure component: receives all data as props, emits events via onSelect.
 * MUST NOT read the store or make HTTP calls internally.
 *
 * AN AFFORDANCE, NOT A GATE (A5). With an empty list this molecule informs and does
 * nothing else: it MUST NOT disable the question's submit, and MUST NOT hide the
 * conversation. An empty set is a LEGAL configuration — a Member whose Level enables
 * no folder — and a General-mode question needs no collection. The clause that used
 * to demand the opposite was the normative source of the closed chat screen; the
 * page-wide rule now lives in
 * `las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`.
 *
 * Spec: selector-de-proyecto-se-pobla-del-conjunto-resuelto-y-no-gatea-el-chat
 *   (RENAMED by Addendum 5 from `project-selector-populado-desde-claims`: PR2b retired
 *   `project_ids` from `MeResponse` and from `Claims`, so the old slug named a source
 *   that no longer exists.)
 * Props:
 *   projectIds: string[]          — the resolved set from `GET /projects`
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
      className="rounded-md border border-input bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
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
