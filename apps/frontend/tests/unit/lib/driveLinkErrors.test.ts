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
 *
 * El 409 de carpeta de Drive ya vinculada (vincular-carpeta-mensaje-de-duplicado)
 * vive en este mismo módulo desde la corrección RELIABILITY-001: sus tests eran
 * `folderLinkErrors.test.ts` y se mudaron abajo con sus nombres intactos, porque
 * `api-endpoints` §put-carpetas-rechaza-una-carpeta-de-drive-ya-vinculada los cita.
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

describe("driveLinkErrorMessage — the timeout", () => {
  it("test_drive_link_error_timeout_does_not_claim_the_link_was_not_saved", () => {
    const text = driveLinkErrorMessage({ timeout: true });
    expect(text).toMatch(/No pudimos confirmar/i);
    expect(text).not.toMatch(GENERIC);
  });
});

// ---------------------------------------------------------------------------
// 409 — la carpeta de Drive ya está vinculada (vincular-carpeta-mensaje-de-
// duplicado). Se mapea por `type`, no por `status` ni por `detail`: por eso hay un
// 409 SIN ese `type` que tiene que caer en el genérico, y un error con el `detail`
// exacto pero sin `type` que también: una implementación que mapeara por `detail`
// o por `status` pasaría el caso feliz y fallaría estos dos.
// ---------------------------------------------------------------------------

const ALREADY_LINKED_TYPE = "https://mobeats.io/problems/drive-folder-already-linked";
const ALREADY_LINKED_DETAIL =
  "That Drive folder is already linked to another folder of this organization.";
const GENERIC_TEXT = "No se pudo vincular la carpeta. Intentá de nuevo.";

function alreadyLinked(problem: Record<string, unknown>) {
  return {
    status: 409,
    type: ALREADY_LINKED_TYPE,
    detail: ALREADY_LINKED_DETAIL,
    problem: { type: ALREADY_LINKED_TYPE, ...problem },
  };
}

describe("driveLinkErrorMessage — the Drive folder is already linked elsewhere", () => {
  it.each([
    ["publico_interno", "Público interno"],
    ["restringido", "Restringido"],
    ["confidencial", "Confidencial"],
  ])(
    "test_folder_link_error_names_the_area_and_the_%s_folder_where_it_is_linked",
    (sensitivity, label) => {
      const message = driveLinkErrorMessage(
        alreadyLinked({ linked_area_name: "Ventas", linked_sensitivity: sensitivity })
      );

      expect(message).toBe(
        `Esa carpeta de Drive ya está vinculada a Ventas — ${label}. ` +
          "Una carpeta de Drive solo puede estar vinculada una vez: usá otra carpeta."
      );
    }
  );

  it("test_folder_link_error_without_the_place_says_the_cause_without_naming_it", () => {
    const message = driveLinkErrorMessage(alreadyLinked({}));

    expect(message).toBe(
      "Esa carpeta de Drive ya está vinculada a otra carpeta de la organización. " +
        "Una carpeta de Drive solo puede estar vinculada una vez: usá otra carpeta."
    );
  });

  it("test_folder_link_error_with_an_unknown_sensitivity_falls_back_to_the_unnamed_version", () => {
    const message = driveLinkErrorMessage(
      alreadyLinked({ linked_area_name: "Ventas", linked_sensitivity: "secreto" })
    );

    expect(message).not.toContain("Ventas");
    expect(message).toContain("ya está vinculada a otra carpeta de la organización");
  });

  it("test_folder_link_error_never_says_try_again_nor_to_unlink_for_a_duplicate", () => {
    for (const message of [
      driveLinkErrorMessage(
        alreadyLinked({ linked_area_name: "Ventas", linked_sensitivity: "confidencial" })
      ),
      driveLinkErrorMessage(alreadyLinked({})),
    ]) {
      expect(message).not.toMatch(/intentá de nuevo/i);
      expect(message).not.toMatch(/desvincul/i);
    }
  });

  it("test_folder_link_error_wins_over_the_callers_fallback", () => {
    // `EditFolderModal` passes its own fallback; a duplicate is still a duplicate.
    expect(
      driveLinkErrorMessage(alreadyLinked({}), "No se pudo actualizar el enlace. Intentá de nuevo.")
    ).toContain("ya está vinculada a otra carpeta de la organización");
  });

  it("test_folder_link_error_maps_by_type_not_by_status", () => {
    const message = driveLinkErrorMessage({
      status: 409,
      type: "about:blank",
      problem: { type: "about:blank", linked_area_name: "Ventas", linked_sensitivity: "confidencial" },
    });

    expect(message).toBe(GENERIC_TEXT);
  });

  it("test_folder_link_error_maps_by_type_not_by_detail", () => {
    const message = driveLinkErrorMessage({
      status: 409,
      detail: ALREADY_LINKED_DETAIL,
      message: `HTTP 409: ${ALREADY_LINKED_DETAIL}`,
    });

    expect(message).toBe(GENERIC_TEXT);
  });

  it.each([null, undefined, new Error("boom"), { status: 422 }, { status: 503 }])(
    "test_folder_link_error_keeps_the_generic_text_for_any_other_error_%#",
    (error) => {
      expect(driveLinkErrorMessage(error)).toBe(GENERIC_TEXT);
    }
  );
});
