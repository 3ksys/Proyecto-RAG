/**
 * LastUpdatedLabel.tsx — Pure atom component. PR6-D/E, unidad D.2/E.10.
 *
 * Figma `2400:26264`, símbolo 120×20. Formato `DD/MM/AAAA` sobre `updated_at`
 * — dato que ya viaja en `Conversation.updated_at` y `PersonalProject.updated_at`
 * pero que hoy nadie renderiza.
 *
 * Usa los métodos UTC de `Date` (nunca los locales) para que el resultado no
 * dependa de la zona horaria de quien corre el test — mismo motivo por el que
 * `UsageBadge` evita `toLocaleString`.
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 */

export interface LastUpdatedLabelProps {
  /** ISO 8601 timestamp — `updated_at` del contrato. */
  updatedAt: string;
  className?: string;
}

function pad2(value: number): string {
  return value.toString().padStart(2, "0");
}

export function LastUpdatedLabel({ updatedAt, className }: LastUpdatedLabelProps) {
  const date = new Date(updatedAt);
  const formatted = `${pad2(date.getUTCDate())}/${pad2(date.getUTCMonth() + 1)}/${date.getUTCFullYear()}`;

  return <span className={className}>{formatted}</span>;
}
