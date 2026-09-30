/**
 * driveLinkErrors.test.ts — Strict TDD (RED first). lote-chico-rutas-y-errores, U5.
 *
 * El rechazo de `PUT /areas/{area_id}/folders/{sensitivity}/link` trae
 * `type: "https://mobeats.io/problems/drive-link-rejected"` y un `code`
 * cerrado (api-endpoints §put-carpetas-vincula-o-cambia-el-link-de-drive).
 * Antes llegaba como "HTTP 422: HTTP Error" y el modal no podía decir por qué.
 *
 * ANTI-VACUIDAD: los cinco textos se afirman DISTINTOS entre sí y distintos
 * del genérico; una implementación que devolviera un solo texto para todo
 * pasaría "devuelve un string".
 */

import { describe, it, expect } from "vitest";
import { DRIVE_LINK_REJECTED_CODES, driveLinkErrorMessage } from "@/lib/areas/driveLinkErrors";
import type { DriveLinkRejectedCode } from "@/types/api";

const REJECTED_TYPE = "https://mobeats.io/problems/drive-link-rejected";

function rejected(status: number, code?: unknown, type: string = REJECTED_TYPE) {
  return {
    status,
    problem: code === undefined ? { type, status } : { type, status, code },
  };
}

const EXPECTED: Record<DriveLinkRejectedCode, { status: number; text: RegExp }> = {
  not_parseable: { status: 422, text: /no es un link de carpeta de Google Drive/i },
  not_found: { status: 422, text: /no existe o no es visible para la cuenta de servicio/i },
  access_denied: { status: 422, text: /no tiene acceso de lectura/i },
  credential_error: { status: 503, text: /credencial de Drive/i },
  unavailable: { status: 503, text: /Drive no respondió/i },
};

const GENERIC = /No se pudo vincular la carpeta/i;

describe("driveLinkErrorMessage — one text per code", () => {
  it("test_drive_link_error_codes_are_the_closed_set_of_the_backend", () => {
    expect([...DRIVE_LINK_REJECTED_CODES].sort()).toEqual(Object.keys(EXPECTED).sort());
  });

  it.each(Object.entries(EXPECTED))(
    "test_drive_link_error_message_names_the_reason_for_%s",
    (code, { status, text }) => {
      expect(driveLinkErrorMessage(rejected(status, code))).toMatch(text);
    }
  );

  it("test_drive_link_error_messages_are_distinct_and_none_is_the_generic_one", () => {
    const texts = Object.entries(EXPECTED).map(([code, { status }]) =>
      driveLinkErrorMessage(rejected(status, code))
    );
    expect(new Set(texts).size).toBe(texts.length);
    for (const text of texts) expect(text).not.toMatch(GENERIC);
  });
});

describe("driveLinkErrorMessage — what it does not recognize", () => {
  it("test_drive_link_error_unknown_code_falls_back_to_the_generic_copy", () => {
    expect(driveLinkErrorMessage(rejected(422, "a_reason_added_later"))).toMatch(GENERIC);
    expect(driveLinkErrorMessage(rejected(422, 42))).toMatch(GENERIC);
    expect(driveLinkErrorMessage(rejected(422))).toMatch(GENERIC);
  });

  it("test_drive_link_error_ignores_a_code_under_another_problem_type", () => {
    // A `code` is only meaningful under ITS type: the area-in-use 409 also carries one.
    expect(
      driveLinkErrorMessage(rejected(422, "not_found", "https://mobeats.io/problems/area-in-use"))
    ).toMatch(GENERIC);
  });

  it("test_drive_link_error_without_a_problem_is_the_generic_copy", () => {
    expect(driveLinkErrorMessage(null)).toMatch(GENERIC);
    expect(driveLinkErrorMessage(new Error("HTTP 500: boom"))).toMatch(GENERIC);
    expect(driveLinkErrorMessage({ status: 500 })).toMatch(GENERIC);
  });

  it("test_drive_link_error_unrecognized_error_uses_the_callers_fallback", () => {
    expect(driveLinkErrorMessage({ status: 500 }, "No se pudo actualizar el enlace.")).toBe(
      "No se pudo actualizar el enlace."
    );
    // A recognized code still wins over the fallback.
    expect(driveLinkErrorMessage(rejected(422, "not_found"), "fallback")).toMatch(
      EXPECTED.not_found.text
    );
  });

  it("test_drive_link_error_never_shows_the_server_detail", () => {
    const withDetail = { status: 422, problem: { type: REJECTED_TYPE, code: "x", detail: "leak" } };
    expect(driveLinkErrorMessage(withDetail)).not.toContain("leak");
  });
});

describe("driveLinkErrorMessage — the two non-Drive outcomes", () => {
  it("test_drive_link_error_409_says_the_folder_is_linked_elsewhere", () => {
    expect(driveLinkErrorMessage({ status: 409, problem: { type: "about:blank" } })).toMatch(
      /ya está vinculada a otra carpeta/i
    );
  });

  it("test_drive_link_error_timeout_does_not_claim_the_link_was_not_saved", () => {
    const text = driveLinkErrorMessage({ timeout: true });
    expect(text).toMatch(/No pudimos confirmar/i);
    expect(text).not.toMatch(GENERIC);
  });
});
