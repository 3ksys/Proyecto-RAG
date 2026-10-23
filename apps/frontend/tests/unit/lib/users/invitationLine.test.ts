/**
 * invitationLine.test.ts — la fecha de "Invitación enviada el {dd/mm}" es la
 * fecha LOCAL de quien mira (review RELIABILITY-003, usuarios-invitacion-y-borrado).
 *
 * POR QUÉ ESTE ARCHIVO FIJA LA ZONA HORARIA
 * -----------------------------------------
 * El único fixture que había era mediodía UTC: con él, `getDate` y `getUTCDate`
 * dan lo mismo en cualquier zona entre UTC-11 y UTC+11, así que un mutante que
 * pasara a la fecha UTC sobrevivía. Y en CI (`TZ=UTC`) NINGÚN fixture puede
 * distinguirlos: la fecha local ES la UTC.
 *
 * Por eso cada caso fija `process.env.TZ` antes de ejecutar y lo restaura
 * después. Node relee la zona cuando se asigna `process.env.TZ` en tiempo de
 * ejecución (medido en Node 24: `new Date("2026-10-06T01:00:00Z").getDate()` da
 * 6 con `UTC` y 5 con `America/Argentina/Buenos_Aires` en el mismo proceso). El
 * resultado no depende de la zona de la máquina que corre la suite.
 *
 * El GUARDIA de cada caso afirma `getTimezoneOffset()` de la zona pedida: si un
 * runtime ignorara la asignación, el test FALLA en vez de pasar con la zona del
 * host, que es justo el modo vacuo que este archivo existe para cerrar.
 *
 * Los fixtures cruzan la medianoche en los dos sentidos (Buenos Aires va un día
 * atrás de UTC; Tokio, uno adelante) y uno cruza el fin de mes, para que mutar
 * `getMonth` también muera.
 *
 * Spec: frontend-app-shell §la-fila-de-un-pending-muestra-el-estado-de-su-invitacion.
 */

import { afterEach, describe, expect, it } from "vitest";
import { invitationLineText } from "@/lib/users/invitationLine";

const ORIGINAL_TZ = process.env.TZ;

function useTimeZone(zone: string): void {
  process.env.TZ = zone;
}

function pendingSentAt(lastSentAt: string) {
  return {
    status: "pending" as const,
    invitation: { last_sent_at: lastSentAt, sends_last_24h: 1, last_error: null },
  };
}

describe("invitationLineText — fecha local de quien mira", () => {
  afterEach(() => {
    if (ORIGINAL_TZ === undefined) delete process.env.TZ;
    else process.env.TZ = ORIGINAL_TZ;
  });

  it.each([
    // zona, offset en minutos (getTimezoneOffset) a esa fecha, y lo esperado por fixture
    {
      zone: "UTC",
      offset: 0,
      lateUtc: "06/10",
      eveningUtc: "05/10",
      monthEdge: "01/11",
    },
    {
      zone: "America/Argentina/Buenos_Aires",
      offset: 180,
      lateUtc: "05/10",
      eveningUtc: "05/10",
      monthEdge: "31/10",
    },
    {
      zone: "Asia/Tokyo",
      offset: -540,
      lateUtc: "06/10",
      eveningUtc: "06/10",
      monthEdge: "01/11",
    },
  ])(
    "test_invitation_line_uses_the_viewer_local_date ($zone)",
    ({ zone, offset, lateUtc, eveningUtc, monthEdge }) => {
      useTimeZone(zone);
      // Guardia: la zona pedida rige de verdad en este proceso.
      expect(new Date("2026-10-06T01:00:00Z").getTimezoneOffset()).toBe(offset);

      // 01:00 UTC del 6: en Buenos Aires todavía es el 5 a las 22:00.
      expect(invitationLineText(pendingSentAt("2026-10-06T01:00:00Z"))).toBe(
        `Invitación enviada el ${lateUtc}`
      );
      // 20:00 UTC del 5: en Tokio ya es el 6 a las 05:00.
      expect(invitationLineText(pendingSentAt("2026-10-05T20:00:00Z"))).toBe(
        `Invitación enviada el ${eveningUtc}`
      );
      // 01:00 UTC del 1/11: en Buenos Aires todavía es el 31/10 (mes local también).
      expect(invitationLineText(pendingSentAt("2026-11-01T01:00:00Z"))).toBe(
        `Invitación enviada el ${monthEdge}`
      );
    }
  );
});
