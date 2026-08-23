/**
 * ProjectAssistantPanel.tsx — MOCK organism: the project-assistant "tus consultas" screen.
 *
 * figma-migration-ledger.json, batch B ("Asistente de Proyecto"), sub-batch B-ii-a
 * (items B.1/B.2). Builds the EMPTY (project-picker) and LOADING states only. B.3
 * ("answered", frame `916:22612`) is explicitly out of scope for this sub-batch — its
 * variant is deliberately NOT added to `ProjectAssistantPhase` yet (no Figma-backed
 * content to render for it today); adding it later is a type-level addition, not a
 * rewrite of this file's shape.
 *
 * MOCK container, by explicit instruction: no data fetching, no mutations anywhere in
 * this file. `phase` is local component state driven only by the composer/chip UI —
 * never a network call. Swapping in a real hook later means replacing these two
 * `useState`s with the hook's own derived state, the same kind of shape change
 * `ChatPanel.tsx`'s `deriveQueryPhase` already models for the general chat (that one
 * derives "loading" from a history fetch and "processing" from a mutation; this mock
 * has neither, so `phase` is driven directly by user actions instead).
 *
 * `initialPhase`/`initialQuestion` exist for two reasons: they give the "error" phase
 * (which this mock can never reach on its own — there is no fetch that can fail) an
 * explicit render path for tests, and they are the same kind of seed prop a real
 * hook-backed version could accept later (`ChatPanel`'s own `conversationId` prop
 * plays this role today). `page.tsx` renders this with no props.
 */

"use client";

import { useState } from "react";
import { ChatComposer } from "@/components/organisms/ChatComposer";
import { ProjectAssistantEmptyState } from "@/components/molecules/ProjectAssistantEmptyState";
import { ProjectAssistantLoadingState } from "@/components/molecules/ProjectAssistantLoadingState";

export type ProjectAssistantPhase = "empty" | "loading" | "error";

interface ProjectAssistantPanelProps {
  initialPhase?: ProjectAssistantPhase;
  initialQuestion?: string;
}

/**
 * ProjectAssistantPanel — MOCK organism.
 * Switches between the empty and loading presentational states based on local UI
 * state only; the composer stays mounted throughout, disabled while "loading".
 */
export function ProjectAssistantPanel({
  initialPhase = "empty",
  initialQuestion = "",
}: ProjectAssistantPanelProps) {
  const [phase, setPhase] = useState<ProjectAssistantPhase>(initialPhase);
  const [question, setQuestion] = useState(initialQuestion);

  function handleSubmit(submitted: string) {
    setQuestion(submitted);
    setPhase("loading");
  }

  return (
    <div className="flex h-full flex-col gap-4">
      <div className="flex flex-1 flex-col justify-center overflow-y-auto">
        {phase === "empty" && (
          <ProjectAssistantEmptyState onSubmit={handleSubmit} />
        )}
        {phase === "loading" && (
          <ProjectAssistantLoadingState question={question} />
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

      <ChatComposer isPending={phase === "loading"} onSubmit={handleSubmit} />
    </div>
  );
}
