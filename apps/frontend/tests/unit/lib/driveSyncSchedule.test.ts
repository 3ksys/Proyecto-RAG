/**
 * driveSyncSchedule.test.ts — Strict TDD (RED first).
 *
 * drive-sync-event-log, requirement
 * `la-pantalla-dice-cada-cuanto-corre-el-sincronizador`. The text is DERIVED
 * from `sync_schedule.minutes_past_hour`: no number is written in the frontend.
 * The `{0,30}` case is the one that proves it — with the interval hardcoded to
 * 15 it would still say "cada 15 min".
 */

import { describe, it, expect } from "vitest";
import { describeSyncSchedule } from "@/lib/driveSyncSchedule";

describe("describeSyncSchedule", () => {
  it("test_sync_schedule_text_derives_the_interval_from_the_minutes", () => {
    // Evenly spaced (n >= 2): the interval is 60/n, never a literal.
    expect(describeSyncSchedule({ enabled: true, minutes_past_hour: [5, 20, 35, 50] })).toBe(
      "Corre cada 15 min (a los :05, :20, :35 y :50)"
    );
    expect(describeSyncSchedule({ enabled: true, minutes_past_hour: [0, 30] })).toBe(
      "Corre cada 30 min (a los :00 y :30)"
    );

    // A single minute.
    expect(describeSyncSchedule({ enabled: true, minutes_past_hour: [5] })).toBe(
      "Corre una vez por hora (a los :05)"
    );

    // Unevenly spaced: no interval is claimed. [5, 20, 50] has gaps 15, 30
    // and 15 (circular), so "cada 20 min" would be a lie.
    expect(describeSyncSchedule({ enabled: true, minutes_past_hour: [5, 20, 50] })).toBe(
      "Corre a los :05, :20 y :50 de cada hora"
    );

    // Off: says so, whatever the minutes are.
    expect(describeSyncSchedule({ enabled: false, minutes_past_hour: [5, 20, 35, 50] })).toBe(
      "La sincronización automática está apagada"
    );

    // An empty list never invents a frequency.
    expect(describeSyncSchedule({ enabled: true, minutes_past_hour: [] })).toBeNull();
  });

  it("test_sync_schedule_text_reads_the_circular_gap_across_the_hour", () => {
    // [10, 40] is evenly spaced only if the gap across the hour (40 -> 70) is
    // counted: 30 and 30. [10, 30] is not: 20 and 40.
    expect(describeSyncSchedule({ enabled: true, minutes_past_hour: [10, 40] })).toBe(
      "Corre cada 30 min (a los :10 y :40)"
    );
    expect(describeSyncSchedule({ enabled: true, minutes_past_hour: [10, 30] })).toBe(
      "Corre a los :10 y :30 de cada hora"
    );
  });
});
