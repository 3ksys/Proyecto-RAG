/**
 * areaDeleteErrors.test.ts — Strict TDD (RED first). areas-eliminar-y-ordenar, unidad F1.
 *
 * El 409 de `DELETE /areas/{area_id}` trae un `code` cerrado (api-endpoints
 * §delete-areas-rechaza-si-el-area-esta-en-uso) y un `detail` fijo en inglés
 * que la UI NO muestra. Cada `code` tiene su texto; un `code` ausente o
 * desconocido cae en el de `en_uso`.
 *
 * ANTI-VACUIDAD: una implementación que devolviera el mismo texto para todo
 * pasaría una aserción de "devuelve un string". Por eso se afirma que los
 * nueve textos son DISTINTOS entre sí, y que ninguno de los ocho ejes coincide
 * con el genérico de `en_uso`.
 *
 * Spec: areas-folders-levels §el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo.
 */

import { describe, it, expect } from "vitest";
import { AREA_IN_USE_CODES, areaDeleteErrorMessage } from "@/lib/areas/areaDeleteErrors";
import type { AreaInUseCode } from "@/types/api";

function conflict(code?: unknown) {
  return {
    status: 409,
    problem:
      code === undefined
        ? { type: "https://mobeats.io/problems/area-in-use", status: 409 }
        : { type: "https://mobeats.io/problems/area-in-use", status: 409, code },
  };
}

const EXPECTED: Record<AreaInUseCode, RegExp> = {
  usuario_asignado: /usuarios asignados a un Nivel/i,
  // El eje 2 dispara con CUALQUIER grant cuyo sujeto es un Nivel del área,
  // también el que apunta a la propia área: el texto no puede decir sólo "otras".
  acceso_propio: /Nivel de esta área tiene accesos configurados, sobre esta u otras áreas/i,
  acceso_cruzado: /otra área tiene acceso/i,
  subarea_con_usuarios: /subárea de esta área tiene usuarios/i,
  carpeta_drive: /carpeta vinculada con Google Drive/i,
  documentos: /tiene o tuvo documentos cargados/i,
  sincronizacion: /historial de sincronización/i,
  conversaciones: /hay conversaciones en esta área/i,
  en_uso: /vinculada con otros datos/i,
};

describe("areaDeleteErrorMessage", () => {
  it("test_area_delete_error_message_has_one_text_per_code", () => {
    expect([...AREA_IN_USE_CODES].sort()).toEqual(Object.keys(EXPECTED).sort());

    const texts = AREA_IN_USE_CODES.map((code) => {
      const text = areaDeleteErrorMessage(conflict(code));
      expect(text, code).toMatch(EXPECTED[code]);
      return text;
    });

    // Nueve textos distintos: ninguno de los ocho ejes cae en el genérico.
    expect(new Set(texts).size).toBe(AREA_IN_USE_CODES.length);

    // El `detail` en inglés del backend nunca llega a la pantalla.
    for (const text of texts) {
      expect(text).not.toMatch(/linked to other data/i);
    }
  });

  it("test_area_delete_error_message_falls_back_to_en_uso_for_missing_or_unknown_code", () => {
    const enUso = areaDeleteErrorMessage(conflict("en_uso"));
    expect(areaDeleteErrorMessage(conflict())).toBe(enUso);
    expect(areaDeleteErrorMessage(conflict("un_motivo_nuevo"))).toBe(enUso);
    expect(areaDeleteErrorMessage(conflict(42))).toBe(enUso);
    expect(areaDeleteErrorMessage({ status: 409 })).toBe(enUso);
  });

  it("test_area_delete_error_message_timeout_never_claims_it_was_not_deleted", () => {
    const text = areaDeleteErrorMessage({ timeout: true, name: "ApiTimeoutError" });
    expect(text).toMatch(/no pudimos confirmar si el área se eliminó/i);
    expect(text).not.toMatch(/no se puede eliminar|no se pudo eliminar/i);
  });

  it("test_area_delete_error_message_other_errors_get_the_generic_text", () => {
    const generic = areaDeleteErrorMessage({ status: 500 });
    expect(generic).toMatch(/no se pudo eliminar el área/i);
    expect(areaDeleteErrorMessage(new TypeError("Failed to fetch"))).toBe(generic);
    expect(areaDeleteErrorMessage(null)).toBe(generic);
    // Un código de área en un status que no es 409 no se interpreta.
    expect(areaDeleteErrorMessage({ status: 403, problem: { code: "documentos" } })).toBe(generic);
  });
});
