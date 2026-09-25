/**
 * driveSyncSchedule.ts — the Spanish sentence that says how often the Drive
 * sync runs.
 *
 * drive-sync-event-log, requirement
 * `la-pantalla-dice-cada-cuanto-corre-el-sincronizador`. The sentence is
 * DERIVED from `sync_schedule.minutes_past_hour` and never from a number
 * written here: the backend publishes the same constant it registers the cron
 * with, so changing the cron changes this text without touching the frontend.
 *
 * An interval ("cada N min") is claimed ONLY when the minutes are evenly
 * spaced around the hour, gap across the hour included: `[5, 20, 50]` has gaps
 * 15, 30 and 15, and any "cada" would be false. Then the minutes are listed
 * instead. An empty list claims nothing (`null`).
 */

import type { DriveSyncSchedule } from "@/types/api";

/** `5` -> `":05"`. */
function minuteLabel(minute: number): string {
  return `:${String(minute).padStart(2, "0")}`;
}

/** `[":05", ":20", ":50"]` -> `":05, :20 y :50"`. */
function spanishList(items: string[]): string {
  if (items.length <= 1) return items.join("");
  return `${items.slice(0, -1).join(", ")} y ${items[items.length - 1]}`;
}

/** The common gap when every circular gap is equal, else `null`. */
function evenInterval(minutes: number[]): number | null {
  const gaps = minutes.map((minute, index) =>
    index === minutes.length - 1 ? minutes[0] + 60 - minute : minutes[index + 1] - minute
  );
  return gaps.every((gap) => gap === gaps[0]) ? gaps[0] : null;
}

export function describeSyncSchedule(schedule: DriveSyncSchedule): string | null {
  if (!schedule.enabled) return "La sincronización automática está apagada";

  const minutes = Array.from(new Set(schedule.minutes_past_hour)).sort((a, b) => a - b);
  if (minutes.length === 0) return null;

  const labels = spanishList(minutes.map(minuteLabel));
  if (minutes.length === 1) return `Corre una vez por hora (a los ${labels})`;

  const interval = evenInterval(minutes);
  if (interval === null) return `Corre a los ${labels} de cada hora`;
  return `Corre cada ${interval} min (a los ${labels})`;
}
