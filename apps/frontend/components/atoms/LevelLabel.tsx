/**
 * LevelLabel.tsx — Pure atom component. PR6-D, unidad D.2/E.10.
 *
 * Figma `2448:7210` — component set de 3 variantes ("Público interno" /
 * "Restringido" / "Confidencial"), 20px de alto, ícono candado + texto en
 * gris muted, con un ícono DISTINTO para Confidencial.
 *
 * Antes de este átomo, los 3 valores estaban HARDCODEADOS dos veces en el
 * repo (`AreaDetail.tsx`, `ContentAccessMatrix.tsx`) como texto plano sin
 * ícono. Este componente es donde deben vivir — se exporta `LEVEL_LABELS`
 * para que ambos consumidores dejen de duplicar el array.
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 * Spec: prerequisito de D.1 (selector "Tipo de carpeta").
 */

import { Lock, ShieldAlert } from "lucide-react";
import { cn } from "@/lib/utils";

export type Sensitivity = "publico_interno" | "restringido" | "confidencial";

export const LEVEL_LABELS: Record<Sensitivity, string> = {
  publico_interno: "Público interno",
  restringido: "Restringido",
  confidencial: "Confidencial",
};

export interface LevelLabelProps {
  level: Sensitivity;
  className?: string;
}

export function LevelLabel({ level, className }: LevelLabelProps) {
  const Icon = level === "confidencial" ? ShieldAlert : Lock;

  return (
    <span
      className={cn(
        "inline-flex h-5 items-center gap-1.5 text-xs text-muted-foreground",
        className
      )}
    >
      <Icon className="size-3.5 shrink-0" aria-hidden="true" />
      <span>{LEVEL_LABELS[level]}</span>
    </span>
  );
}
