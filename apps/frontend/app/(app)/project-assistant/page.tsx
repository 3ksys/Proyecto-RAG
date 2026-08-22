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
 * Deliberately a minimal placeholder: this sub-batch (B-i, chrome only) builds the
 * shell around this route — the navbar `tipo=solo proyecto` variant
 * (`ProjectTitleClient`, via `AppTopBarClient`) and the sidebar
 * `tipo=Asistente de Proyecto` variant (`AppSidebar`, via `AppSidebarClient`), both
 * keyed off this exact pathname. The real "tus consultas" screen states (B.1-B.5:
 * empty/project-picker, loading, answered, sources drawer, tooltip) are sub-batch
 * B-ii's job, not this file's.
 *
 * Spec: none yet (no formal sdd-spec artifact backs this ledger-tracked batch —
 * see apply-progress for the artifact-availability note).
 */

export default function ProjectAssistantPage() {
  return (
    <div className="flex flex-1 items-center justify-center text-sm text-muted-foreground">
      Próximamente: Asistente de Proyecto.
    </div>
  );
}
