/**
 * ProjectAssistantPanel.tsx — MOCK organism: the project-assistant "tus consultas" screen.
 *
 * figma-migration-ledger.json, batch B ("Asistente de Proyecto"), sub-batches B-ii-a
 * (items B.1/B.2 — empty and loading) and B-ii-b (item B.3 — answered, plus the B.4
 * sources-drawer wiring and B.5 fragment tooltip that `ProjectAssistantAnsweredState`
 * owns internally). All four ledger items for this screen are now built.
 *
 * MOCK container, by explicit instruction: no data fetching, no mutations anywhere in
 * this file. `phase` is local component state driven only by the composer/chip UI —
 * never a network call. Swapping in a real hook later means replacing these `useState`s
 * with the hook's own derived state, the same kind of shape change `ChatPanel.tsx`'s
 * `deriveQueryPhase` already models for the general chat (that one derives "loading"
 * from a history fetch and "processing" from a mutation; this mock has neither, so
 * `phase` is driven directly by user actions instead).
 *
 * `initialPhase`/`initialQuestion` exist for two reasons: they give the "error" and
 * "answered" phases (neither of which this mock can reach on its own — there is no
 * fetch that can fail, and no timer/hook simulates a completed answer yet) an explicit
 * render path for tests, and they are the same kind of seed prop a real hook-backed
 * version could accept later (`ChatPanel`'s own `conversationId` prop plays this role
 * today). `page.tsx` renders this with no props.
 *
 * `feedbackValue`/`sourcesOpen` are new local state (B-ii-b) for the "answered" phase
 * only, mirroring how `ChatPanel` owns the equivalent state for `AnswerFeedbackControls`
 * and `SourcesDrawer` in the general chat flow — `ProjectAssistantAnsweredState` itself
 * stays a pure, props-driven molecule (see its own file header).
 *
 * `MOCK_SOURCES` is fixed, single-entry mock data (matching the "Fundamentado en 1
 * fuente" / count-badge "1" sample copy) — never fetched, consistent with this file's
 * MOCK contract.
 */

"use client";

import { useState } from "react";
import { ChatComposer } from "@/components/organisms/ChatComposer";
import { ProjectAssistantEmptyState } from "@/components/molecules/ProjectAssistantEmptyState";
import { ProjectAssistantLoadingState } from "@/components/molecules/ProjectAssistantLoadingState";
import { ProjectAssistantAnsweredState } from "@/components/molecules/ProjectAssistantAnsweredState";
import { SourcesDrawer } from "@/components/organisms/SourcesDrawer";
import type { QuerySource } from "@/types/api";

export type ProjectAssistantPhase = "empty" | "loading" | "answered" | "error";

const MOCK_SOURCES: QuerySource[] = [
  {
    source_url: "https://ripio.mobeats.io/documentos/checklist-uruguay.pdf",
    chunk_index: 0,
  },
];

interface ProjectAssistantPanelProps {
  initialPhase?: ProjectAssistantPhase;
  initialQuestion?: string;
}

/**
 * ProjectAssistantPanel — MOCK organism.
 * Switches between the empty, loading, answered and error presentational states based
 * on local UI state only; the composer stays mounted throughout, disabled while
 * "loading". The sources drawer is mounted once at this level (a Sheet is modal, so
 * only one can be open at a time), matching `ChatPanel`'s own root-level pattern.
 */
export function ProjectAssistantPanel({
  initialPhase = "empty",
  initialQuestion = "",
}: ProjectAssistantPanelProps) {
  const [phase, setPhase] = useState<ProjectAssistantPhase>(initialPhase);
  const [question, setQuestion] = useState(initialQuestion);
  const [feedbackValue, setFeedbackValue] = useState<"up" | "down" | null>(null);
  const [sourcesOpen, setSourcesOpen] = useState(false);

  function handleSubmit(submitted: string) {
    setQuestion(submitted);
    setPhase("loading");
  }

  // Same model as `ChatPanel` (frontend-app-shell §el-chat-tiene-un-solo-scroller):
  // one bounded region scrolls, the composer stays below it. The content is
  // centred with `my-auto` on the CHILD, never `justify-center` on the region:
  // on a scroll container `justify-center` pushes the overflow above the scroll
  // origin, where the start of the content can never be reached. `my-auto`
  // centres while it fits and collapses to 0 when it overflows. `relative` makes
  // the region the containing block of any `sr-only` descendant, as in ChatPanel.
  return (
    <div className="flex h-full min-h-0 flex-col gap-4">
      <div
        data-testid="project-assistant-content"
        className="relative flex min-h-0 flex-1 flex-col overflow-y-auto"
      >
        <div className="my-auto">
          {phase === "empty" && (
            <ProjectAssistantEmptyState onSubmit={handleSubmit} />
          )}
          {phase === "loading" && (
            <ProjectAssistantLoadingState question={question} />
          )}
          {phase === "answered" && (
            <ProjectAssistantAnsweredState
              question={question}
              feedbackValue={feedbackValue}
              onVote={setFeedbackValue}
              onOpenSources={() => setSourcesOpen(true)}
            />
          )}
          {phase === "error" && (
            <div
              role="alert"
              className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive"
            >
              No se pudo cargar la información del proyecto.
            </div>
          )}
        </div>
      </div>

      <div className="shrink-0">
        <ChatComposer isPending={phase === "loading"} onSubmit={handleSubmit} />
      </div>

      <SourcesDrawer
        sources={MOCK_SOURCES}
        open={sourcesOpen}
        onOpenChange={setSourcesOpen}
      />
    </div>
  );
}
