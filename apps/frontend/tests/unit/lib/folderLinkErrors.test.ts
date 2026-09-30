/**
 * folderLinkErrors.test.ts — Strict TDD (RED first). vincular-carpeta-mensaje-de-duplicado.
 *
 * El 409 de `PUT /areas/{area_id}/folders/{sensitivity}/link` por carpeta de
 * Drive duplicada trae un `type` propio y dos miembros de extensión
 * (`linked_area_name`, `linked_sensitivity`). El `detail` es un texto fijo en
 * inglés que la UI NO muestra.
 *
 * ANTI-VACUIDAD: se mapea por `type`, no por `status` ni por `detail`. Por eso
 * hay un 409 SIN ese `type` que tiene que caer en el genérico, y un error con
 * el `detail` exacto pero sin `type` que también tiene que caer en el genérico:
 * una implementación que mapeara por `detail` o por `status` pasaría el caso
 * feliz y fallaría estos dos.
 *
 * Spec: api-endpoints §put-carpetas-rechaza-una-carpeta-de-drive-ya-vinculada.
 */

import { describe, it, expect } from "vitest";
import { folderLinkErrorMessage } from "@/lib/areas/folderLinkErrors";

const TYPE = "https://mobeats.io/problems/drive-folder-already-linked";
const DETAIL = "That Drive folder is already linked to another folder of this organization.";
const GENERIC = "No se pudo vincular la carpeta. Intentá de nuevo.";

function alreadyLinked(problem: Record<string, unknown>) {
  return { status: 409, type: TYPE, detail: DETAIL, problem: { type: TYPE, ...problem } };
}

describe("folderLinkErrorMessage", () => {
  it.each([
    ["publico_interno", "Público interno"],
    ["restringido", "Restringido"],
    ["confidencial", "Confidencial"],
  ])(
    "test_folder_link_error_names_the_area_and_the_%s_folder_where_it_is_linked",
    (sensitivity, label) => {
      const message = folderLinkErrorMessage(
        alreadyLinked({ linked_area_name: "Ventas", linked_sensitivity: sensitivity })
      );

      expect(message).toBe(
        `Esa carpeta de Drive ya está vinculada a Ventas — ${label}. ` +
          "Una carpeta de Drive solo puede estar vinculada una vez: usá otra carpeta."
      );
    }
  );

  it("test_folder_link_error_without_the_place_says_the_cause_without_naming_it", () => {
    const message = folderLinkErrorMessage(alreadyLinked({}));

    expect(message).toBe(
      "Esa carpeta de Drive ya está vinculada a otra carpeta de la organización. " +
        "Una carpeta de Drive solo puede estar vinculada una vez: usá otra carpeta."
    );
  });

  it("test_folder_link_error_with_an_unknown_sensitivity_falls_back_to_the_unnamed_version", () => {
    const message = folderLinkErrorMessage(
      alreadyLinked({ linked_area_name: "Ventas", linked_sensitivity: "secreto" })
    );

    expect(message).not.toContain("Ventas");
    expect(message).toContain("ya está vinculada a otra carpeta de la organización");
  });

  it("test_folder_link_error_never_says_try_again_nor_to_unlink_for_a_duplicate", () => {
    for (const message of [
      folderLinkErrorMessage(
        alreadyLinked({ linked_area_name: "Ventas", linked_sensitivity: "confidencial" })
      ),
      folderLinkErrorMessage(alreadyLinked({})),
    ]) {
      expect(message).not.toMatch(/intentá de nuevo/i);
      expect(message).not.toMatch(/desvincul/i);
    }
  });

  it("test_folder_link_error_maps_by_type_not_by_status", () => {
    const message = folderLinkErrorMessage({
      status: 409,
      type: "about:blank",
      problem: { type: "about:blank", linked_area_name: "Ventas", linked_sensitivity: "confidencial" },
    });

    expect(message).toBe(GENERIC);
  });

  it("test_folder_link_error_maps_by_type_not_by_detail", () => {
    const message = folderLinkErrorMessage({
      status: 409,
      detail: DETAIL,
      message: `HTTP 409: ${DETAIL}`,
    });

    expect(message).toBe(GENERIC);
  });

  it.each([null, undefined, new Error("boom"), { status: 422 }, { status: 503 }])(
    "test_folder_link_error_keeps_the_generic_text_for_any_other_error_%#",
    (error) => {
      expect(folderLinkErrorMessage(error)).toBe(GENERIC);
    }
  );
});
