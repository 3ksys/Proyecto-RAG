/**
 * ChatAccessNotices.tsx — the three access states the backend produces, made visible
 * in the chat without any interaction (consulta-multi-area-coleccion, design.md D10).
 *
 * - `AccessUnavailableNotice`: a hidden turn, IN ITS PLACE in the transcript — and the
 *   whole transcript of a `blocked` conversation. Only the notice: no question, answer,
 *   citations, feedback or retry (there is nothing to retry: the content exists, the
 *   reader just cannot see it any more).
 * - `ScopeDegradedNotice`: next to an answer whose `scope_notice` is not null — the
 *   COUNT of folders and areas of the selection that are no longer available. Never
 *   their names or ids (`query-scope-selection §revocacion-entre-turnos-degrada-y-avisa`).
 *   Not persisted, so it only accompanies the answer just received.
 * - `NoAvailableScopeMessage`: P4's clear message — the follow-up rejected with the
 *   scope-revocation problem type, and the composer shut because no entry of the
 *   persisted selection is available.
 *
 * Leaves, not `ChatPanel` itself, read next-intl: the panel renders these only in the
 * states that need them.
 *
 * Spec: chat-query §el-chat-muestra-los-avisos-de-acceso,
 *       §selector-area-de-consulta-en-una-conversacion-existente
 */

"use client";

import { useTranslations } from "next-intl";
import type { ScopeNotice } from "@/types/api";

export function AccessUnavailableNotice() {
  const t = useTranslations("chat.access");
  return (
    <div
      data-testid="hidden-turn"
      className="rounded-lg border border-border bg-card p-4 text-sm text-muted-foreground"
    >
      {t("hiddenTurn")}
    </div>
  );
}

export function ScopeDegradedNotice({ notice }: { notice: ScopeNotice }) {
  const t = useTranslations("chat.access");
  return (
    <p data-testid="scope-notice" className="px-1 text-body-sm text-muted-foreground">
      {t("degraded", {
        folders: notice.unavailable_folder_count,
        areas: notice.unavailable_area_count,
      })}
    </p>
  );
}

export function NoAvailableScopeMessage({ asAlert = false }: { asAlert?: boolean }) {
  const t = useTranslations("chat.access");
  return (
    <p
      role={asAlert ? "alert" : undefined}
      className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive"
    >
      {t("noAvailableScope")}
    </p>
  );
}
