/**
 * project-assistant/page.tsx — Project assistant route (B.7).
 *
 * figma-migration-ledger.json, batch B ("Asistente de Proyecto"), item B.7 ("Own
 * route for the project assistant"): giving this module a route distinct from
 * `/chat` is what resolves the double module-highlight declared deviation
 * (CHANGELOG.md:39, chat-module-rail-double-highlight-declared-deviation) —
 * `lib/navigation/modules.ts` now points `project-assistant` here instead of at
 * `/chat`, so the two sidebar rail icons no longer share an `activePath` match.
 *
 * Sub-batch B-ii-a adds the real "tus consultas" screen content — the EMPTY
 * (project-picker, B.1) and LOADING (B.2) states, via `ProjectAssistantPanel` (a MOCK
 * organism: no data fetching, no mutations). B.3 (answered), B.4 (sources drawer),
 * and B.5 (tooltip fragment) remain out of scope. The navbar `tipo=solo proyecto`
 * variant (`ProjectTitleClient`, via `AppTopBarClient`) and the sidebar
 * `tipo=Asistente de Proyecto` variant (`AppSidebar`, via `AppSidebarClient`) were
 * already built in sub-batch B-i and are untouched here.
 *
 * Spec: none yet (no formal sdd-spec artifact backs this ledger-tracked batch —
 * see apply-progress for the artifact-availability note).
 */

import { ProjectAssistantPanel } from "@/components/organisms/ProjectAssistantPanel";

export default function ProjectAssistantPage() {
  return <ProjectAssistantPanel />;
}
